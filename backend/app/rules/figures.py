"""Exact figures with their sources, and the periods they belong to (Finance Reference A2.1).

Everything is Decimal in whole currency units. Each result remembers the facts it came from, whether any part was an
estimate, and any notes, so a ratio can always show its inputs.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable

from ..schemas import Fact
from ..settings import figure_names

SCALES = {"one": Decimal(1), "thousand": Decimal(1000), "million": Decimal(1000000), "billion": Decimal(1000000000)}
TIER_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
HUNDRED = Decimal(100)


def D(value: object) -> Decimal:
    """Decimal from text, int or Decimal. A float is a programming error and is refused."""
    if isinstance(value, float):
        raise TypeError("floating point is not allowed for financial values")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _merge(first: Iterable[str], second: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*first, *second]))


@dataclass(frozen=True)
class Fig:
    value: Decimal
    facts: tuple[str, ...] = ()
    estimate: bool = False
    notes: tuple[str, ...] = ()

    def _with(self, other: "Fig | Decimal | int", value: Decimal) -> "Fig":
        if not isinstance(other, Fig):
            return replace(self, value=value)
        return Fig(value, _merge(self.facts, other.facts), self.estimate or other.estimate, _merge(self.notes, other.notes))

    def __add__(self, other: "Fig | Decimal | int") -> "Fig":
        return self._with(other, self.value + amount(other))

    def __sub__(self, other: "Fig | Decimal | int") -> "Fig":
        return self._with(other, self.value - amount(other))

    def __mul__(self, other: "Fig | Decimal | int") -> "Fig":
        return self._with(other, self.value * amount(other))

    def __truediv__(self, other: "Fig | Decimal | int") -> "Fig":
        return self._with(other, self.value / amount(other))

    def noted(self, *notes: str, estimate: bool = False) -> "Fig":
        return replace(self, notes=_merge(self.notes, notes), estimate=self.estimate or estimate)


def amount(value: "Fig | Decimal | int") -> Decimal:
    return value.value if isinstance(value, Fig) else D(value)


def lowest(first: Fig, second: Fig) -> Fig:
    return first if first.value <= second.value else second


def plus(*parts: Fig | None) -> Fig | None:
    """Adds the parts that exist. None if there are none."""
    known = [part for part in parts if part is not None]
    if not known:
        return None
    total = known[0]
    for part in known[1:]:
        total = total + part
    return total


@dataclass
class Figures:
    """All figures for one period, in one currency."""
    label: str = "latest"
    values: dict[str, Fig] = field(default_factory=dict)
    currency: str | None = None
    period_end: date | None = None

    @classmethod
    def of(cls, values: dict[str, str], scale: str = "one", label: str = "latest", **rest: object) -> "Figures":
        """For tests and simple callers. Money is scaled; shares of something, prices and counts are not."""
        kinds = figure_names()
        money = {"flow", "balance"}
        return cls(label, {name: Fig(D(value) * (SCALES[scale] if kinds[name]["kind"] in money else 1), (f"fact_{name}",)) for name, value in values.items()}, **rest)

    def get(self, name: str) -> Fig | None:
        if name not in figure_names():
            raise KeyError(f"{name} is not a known figure name")
        return self.values.get(name)

    def first(self, *names: str) -> Fig | None:
        for name in names:
            if (found := self.get(name)) is not None:
                return found
        return None

    def __contains__(self, name: str) -> bool:
        return name in self.values


@dataclass
class History:
    """The latest period, earlier years (newest first), words, and the facts that were chosen."""
    current: Figures
    earlier: list[Figures] = field(default_factory=list)
    words: dict[str, tuple[str, str]] = field(default_factory=dict)  # item -> (text, fact ID)
    peers: dict[str, dict[str, Fig]] = field(default_factory=dict)
    covenants: dict[str, list[tuple[date | None, date | None, Fig]]] = field(default_factory=dict)  # item -> (applies from, loan ends, limit)
    chosen: dict[tuple[str, str], str] = field(default_factory=dict)  # (item, period label) -> fact ID
    notes: list[str] = field(default_factory=list)

    @property
    def before(self) -> Figures | None:
        return self.earlier[0] if self.earlier else None

    def said_yes(self, item: str) -> bool:
        return item in self.words and self.words[item][0].strip().lower().startswith(("yes", "true"))


_COMPANY_NOISE = re.compile(r"\b(the|limited|ltd|holdings?|inc|incorporated|corp|corporation|company|co|group|plc|adr|ads)\b|[^\w\s]", re.I)


def company_words(name: str) -> set[str]:
    return set(_COMPANY_NOISE.sub(" ", name).casefold().split())


def same_company(first: str, second: str) -> bool:
    one, two = company_words(first), company_words(second)
    if not one or not two:
        return first.strip().casefold() == second.strip().casefold()
    return one <= two or two <= one


def fact_amount(fact: Fact) -> Decimal | None:
    """The value in whole units. 24.01 percent becomes 0.2401."""
    if fact.value is None:
        return None
    value = D(fact.value) * SCALES[fact.scale]
    return value / HUNDRED if fact.unit == "percent" else value


@dataclass(frozen=True)
class SourceInfo:
    tier: str
    published_on: date | None = None


def _is_year(fact: Fact) -> bool:
    return bool(fact.period_start and fact.period_end and 350 <= (fact.period_end - fact.period_start).days <= 380)


# When two facts tie on scope, tier and date, the more cautious one is used, so the result never depends on chance.
_LARGER_IS_CAUTIOUS = {"interest_expense", "capitalised_interest", "short_term_debt", "long_term_debt", "total_debt_reported", "short_term_borrowings", "long_term_borrowings", "finance_leases_current", "finance_leases_noncurrent",
                       "convertible_bonds_current", "convertible_bonds_noncurrent", "lease_liabilities", "lease_liabilities_current", "lease_liabilities_noncurrent", "total_liabilities", "current_liabilities", "principal_due_12m",
                       "capital_spending", "cash_tax_paid", "income_tax_expense", "guarantees_to_outsiders", "loans_to_outsiders", "unhedged_foreign_debt", "floating_rate_debt", "one_off_gains", "largest_customer_revenue", "largest_customer_share",
                       "perpetual_securities", "prior_ranking_debt", "dividends_and_distributions", "dividends_paid", "fixed_commitments", "monthly_net_burn", "one_off_event_revenue"}


def _caution(fact: Fact) -> Decimal:
    value = fact_amount(fact) or Decimal(0)
    return -value if fact.item in _LARGER_IS_CAUTIOUS else value


def _own_label(fact: Fact) -> bool:
    """True if the quoted row is named after the figure: "Total equity | …" for total_equity, not "Shareholders' equity | …"."""
    return fact.item.replace("_", " ") in fact.quote[:120].casefold().replace("-", " ")


def _rank(fact: Fact, sources: dict[str, SourceInfo], prefer: frozenset[str]) -> tuple:
    source = sources.get(fact.id, SourceInfo("D"))
    newest = -(source.published_on.toordinal() if source.published_on else 0)
    return (fact.id not in prefer, {"group": 0, "company": 1, "segment": 2}[fact.scope], TIER_ORDER[source.tier], not fact.restated, newest, not _own_label(fact), _caution(fact), fact.id)


def build_history(facts: list[Fact], sources: dict[str, SourceInfo], company: str, *, allow_claims: bool = False, prefer: Iterable[str] = (), years: int = 4) -> History:
    """Picks one fact for each figure and period: group scope first, then the best tier, then the newest source."""
    kinds = figure_names()
    preferred = frozenset(prefer)
    request_items = {"new_loan_amount", "collateral_value", "pre_money_valuation", "new_investment", "option_pool_new"}
    history = History(Figures())
    usable: list[Fact] = []
    for fact in facts:
        if fact.item not in kinds:
            continue
        tier = sources.get(fact.id, SourceInfo("D")).tier
        if fact.item.startswith("peer_"):
            if (value := fact_amount(fact)) is not None:
                history.peers.setdefault(fact.company, {})[fact.item] = Fig(value, (fact.id,))
            continue
        if not same_company(fact.company, company) or fact.scope == "segment":
            continue
        if tier == "D" and not allow_claims and fact.item not in request_items:
            continue  # A claim to test, never proof (PRD section 6)
        if fact.value is None:
            history.words.setdefault(fact.item, (fact.text_value or "", fact.id))
        elif fact.item.startswith("covenant_"):
            history.covenants.setdefault(fact.item, []).append((fact.period_start, fact.period_end, Fig(fact_amount(fact), (fact.id,))))
        else:
            usable.append(fact)
    usable.sort(key=lambda fact: _rank(fact, sources, preferred))

    # The currency most of the accounts are in. Convenience translations into another currency are left out.
    counted = Counter(fact.currency for fact in usable if fact.currency and kinds[fact.item]["kind"] in ("flow", "balance"))
    currency = counted.most_common(1)[0][0] if counted else None
    rates = _rates(usable, currency)

    def choose(item: str, matches: list[Fact], label: str) -> Fig | None:
        same = [fact for fact in matches if fact.currency in (None, currency) or kinds[item]["kind"] not in ("flow", "balance")]
        for fact in same or matches:
            value, notes = fact_amount(fact), []
            if fact not in same:
                rate = rates.get((fact.currency, "average" if kinds[item]["kind"] == "flow" else "closing"))
                if rate is None:
                    history.notes.append(f"{item} is in {fact.currency} and no exchange rate was found, so it isn't used")
                    continue
                value = value * rate.value
                notes.append(f"{item} converted from {fact.currency} at {rate.value.normalize():f}")
            if fact.scope == "company":
                notes.append(f"{item} is for the company alone, not the group")
            if sources.get(fact.id, SourceInfo("D")).tier == "D":
                notes.append(f"{item} is the company's own claim (Tier D)")
            history.chosen[(item, label)] = fact.id
            return Fig(value, (fact.id,), False, tuple(notes))
        return None

    ends = _year_ends(usable, kinds)
    dated = {"flow", "balance", "count"}
    for index, end in enumerate(ends[:years]):
        label = f"year to {end}"
        values: dict[str, Fig] = {}
        for item in {fact.item for fact in usable}:
            if kinds[item]["kind"] == "flow":
                matches = [fact for fact in usable if fact.item == item and fact.period_end and abs(fact.period_end - end) <= timedelta(days=3) and (_is_year(fact) or fact.period_start is None)]
            else:
                matches = [fact for fact in usable if fact.item == item and fact.period_end and abs(fact.period_end - end) <= timedelta(days=3)]
            if matches and (found := choose(item, matches, label)):
                values[item] = found
        figures = Figures(label, values, currency, end)
        if index == 0:
            history.current = figures
        else:
            history.earlier.append(figures)

    # Undated items (a price, a rate, a loan request) and anything only known at another date, newest first.
    history.current.currency = currency
    start = ends[0] if ends else None
    for item in dict.fromkeys(fact.item for fact in usable):
        if item in history.current.values:
            continue
        kind = kinds[item]["kind"]
        if item in _LOOKS_AHEAD and start:
            # Due or planned in the year after the accounts. The closest date to that year wins, not the furthest one.
            matches = [fact for fact in usable if fact.item == item and (fact.period_end is None or start <= fact.period_end <= start + timedelta(days=372))]
            if matches and (found := choose(item, matches, "next 12 months")):
                history.current.values[item] = found
            continue
        matches = [fact for fact in usable if fact.item == item and (fact.period_end is None or start is None or fact.period_end >= start or kind not in dated)]
        if kind == "balance" and start and item not in _ANY_DATE:
            matches = [fact for fact in matches if fact.period_end is None]  # Never mix two balance sheet dates
        if kind == "flow":  # Never mix a half-year or a quarter into a full-year ratio
            matches = [fact for fact in matches if item in _ANY_LENGTH or fact.period_start is None or _is_year(fact)]
        matches.sort(key=lambda fact: -(fact.period_end.toordinal() if fact.period_end else 0))
        if matches and (found := choose(item, matches, "latest")):
            other = matches[0].period_end
            history.current.values[item] = found.noted(f"{item} is dated {other}") if other and start and kind in dated and other != start else found
    _last_twelve_months(history, usable, kinds, choose, start)
    return history


# Facts about an offer, a loan or a line, not balance sheet lines. A later date is fine, and is noted.
_ANY_DATE = {"undrawn_committed_lines", "undrawn_lines_unconfirmed", "funds_raised_after_year_end", "new_loan_amount", "collateral_value", "prior_ranking_debt", "pre_money_valuation", "new_investment", "fixed_commitments",
             "unrealised_bond_losses", "cash_balance", "client_money", "customer_prepayments"}
# Dated in the year after the accounts, so they never say which year the accounts are for.
_LOOKS_AHEAD = {"capital_spending_guidance", "principal_due_12m"}


def _year_ends(usable: list[Fact], kinds: dict) -> list[date]:
    """Financial year ends, newest first. The newest is one with at least half as many figures as the best-covered year,
    so one stray figure can't replace a full set of accounts."""
    held: dict[date, set[str]] = {}
    for fact in usable:
        if fact.item not in _LOOKS_AHEAD and kinds[fact.item]["kind"] == "flow" and _is_year(fact):
            held.setdefault(fact.period_end, set()).add(fact.item)
    if not held:
        for fact in usable:
            if fact.item not in _LOOKS_AHEAD and kinds[fact.item]["kind"] == "balance" and fact.period_end:
                held.setdefault(fact.period_end, set()).add(fact.item)
    for fact in usable:
        if kinds[fact.item]["kind"] == "balance" and fact.period_end in held:
            held[fact.period_end].add(fact.item)
    if not held:
        return []
    enough = max(len(items) for items in held.values()) / 2
    newest = max(end for end, items in held.items() if len(items) >= enough)
    return sorted((end for end in held if end <= newest), reverse=True)


