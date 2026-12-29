"""Stage researching: the Supervisor assigns questions, and up to four researchers work at once."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from ..schemas import Question
from ..settings import checklist, config, event_rules, figure_names
from .common import as_json, case_facts, prompt
from .context import Assignment, Stopped
from .models import ModelFailed, run_agent

if TYPE_CHECKING:
    from .context import Context

ROLES = ("financial", "legal", "goal", "business")
NAMES = {"financial": "Financial researcher", "legal": "Legal and ownership researcher", "business": "Business and news researcher", "goal": "Goal specialist"}


def run_research(ctx: "Context") -> bool:
    """One round. Returns False if there is nothing left to research."""
    limits = config()["limits"]
    ctx.assignments, ctx.finished_reason = [], None
    waiting = _waiting(ctx)
    if ctx.round > limits["research_rounds"] or ctx.out_of_time() or not waiting:
        close_open_questions(ctx)
        return False
    ctx.say("supervisor", f"Research round {ctx.round} of {limits['research_rounds']}")
    done = lambda: bool(ctx.finished_reason) or len(ctx.assignments) >= limits["researchers_at_once"]  # noqa: E731
    try:
        run_agent(ctx, "supervisor", "check", prompt("supervisor"), as_json({**case_facts(ctx), "round": ctx.round}), steps=limits["supervisor_steps"], finished=done,
                  unfinished=lambda: None if ctx.assignments else "Assign research to the free researchers. If nothing useful is left, call finish_research.")
    except ModelFailed as error:
        ctx.say("supervisor", f"{error}. Questions go to their usual researchers")
    if ctx.finished_reason and ctx.round > 1:
        ctx.say("supervisor", ctx.finished_reason)
        close_open_questions(ctx)
        return False
    _fill(ctx, waiting if ctx.round == 1 else [question for question in waiting if question.critical] if not ctx.assignments else [])
    if not ctx.assignments:
        close_open_questions(ctx)
        return False
    with ThreadPoolExecutor(limits["researchers_at_once"], thread_name_prefix="researcher") as pool:
        jobs = [pool.submit(_research, ctx.child(), assignment) for assignment in ctx.assignments]
        for job in jobs:
            job.result()  # Only a stop reaches here. Other failures are already gaps
    return True


def _waiting(ctx: "Context") -> list[Question]:
    """Round 1 takes every question. Later rounds take what is open, conflicting or missing."""
    questions = ctx.store.questions(ctx.case_id)
    if ctx.round == 1:
        return questions
    return [question for question in questions if question.status in ("open", "conflicting", "not_found", "no_access") or (question.critical and question.status == "single_source")]


def _fill(ctx: "Context", waiting: list[Question]) -> None:
    """Makes sure no question is skipped: anything left over goes to its usual researcher, or to one with room."""
    limits = config()["limits"]
    most = limits["questions_per_assignment"]
    given = {question_id for assignment in ctx.assignments for question_id in assignment.question_ids}
    # Critical questions first, so only a less important one is ever passed to another researcher.
    for question in sorted(waiting, key=lambda question: not question.critical):
        if question.id in given:
            continue
        order = [question.researcher, *(role for role in ROLES if role != question.researcher)]
        for role in order:
            assignment = next((item for item in ctx.assignments if item.researcher == role), None)
            if assignment is None and len(ctx.assignments) < limits["researchers_at_once"]:
                assignment = Assignment(role, [])
                ctx.assignments.append(assignment)
            if assignment is not None and len(assignment.question_ids) < most:
                assignment.question_ids.append(question.id)
                break


def _figures_for(ctx: "Context", question_ids: list[str]) -> dict[str, str]:
    kinds = figure_names()
    wanted = [name for rule in checklist(ctx.case.goal) if rule["id"] in question_ids for name in rule.get("figures", [])]
    return {name: f"{kinds[name]['text']} ({kinds[name]['kind']})" for name in dict.fromkeys(wanted)}


def _research(ctx: "Context", assignment: Assignment) -> None:
    role, name = assignment.researcher, NAMES[assignment.researcher]
    questions = {question.id: question for question in ctx.store.questions(ctx.case_id)}
    mine = [questions[question_id] for question_id in assignment.question_ids if question_id in questions]
    ctx.say(role, f"{name} started on {', '.join(question.id for question in mine)}")
    facts = ctx.store.facts(ctx.case_id)
    events = {code: rule["text"] for code, rule in event_rules().items() if ctx.case.goal in rule.get("goals", [ctx.case.goal])} if role in ("legal", "business") else {}
    user = as_json({**case_facts(ctx), "round": ctx.round, "your_questions": [{"id": question.id, "text": question.text} for question in mine], "focus": assignment.focus or None, "figure_names": _figures_for(ctx, assignment.question_ids),
                    "warning_event_codes": events or None, "stored_documents": [{"document_id": document.id, "title": document.title, "type": document.document_type, "tier": document.tier, "published_on": document.published_on} for document in ctx.store.documents(ctx.case_id)],
                    "already_saved": sorted({f"{fact.item} ({fact.period_end or 'no date'})" for fact in facts if fact.question_id in assignment.question_ids})})

    def answered() -> set[str]:
        return {fact.question_id for fact in ctx.store.facts(ctx.case_id)} | {gap.question_id for gap in ctx.store.gaps(ctx.case_id)} | {claim.question_id for claim in ctx.store.claims(ctx.case_id)}

    wanted, reminded = list(_figures_for(ctx, assignment.question_ids)), []

    def unfinished() -> str | None:
        """One reminder with the exact figures that are missing. After that the agent may stop."""
        saved = {fact.item for fact in ctx.store.facts(ctx.case_id)} | {gap.item for gap in ctx.store.gaps(ctx.case_id)}
        missing = [item for item in wanted if item not in saved]
        still_open = [question.id for question in mine if question.id not in answered()]
        if reminded or not (missing or still_open):
            return None
        reminded.append(True)
        return f"Not finished yet. Questions without a fact or gap: {', '.join(still_open) or 'none'}. Figures not saved yet: {', '.join(missing) or 'none'}. Save the ones you can find, report one gap for the rest, then answer done."

    try:
        # The agent says when it is done. Having one fact for each question isn't enough to stop early.
        run_agent(ctx, role, "research", prompt(f"researcher_{role}"), user, steps=config()["limits"]["researcher_steps" if ctx.round == 1 else "follow_up_steps"], finished=lambda: False, name=f"researcher_{role}", minutes=config()["limits"]["round_minutes"],
                  unfinished=unfinished)
    except Stopped:
        raise
    except ModelFailed as error:
        ctx.say(role, f"{name} stopped early: {error}")
    except Exception as error:  # One researcher failing never ends the run (TECH_SPEC section 10)
        ctx.say(role, f"{name} stopped early ({type(error).__name__})")
    for question in mine:
        if question.id not in answered():
            ctx.store.add_gap(ctx.case_id, question_id=question.id, item=question.text[:200], reason="limit_reached", tried=[f"{name}, round {ctx.round}"], request="Provide a document that answers this question")
    ctx.say(role, f"{name} finished")


def close_open_questions(ctx: "Context") -> None:
    """Whatever is still open when research ends becomes a gap with the reason limit_reached."""
    gaps = {gap.question_id for gap in ctx.store.gaps(ctx.case_id)}
    for question in ctx.store.questions(ctx.case_id):
        if question.status == "open" and question.id not in gaps:
            ctx.store.add_gap(ctx.case_id, question_id=question.id, item=question.text[:200], reason="limit_reached", tried=[f"{ctx.round - 1} research rounds"], request="Provide a document that answers this question")
