"""Joins the calculators: facts in; ratios, findings, confidence and the best verdict allowed out. No AI, no database."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from ..schemas import Case, Claim, Conflict, Document, Fact, Finding, Question, Ratio
from ..settings import config
from .equity import Valuation, equity_ratios, value_shares
from .figures import D, Fig, History, SourceInfo, build_history
from .financials import bank_ratios, insurer_ratios
from .findings import from_claims, from_conflicts, from_events, from_ratios, make_finding, trend_findings
from .lender import breached_covenants, clean_base, lender_ratios, strain
from .levels import family_of
from .loans import application_conditions, check_loan, classify
from .startup import startup_ratios
from .verdict import Allowed, VerdictInputs, best_verdict, confidence

# An equity run on a normal company also reports these lender families (A2.2).
EQUITY_LENDER_FAMILIES = {"interest_cover", "debt_load", "short_term_cash", "currency", "hidden_debt"}


@dataclass
class Evidence:
    case: Case
    facts: list[Fact] = field(default_factory=list)
    documents: dict[str, Document] = field(default_factory=dict)  # page ID -> its document
    questions: list[Question] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)


@dataclass
class Results:
    ratios: list[Ratio]
    findings: list[Finding]
    inputs: VerdictInputs
    allowed: Allowed
    assumptions: list[str]
    history: History
    valuation: Valuation | None = None

    def ratio(self, code: str, case: str = "base", variant: str = "main") -> Ratio | None:
        return next((ratio for ratio in self.ratios if (ratio.code, ratio.case_name, ratio.variant) == (code, case, variant)), None)


def sector_key(text: str | None) -> str | None:
    words = (text or "").lower()
    if any(word in words for word in ("data cent", "utilit", "infrastructure", "power", "toll road")):
        return "long_contract_infrastructure"
    if any(word in words for word in ("restaurant", "supermarket")):
        return "restaurants_supermarkets"
    return "property_developer" if "property develop" in words or "real estate develop" in words else None


def is_listed(case: Case) -> bool:
    return bool(case.company.listed_on_hkex or case.company.stock_code)


def has_loan_request(case: Case) -> bool:
    return case.goal == "lender" and case.intake.amount is not None and bool(case.intake.purpose or case.intake.facility_type)


def is_secured(case: Case) -> bool:
    return bool(case.intake.collateral)


def gather_history(evidence: Evidence, prefer: tuple[str, ...] = ()) -> History:
    sources = {fact.id: SourceInfo(document.tier, document.published_on) for fact in evidence.facts if (document := evidence.documents.get(fact.page_id))}
    case = evidence.case
    return build_history(evidence.facts, sources, case.company.legal_name, allow_claims=case.goal == "startup", prefer=prefer)


def run_rules(evidence: Evidence) -> Results:
    results = _calculate(evidence)
    severities = _conflict_severities(evidence, results)
    if severities:
        results.findings += from_conflicts(evidence.conflicts, severities)
        results.allowed = best_verdict(results.inputs, results.findings)
    return results


def _conflict_severities(evidence: Evidence, results: Results) -> dict[str, tuple[str, str]]:
    """TECH_SPEC 7.4. High only if using the other source would change the verdict, which is tested by calculating again."""
    facts = {fact.id: fact for fact in evidence.facts}
    critical = {question.id for question in evidence.questions if question.critical}
    used = {fact_id for ratio in results.ratios for fact_id in ratio.input_fact_ids}
    severities: dict[str, tuple[str, str]] = {}
    for conflict in evidence.conflicts:
        if conflict.state != "open":
            continue
        involved = [facts[fact_id] for fact_id in conflict.fact_ids if fact_id in facts]
        in_ratio = [ratio for ratio in results.ratios if ratio.family and ratio.sets_level and set(ratio.input_fact_ids) & set(conflict.fact_ids)]
        severity, area = ("medium", "conflicts") if set(conflict.fact_ids) & used or conflict.question_id in critical else ("low", "conflicts")
        if conflict.type == "number":
            for fact in involved:
                if fact.id in used:
                    continue
                other = _calculate(evidence, prefer=(fact.id,))
                if other.allowed.verdict != results.allowed.verdict:
                    severity, area = "high", in_ratio[0].family if in_ratio else "conflicts"
                    break
        severities[conflict.id] = (severity, area)
    return severities


def _calculate(evidence: Evidence, prefer: tuple[str, ...] = ()) -> Results:
    case, intake = evidence.case, evidence.case.intake
    history = gather_history(evidence, prefer)
    kind = intake.company_kind or "ordinary"
    inputs = VerdictInputs(goal=case.goal, company_kind=kind)
    stopped = any(fact.event_rule == "business_stopped" and evidence.documents.get(fact.page_id) and evidence.documents[fact.page_id].tier in ("A", "B") for fact in evidence.facts)
    ratios: list[Ratio] = []
    yearly: list[list[Ratio]] = []
    assumptions: list[str] = list(history.notes)
    exception, valuation = None, None
    sector = sector_key(intake.sector)
    figures = history.current

    if kind != "ordinary":
        lender = case.goal == "lender"
        hong_kong = bool(case.company.hong_kong_incorporated)
        ratios = bank_ratios(history, intake, lender=lender, hong_kong_bank=hong_kong) if kind == "bank" else insurer_ratios(history, intake, lender=lender)
        _legal_minimums(inputs, ratios, kind)
        if not lender:
            ratios += [ratio for ratio in equity_ratios(history, intake) if ratio.code in ("E4", "E6", "E8", "GROWTH")]
    elif case.goal in ("lender", "equity"):
        def work_out(year: History) -> list[Ratio]:
            loan = Fig(D(intake.amount)) if intake.amount and is_secured(case) else year.current.get("new_loan_amount")
            found = lender_ratios(year, sector=sector, loan=loan, seasonal=bool(intake.seasonal_business), stopped=stopped)[0]
            if case.goal == "equity":
                found = [ratio for ratio in found if ratio.family in EQUITY_LENDER_FAMILIES and ratio.case_name == "base"]
                found += equity_ratios(year, intake)
            return found
        ratios = work_out(history)
        yearly = [ratios] + [work_out(History(earlier, history.earlier[index + 1:], history.words)) for index, earlier in enumerate(history.earlier)]
    if case.goal == "startup":
        ratios = startup_ratios(history, intake)
        _startup_tests(evidence, inputs, ratios)
        if intake.public_offer:
            valuation = value_shares(history, intake)
            inputs.public_offer_limit = _offer_limit(valuation)
            ratios += valuation.ratios

    if case.goal == "lender" and kind == "ordinary":
        exception = _lender_tests(evidence, inputs, history, ratios, assumptions, stopped)
    if case.goal == "equity":
        valuation = value_shares(history, intake, financial=kind != "ordinary")
        ratios += valuation.ratios
        _equity_tests(inputs, valuation)

    events = from_events(evidence.facts, evidence.documents, case.goal, hidden_debt_high=any(ratio.code == "L15" and ratio.level == "high" for ratio in ratios))
    assumptions += [note for note in history.notes if note not in assumptions]
    findings = from_ratios(ratios, l1_exception=exception) + trend_findings(yearly) + events + from_claims(evidence.claims)
    for ratio in ratios:
        if ratio.code == "K1" and ratio.value is not None and D(ratio.value) < config()["core_tests"]["bank_minimums"]["K1"]:
            findings.append(make_finding("ratio", ratio.id, "K1", "capital", "critical", f"CET1 ratio of {ratio.display} is below the 4.5% legal minimum", can_lower=False))
        if ratio.code == "N1" and ratio.level == "high":
            findings.append(make_finding("ratio", ratio.id, "N1", "solvency", "critical", f"Solvency of {ratio.display} is below the 100% legal minimum", can_lower=False))
    for ratio in breached_covenants(ratios):
        # If the accounts say every covenant was met, our own calculation is a reason to ask, not a confirmed breach.
        disputed = history.said_yes("covenant_compliance_stated")
        text = f"{ratio.name}: {ratio.display}. The loan's limit is breached and no waiver was found" + (", but the company states that it met its covenants" if disputed else "")
        findings.append(make_finding("ratio", ratio.id, "A3.6-1", "rules_governance", "critical", text, can_lower=False, confirmed=not disputed))

    level, reason = confidence(case.goal, evidence.questions, loan_request=has_loan_request(case), secured=is_secured(case), caps=valuation.caps_confidence if valuation else None)
    inputs.confidence, inputs.confidence_reason = level, reason
    inputs.regulator_action = case.goal == "startup" and any(finding.code == "regulator_action_main_business" and finding.confirmed for finding in events)
    if valuation:
        inputs.notes += valuation.notes
    return Results(ratios, findings, inputs, best_verdict(inputs, findings), assumptions, history, valuation)


def _core(ratio: Ratio | None, limit: Decimal) -> str:
    if ratio is None or ratio.result == "not_found":
        return "unknown"
    if ratio.value is None:  # Not meaningful: no interest to pay passes, no other case reaches here
        return "pass" if ratio.level == "healthy" else "unknown"
    return "pass" if D(ratio.value) >= limit else "fail"


def _lender_tests(evidence: Evidence, inputs: VerdictInputs, history: History, ratios: list[Ratio], assumptions: list[str], stopped: bool) -> str | None:
    """Fills the lender rows of A2.4, and returns the L1 exception that applies, if any."""
    case, intake, rules = evidence.case, evidence.case.intake, config()
    limits, aggregation = rules["core_tests"]["lender"], rules["aggregation"]

    def find(code: str, name: str = "base", variant: str = "main") -> Ratio | None:
        return next((ratio for ratio in ratios if (ratio.code, ratio.case_name, ratio.variant) == (code, name, variant)), None)

    def at_least(ratio: Ratio | None, limit: Any) -> bool:
        return ratio is not None and (D(ratio.value) >= limit if ratio.value is not None else ratio.result == "not_meaningful" and debt_free)

    base = clean_base(history.current, history, seasonal=bool(intake.seasonal_business), stopped=stopped)
    debt_free = base.interest is not None and base.interest.value == 0
    inputs.interest_cover = _core(find("L16"), limits["L16"])
    inputs.cash_cover = _core(find("L17"), limits["L17"])
    inputs.debt_service = _core(find("L1"), limits["L1"])
    if without := find("L17", variant="without unproven lines"):
        inputs.cash_cover_without_lines = _core(without, limits["L17"])

    # The two exceptions for a low L1 (A2.2).
    refinance, strong = aggregation["refinancing_exception"], aggregation["strong_borrower"]
    gearing = find("L8")
    exception = None
    if at_least(find("L16"), refinance["L16_at_least"]) and at_least(find("L17"), refinance["L17_at_least"]):
        exception = "refinancing exception"
    is_strong = at_least(find("L16", "downside"), strong["L16_downside_at_least"]) and at_least(find("L17"), strong["L17_base_at_least"]) and gearing is not None and gearing.level == "healthy"
    if is_strong:
        exception = exception or "strong borrower exception"
    inputs.exception = exception

    for code in ("L16", "L17"):
        ratio = find(code, "downside")
        if ratio and ratio.value is not None and D(ratio.value) < limits[code] and not (code == "L17" and is_strong):
            inputs.downside_failures.append(f"{code} falls to {ratio.display} in the Downside case")
    if base.unproven_lines:
        inputs.notes.append("The report doesn't say whether the undrawn bank lines are committed, so results are shown with and without them")

    # Borrower type, papers and the four loan checks (A3.10, A3.11).
    listed = is_listed(case)
    borrower, assumed = classify(intake, listed=listed)
    assumptions += assumed
    if case.borrower_type == "large" and borrower == "sme" and assumed:
        borrower = "large"  # The user said so, and staff and sales are unknown
    types = {document.document_type for document in evidence.documents.values()}
    has_accounts = bool(types & {"audited_accounts", "annual_report", "prospectus"})
    has_statements = "bank_statements" in types
    sales = history.current.get("revenue")
    turnover = sales.value if sales and (history.current.currency or "").upper() == "HKD" else (D(intake.group_sales_hkd) if intake.group_sales_hkd else None)
    conditions, nothing = application_conditions(intake, borrower, listed=listed, secured=is_secured(case), has_accounts=has_accounts, has_statements=has_statements, turnover_hkd=turnover)
    if nothing:
        inputs.too_little.append("There are no audited accounts and no bank statements")
    if borrower == "new_business":
        inputs.failed_core.append("The business has traded for less than 1 year, and no loan is offered (A3.10)")
    if has_loan_request(case) and borrower != "new_business":
        checked = check_loan(intake, borrower, base, strain(base, "base"), excuse_repayments=exception is not None)
        ratios += checked.ratios
        inputs.failed_core += checked.failed
        assumptions += checked.assumptions
        conditions = [*checked.conditions, *conditions]
    elif not has_loan_request(case):
        inputs.notes.append("No loan amount or purpose was given, so T1 to T4 are skipped. The decision covers the borrower, not a particular loan")
    inputs.loan_conditions = conditions
    return exception


def _legal_minimums(inputs: VerdictInputs, ratios: list[Ratio], kind: str) -> None:
    minimums = config()["core_tests"]["bank_minimums"]
    found = {ratio.code: ratio for ratio in ratios}
    if inputs.goal != "lender":
        return
    for code in ("K1", "K2", "K3") if kind == "bank" else ("N1",):
        ratio = found[code]
        if ratio.value is not None and D(ratio.value) < minimums[code]:
            inputs.failed_core.append(f"{code} of {ratio.display} is below its legal minimum")
    first = "K1" if kind == "bank" else "N1"
    if found[first].value is None:
        inputs.too_little.append(f"{first} can't be calculated")


def _equity_tests(inputs: VerdictInputs, valuation: Valuation) -> None:
    inputs.too_little += valuation.missing
    inputs.expected_return = valuation.expected_return
    inputs.required_return = valuation.required_return
    inputs.required_is_estimate = valuation.required_is_estimate
    inputs.valuation_methods = len(valuation.methods)
    inputs.methods_agree = valuation.agree
    if valuation.bear_return is not None and valuation.bear_return < 0:
        inputs.downside_failures.append(f"The bear case gives a yearly return of {(valuation.bear_return * 100).quantize(Decimal('0.1'))}%, below 0%")


def _startup_tests(evidence: Evidence, inputs: VerdictInputs, ratios: list[Ratio]) -> None:
    inputs.failed_core += [f"A key claim is contradicted: {claim.text}" for claim in evidence.claims if claim.key and claim.label == "contradicted"]
    margin = next((ratio for ratio in ratios if ratio.code == "M4"), None)
    if margin and margin.value is not None and D(margin.value) < 0:
        inputs.failed_core.append("Margin per transaction (M4) is below zero, so each sale loses money")


def _offer_limit(valuation: Valuation) -> str:
    """A5.4: the listed equity result limits the start-up result at a public offer."""
    if valuation.expected_return is None or valuation.required_return is None or valuation.required_is_estimate or len(valuation.methods) < 2:
        return "progress_with_conditions"
    if valuation.expected_return < 0:
        return "pass"
    passes = valuation.expected_return >= valuation.required_return and valuation.agree and (valuation.bear_return is None or valuation.bear_return >= 0)
    return "progress" if passes else "progress_with_conditions"


def late_results(period_end: date, announced: date | None, *, interim: bool) -> bool | None:
    """Rule 13.49: 3 months for annual results, 2 for interim results. None if the date isn't known."""
    if announced is None:
        return None
    months = config()["listing_rules"]["interim_results_months" if interim else "annual_results_months"]
    year, month = divmod(period_end.month - 1 + months, 12)
    first_of_next = date(period_end.year + year + (month == 11), (month + 1) % 12 + 1, 1)
    return announced >= first_of_next


__all__ = ["Evidence", "Results", "family_of", "late_results", "run_rules"]