# These are defined over their own period, so a full year isn't needed.
_ANY_LENGTH = {"monthly_net_burn", "net_burn_period", "new_recurring_revenue_period", "bank_receipts_6m", "bank_payments_6m", "bank_statement_tax_paid", "monthly_revenue_per_customer",
               "sales_marketing_spend", "capital_spending_guidance", "dividends_and_distributions"}
_CORE_FLOWS = ("revenue", "operating_profit", "depreciation_amortisation", "adjusted_ebitda", "interest_expense", "net_profit", "operating_cash_flow", "capital_spending", "income_tax_expense", "cash_tax_paid")


def _last_twelve_months(history: History, usable: list[Fact], kinds: dict, choose, year_end: date | None) -> None:
    """Latest year + latest part-year - same part of last year (A2.1 #2). Used only if every main figure allows it."""
    if year_end is None:
        return
    parts = [fact for fact in usable if kinds[fact.item]["kind"] == "flow" and fact.period_start and fact.period_end and not _is_year(fact)
             and abs(fact.period_start - year_end) <= timedelta(days=3) and fact.item in _CORE_FLOWS]
    if not parts:
        return
    end = max(fact.period_end for fact in parts)
    needed = [item for item in _CORE_FLOWS if item in history.current.values]
    updated: dict[str, Fig] = {}
    for item in needed:
        new = [fact for fact in parts if fact.item == item and fact.period_end == end]
        old = [fact for fact in usable if fact.item == item and fact.period_start and fact.period_end and not _is_year(fact)
               and 350 <= (end - fact.period_end).days <= 380 and abs((end - year_end) - (fact.period_end - fact.period_start)).days <= 4]
        if not new or not old:
            history.notes.append(f"Interim figures to {end} are incomplete ({item} is missing), so the last full year is used")
            return
        now_part, old_part = choose(item, new, "part-year"), choose(item, old, "part-year before")
        if now_part is None or old_part is None:
            return
        updated[item] = history.current.values[item] + now_part - old_part
    if not needed:
        return
    history.current.values.update(updated)
    history.current.label = f"last 12 months to {end}"
    for item in {fact.item for fact in usable if kinds[fact.item]["kind"] in ("balance", "count")}:
        matches = [fact for fact in usable if fact.item == item and fact.period_end == end]
        if matches and (found := choose(item, matches, history.current.label)):
            history.current.values[item] = found


def _rates(facts: list[Fact], currency: str | None) -> dict[tuple[str, str], Fig]:
    """Rates into the reporting currency. A pair is written BASE/QUOTE: HKD/RMB 0.92 means 1 HKD = 0.92 RMB."""
    rates: dict[tuple[str, str], Fig] = {}
    for fact in facts:
        if not fact.item.startswith("fx_rate_") or "/" not in (fact.text_value or ""):
            continue
        base, quote = [part.strip().upper() for part in fact.text_value.split("/", 1)]
        value, when = fact_amount(fact), fact.item.removeprefix("fx_rate_")
        if value and quote == (currency or "").upper():
            rates.setdefault((base, when), Fig(value, (fact.id,)))
        elif value and base == (currency or "").upper():
            rates.setdefault((quote, when), Fig(1 / value, (fact.id,)))
    return rates
