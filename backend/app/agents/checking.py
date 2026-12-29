"""Stage cross_checking: compares stored facts. The agent never sees a researcher's reasoning."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import TYPE_CHECKING, Any

from ..rules.compare import compare
from ..rules.figures import same_company
from ..schemas import Fact
from ..settings import config
from ..tools.records import describe_fact, evidence_status, page_sources, stored_rates
from .common import as_json, case_facts, prompt
from .models import ModelFailed, run_agent

if TYPE_CHECKING:
    from .context import Context


def possible_differences(ctx: "Context") -> list[dict[str, Any]]:
    """Code compares every pair of figures with the same name, period and scope, and sorts out rounding first."""
    groups: dict[tuple, list[Fact]] = defaultdict(list)
    for fact in ctx.store.facts(ctx.case_id):
        if fact.value is not None and not fact.item.startswith("covenant_") and same_company(fact.company, ctx.case.company.legal_name):
            groups[(fact.item, fact.period_start, fact.period_end, fact.scope)].append(fact)
    rates, found = stored_rates(ctx), []
    for facts in groups.values():
        for one, two in combinations(facts, 2):
            if one.page_id == two.page_id and one.quote == two.quote:
                continue
            result = compare([one], [two], rates)
            if not result.harmless and result.cause != "currency":
                found.append({"first": one.id, "second": two.id, "item": one.item, "period_end": one.period_end, "result": result.summary})
    return found


def run_cross_check(ctx: "Context") -> None:
    ctx.say("cross_checker", "Comparing facts from different sources")
    sources = page_sources(ctx)
    differences = possible_differences(ctx)
    questions = ctx.store.questions(ctx.case_id)
    counted = {question.id: evidence_status(ctx, question.id) for question in questions}
    user = as_json({**case_facts(ctx), "questions": [{"id": question.id, "text": question.text, "critical": question.critical, "facts": counted[question.id][2], "verified_allowed": counted[question.id][0]} for question in questions],
                    "possible_differences_found_by_code": differences, "facts": [describe_fact(fact, sources) for fact in ctx.store.facts(ctx.case_id)][:140],
                    "claims": [{"claim_id": claim.id, "question_id": claim.question_id, "text": claim.text, "label": claim.label, "quote": claim.quote[:300]} for claim in ctx.store.claims(ctx.case_id)],
                    "gaps": [{"question_id": gap.question_id, "item": gap.item, "reason": gap.reason} for gap in ctx.store.gaps(ctx.case_id)]})
    checked: set[str] = set()
    before = {question.id: (question.status, question.status_reason) for question in questions}

    def all_set() -> bool:
        checked.update(question.id for question in ctx.store.questions(ctx.case_id) if (question.status, question.status_reason) != before[question.id])
        return len(checked) == len(before)

    def unfinished() -> str | None:
        return None if all_set() else f"Set a final status for: {', '.join(sorted(set(before) - checked))}"

    try:
        run_agent(ctx, "cross_checker", "check", prompt("cross_checker"), user, steps=config()["limits"]["cross_checker_steps"], finished=all_set, unfinished=unfinished)
    except ModelFailed as error:
        ctx.say("cross_checker", f"{error}. Code sets the remaining statuses")
    settle(ctx, differences)
    counts = ctx.store.counts(ctx.case_id)
    ctx.say("cross_checker", f"{counts['questions_answered']} of {counts['questions_total']} questions answered, {counts['conflicts']} conflicts logged")


def settle(ctx: "Context", differences: list[dict[str, Any]]) -> None:
    """Nothing is skipped quietly: unexplained differences are logged, and every question gets the status its evidence allows."""
    facts = {fact.id: fact for fact in ctx.store.facts(ctx.case_id)}
    logged = [set(conflict.fact_ids) for conflict in ctx.store.conflicts(ctx.case_id)]
    seen: set[tuple[str, Any]] = {(facts[fact_id].item, facts[fact_id].period_end) for ids in logged for fact_id in ids if fact_id in facts}
    for difference in differences:
        one, two = facts[difference["first"]], facts[difference["second"]]
        if (one.item, one.period_end) in seen:
            continue
        seen.add((one.item, one.period_end))
        ctx.store.add_conflict(ctx.case_id, question_id=one.question_id, type="number", fact_ids=[one.id, two.id], harmless_causes_checked=compare([one], [two], stored_rates(ctx)).checks, state="open",
                               likely_explanation=f"Two stored passages give different figures for {one.item.replace('_', ' ')}. {difference['result']}. No stored passage explains it.",
                               settling_action=f"Ask the company to reconcile the two figures for {one.item.replace('_', ' ')}")
    gaps = {gap.question_id for gap in ctx.store.gaps(ctx.case_id)}
    for question in ctx.store.questions(ctx.case_id):
        may_verify, open_conflict, count = evidence_status(ctx, question.id)
        status = question.status
        if open_conflict:
            status = "conflicting"
        elif count == 0:
            status = question.status if question.status == "no_access" else "not_found"
        elif status in ("open", "conflicting", "not_found", "no_access") and not (question.status in ("not_found", "no_access") and question.status_reason):
            status = "verified" if may_verify else "single_source"
        elif status == "verified" and not may_verify:
            status = "single_source"
        if status in ("not_found", "no_access") and question.id not in gaps:
            ctx.store.add_gap(ctx.case_id, question_id=question.id, item=question.text[:200], reason="not_found", tried=["All stored documents"], request="Provide a document that answers this question")
        if status != question.status:
            ctx.store.set_question_status(ctx.case_id, question.id, status, question.status_reason or "Set by code from the stored evidence")


def worth_another_round(ctx: "Context") -> bool:
    """Search again only while rounds are left and something that decides the case is open."""
    if ctx.round >= config()["limits"]["research_rounds"] or ctx.out_of_time():
        return False
    return any(question.critical and question.status not in ("verified", "single_source") for question in ctx.store.questions(ctx.case_id))
