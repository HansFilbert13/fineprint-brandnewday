"""Turns ratios, trends, events, conflicts and claims into findings (A2.2, A2.5, TECH_SPEC 7.4)."""
from __future__ import annotations

import secrets
from decimal import Decimal

from ..schemas import Claim, Conflict, Document, Fact, Finding, Ratio
from ..settings import config, event_rules
from .sources import COMPANY_CLAIM, INTERESTED, NOT_USED, OFFICIAL, RELIABLE, source_class

_SEVERITY = {"high": "high", "warning": "medium"}


def make_finding(source_type: str, source_id: str, code: str, area: str, severity: str, summary: str, **rest) -> Finding:
    return Finding(id=f"find_{secrets.token_hex(4)}", source_type=source_type, source_id=source_id, code=code, area=area, severity=severity, severity_after=severity, summary=summary, **rest)


def from_ratios(ratios: list[Ratio], *, l1_exception: str | None) -> list[Finding]:
    findings = []
    for ratio in ratios:
        if ratio.case_name != "base" or not ratio.sets_level or ratio.level not in _SEVERITY or not ratio.family:
            continue
        severity, notes = _SEVERITY[ratio.level], ""
        low_cover = ratio.code == "L1" and ratio.value is not None and Decimal(ratio.value) < config()["core_tests"]["lender"]["L1"]
        if low_cover and severity == "high" and l1_exception and ratio.level_source != "covenant":
            severity, notes = "medium", f" Counts as a Warning, because the {l1_exception} applies."
        capped = " No professional benchmark, so capped at Warning." if ratio.capped else ""
        findings.append(make_finding("ratio", ratio.id, ratio.code, ratio.family, severity, f"{ratio.code} {ratio.name}: {ratio.display}.{notes}{capped}",
                                     counts=severity == "high" or ratio.warnings_count, can_lower=not low_cover))
    return findings


def trend_findings(yearly: list[list[Ratio]]) -> list[Finding]:
    """A Warning* if a ratio got worse by 25% in one year, or worse in each of the last three years. yearly is newest first."""
    rule, levels = config()["aggregation"]["trend"], config()["levels"]
    series: list[dict[tuple[str, str | None], Ratio]] = [
        {(ratio.code, ratio.basis): ratio for ratio in ratios if ratio.case_name == "base" and ratio.sets_level and ratio.variant == "main" and ratio.value is not None and ratio.code in levels} for ratios in yearly]
    findings = []
    for key, now in (series[0] if series else {}).items():
        if now.level == "high" or now.family is None:
            continue
        values = [Decimal(now.value)]
        for year in series[1:]:
            if key not in year:
                break
            values.append(Decimal(year[key].value))
        if len(values) < 2 or values[1] <= 0:
            continue
        sign = 1 if levels[now.code]["better"] == "higher" else -1
        changes = [(newer - older) * sign for newer, older in zip(values, values[1:])]
        fall = -changes[0] / values[1]
        years = rule["years_in_a_row"]
        if fall >= rule["worse_in_one_year"]:
            text = f"{now.code} {now.name} got worse by {(fall * 100).quantize(Decimal(1))}% in one year, to {now.display}"
        elif len(changes) >= years and all(change < 0 for change in changes[:years]):
            text = f"{now.code} {now.name} got worse in each of the last {years} years, to {now.display}"
        else:
            continue
        findings.append(make_finding("trend", now.id, f"{now.code}-trend", now.family, "medium", text, counts=False))
    return findings


def from_events(facts: list[Fact], documents: dict[str, Document], goal: str, *, hidden_debt_high: bool = False) -> list[Finding]:
    """A2.5: only an official source confirms an event. One event counts once, however many reports repeat it."""
    grouped: dict[str, list[tuple[Fact, str]]] = {}
    rules = event_rules()
    for fact in facts:
        rule = rules.get(fact.event_rule or "")
        document = documents.get(fact.page_id)
        if rule is None or document is None or goal not in rule.get("goals", [goal]):
            continue
        kind = source_class(document.document_type, document.tier)
        if kind != NOT_USED:
            grouped.setdefault(fact.event_rule, []).append((fact, kind))
    findings = []
    for code, reports in grouped.items():
        rule, kinds = rules[code], {kind for _, kind in reports}
        best = next(kind for kind in (OFFICIAL, RELIABLE, COMPANY_CLAIM, INTERESTED) if kind in kinds)
        fact = next(fact for fact, kind in reports if kind == best)
        severity, confirmed = rule["severity"], best == OFFICIAL
        if best == INTERESTED:  # A claim to test, Medium until someone independent confirms the evidence
            severity, confirmed = "medium", False
        already_counted = code in ("13.13", "13.16") and hidden_debt_high
        source = {OFFICIAL: "confirmed by an official source", RELIABLE: f"reported by {len({documents[f.page_id].origin for f, k in reports if k == RELIABLE})} news source(s), not confirmed",
                  COMPANY_CLAIM: "stated by the company, not confirmed", INTERESTED: "claimed by an interested party"}[best]
        area = "hidden_debt" if already_counted else rule.get("family", "recent_events")
        findings.append(make_finding("event", fact.id, code, area, severity, f"{rule['text']} ({source})", confirmed=confirmed, counts=False if severity == "medium" else True))
    return findings


def from_claims(claims: list[Claim]) -> list[Finding]:
    """A contradicted claim is a finding. A contradicted key claim also fails the start-up core test."""
    return [make_finding("claim", claim.id, "claim", "conflicts", "high" if claim.key else "medium", f"Claim contradicted: {claim.text}", counts=False)
            for claim in claims if claim.label == "contradicted"]


def from_conflicts(conflicts: list[Conflict], severities: dict[str, tuple[str, str]]) -> list[Finding]:
    """severities holds (severity, family) for each open conflict, worked out by the engine."""
    return [make_finding("conflict", conflict.id, conflict.type, severities[conflict.id][1], severities[conflict.id][0], f"Open conflict ({conflict.type}): {conflict.likely_explanation}", counts=False)
            for conflict in conflicts if conflict.state == "open" and conflict.id in severities]
