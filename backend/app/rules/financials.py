"""Banks K1 to K9 and insurers N1 to N3 (Finance Reference A4.9). They replace L1 to L17 and most E ratios."""
from __future__ import annotations

from decimal import Decimal

from ..schemas import Intake, Ratio
from ..settings import config
from .equity import cost_of_equity
from .figures import Fig, History
from .levels import NOT_MEANINGFUL, grade, make_ratio

ZERO = Decimal(0)


def _roe_gap(code: str, history: History, intake: Intake, lender: bool) -> Ratio:
    earned, needed = history.current.get("return_on_equity"), cost_of_equity(history.current, intake)
    if earned is None or needed is None:
        # For a lender a loss is High even without a cost of equity.
        if lender and earned and earned.value < 0:
            return make_ratio(code, None, result=NOT_MEANINGFUL, level="high", inputs=earned.facts, notes=("ROE is negative",))
        return make_ratio(code, None)
    gap = earned - needed
    level = grade(code, gap.value)
    if lender:
        level = "high" if earned.value < 0 else ("healthy" if gap.value >= 0 else "warning")
    return make_ratio(code, gap, level=level, notes=("For a lender, High only if ROE is negative",) if lender else ())


def bank_ratios(history: History, intake: Intake, *, lender: bool, hong_kong_bank: bool) -> list[Ratio]:
    get = history.current.get
    ratios: list[Ratio] = []
    capital, required = get("cet1_ratio"), get("cet1_requirement")
    if required is None and hong_kong_bank:
        required = Fig(config()["bank"]["hong_kong_cet1_requirement"], notes=("7.5% for banks incorporated in Hong Kong. A major bank's own add-on wasn't found",), estimate=True)
    if capital and required:
        margin = capital.value - required.value
        note = f"The bank's requirement is {(required.value * 100).normalize():f}%"
        ratios.append(make_ratio("K1", capital, level=grade("K1", margin), inputs=required.facts, notes=(note, *required.notes)))
    else:
        ratios.append(make_ratio("K1", capital, level=None, notes=("The bank's own requirement wasn't found",) if capital else ()))
    for code, item in (("K2", "liquidity_coverage_ratio"), ("K3", "net_stable_funding_ratio"), ("K4", "bad_loan_ratio"), ("K5", "cost_to_income_ratio")):
        ratios.append(make_ratio(code, get(item), notes=("Smaller banks don't report this. If so, read K8 and K9 in its place",) if code in ("K2", "K3") and get(item) is None else ()))
    ratios.append(_roe_gap("K6", history, intake, lender))

    deposits, profit = get("deposits_change_quarter"), get("net_profit")
    level = grade("K7", deposits.value) if deposits else None
    notes = []
    if profit and profit.value < 0:
        level = "high"
        notes.append("The bank made a loss for the year")
    if history.said_yes("large_withdrawal_confirmed"):
        level = "high"
        notes.append("The bank or its regulator confirmed a large withdrawal")
    if deposits is None and level is None and profit:
        notes.append("Profit for the year, but the change in deposits wasn't found")
    ratios.append(make_ratio("K7", deposits, result=None if deposits else (NOT_MEANINGFUL if level else None), level=level, inputs=profit.facts if profit else (), notes=tuple(notes)))
    losses, base = get("unrealised_bond_losses"), get("cet1_capital")
    ratios.append(make_ratio("K8", losses / base if losses and base and base.value > 0 else None))
    ratios.append(make_ratio("K9", get("uninsured_deposits_share")))
    return ratios


def insurer_ratios(history: History, intake: Intake, *, lender: bool) -> list[Ratio]:
    get = history.current.get
    solvency = get("solvency_ratio")
    if solvency is None and get("solvency_capital_base") and get("solvency_prescribed_capital") and get("solvency_prescribed_capital").value > 0:
        solvency = get("solvency_capital_base") / get("solvency_prescribed_capital")
    ratios = [make_ratio("N1", solvency)]
    combined = [figures.get("combined_ratio") for figures in [history.current, *history.earlier[:2]]]
    if combined[0] is None:
        ratios.append(make_ratio("N2", None, notes=("Doesn't apply to life insurers. For a general insurer this is an open question",)))
    else:
        level, notes = grade("N2", combined[0].value), []
        if len(combined) == 3 and all(year and year.value > 1 for year in combined):
            improving = combined[0].value < combined[1].value < combined[2].value
            level = "warning" if improving else "high"
            notes.append("Above 100% in each of the last 3 years" + (", but improving each year" if improving else ""))
        ratios.append(make_ratio("N2", combined[0], level=level, notes=tuple(notes)))
    ratios.append(_roe_gap("N3", history, intake, lender))
    return ratios
