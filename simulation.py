"""按月末信号、后续价格成交的教学模拟，所有行情均为虚构。"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

from account import Account
from dividend_window import adjusted_closes
from strategy import target_weight


LOT_SIZE = Decimal("100")
FEE_RATE = Decimal("0.0003")  # 教学假设：双向万分之三，无最低费用。


@dataclass(frozen=True)
class Period:
    signal_date: date
    close: Decimal
    execution_date: date
    execution_price: Decimal
    signal_closes: tuple[Decimal, ...] | None = None


def with_adjusted_signals(periods, daily_closes, dividends):
    """按各期信号日重建最近三个可比月末价。日线须包含除息前收盘。"""
    result = []
    month_ends = []
    for period in periods:
        day = period.signal_date.isoformat()
        history = dict(adjusted_closes(daily_closes, day, dividends))
        if history.get(day) != period.close:
            raise ValueError(f"Missing or inconsistent month-end close: {day}")
        month_ends.append(day)
        window = tuple(history[d] for d in month_ends[-3:])
        result.append(replace(period, signal_closes=window))
    return result


@dataclass(frozen=True)
class Record:
    period: Period
    weight: Decimal | None
    share_change: Decimal
    fee: Decimal
    account: Account


def rebalance(
    account: Account, price: Decimal, weight: Decimal, fee_rate: Decimal = FEE_RATE
) -> tuple[Account, Decimal, Decimal]:
    """以成交前资产计算目标份额，向下取整到100份，预留买入费用。"""
    total = account.total_assets(price)
    if not weight.is_finite() or not 0 <= weight <= 1:
        raise ValueError("Weight must be between zero and one.")
    if not fee_rate.is_finite() or not 0 <= fee_rate <= 1:
        raise ValueError("Fee rate must be between zero and one.")
    if account.shares % LOT_SIZE != 0:
        raise ValueError("This teaching simulation requires holdings in lots of 100.")
    target_shares = (total * weight / price / LOT_SIZE).to_integral_value(
        rounding=ROUND_FLOOR
    ) * LOT_SIZE
    change = target_shares - account.shares

    def fee_for(quantity: Decimal) -> Decimal:
        return (abs(quantity) * price * fee_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    # 目标是成交前资产的比例；买入手续费可能使现金不足，需减少整手数量。
    while change > 0 and change * price + fee_for(change) > account.cash:
        change -= LOT_SIZE
    fee = fee_for(change)
    return account.trade(change, price, fee), change, fee


def simulate(periods: list[Period], initial: Account, *, prior_closes: tuple[Decimal, ...] = (),
             start_date: date | None = None, end_date: date | None = None) -> list[Record]:
    """按成交日划定区间，含首尾两日；开始前的数据用于预热均线。"""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError("Start date must be on or before end date.")
    prices = list(prior_closes)
    account = initial
    records: list[Record] = []
    previous_execution: date | None = None
    for period in periods:
        if period.execution_date <= period.signal_date:
            raise ValueError("Execution must be later than the signal date.")
        if previous_execution is not None and period.signal_date <= previous_execution:
            raise ValueError("Periods must be chronological and non-overlapping.")
        previous_execution = period.execution_date
        if end_date is not None and period.execution_date > end_date:
            continue
        account.total_assets(period.execution_price)  # 无信号时也验证价格。
        prices.append(period.close)
        if period.signal_closes is not None and prior_closes:
            raise ValueError("Include warm-up months in the dated adjustment history.")
        weight = target_weight(prices if period.signal_closes is None else period.signal_closes)
        if start_date is not None and period.execution_date < start_date:
            continue
        change, fee = Decimal("0"), Decimal("0")
        if weight is not None:
            account, change, fee = rebalance(account, period.execution_price, weight)
        records.append(Record(period, weight, change, fee, account))
    return records


def buy_and_hold(reference: list[Record], initial: Account) -> list[Record]:
    """在策略首次产生信号的成交日尽量满仓买入，此后保持份额不变。

    reference 为 simulate 的输出，仅使用其日期、价格及首次非空信号位置。
    即使现金不足一手，首次尝试后也不在未来补买。
    """
    account = initial
    started = False
    records: list[Record] = []
    for row in reference:
        change, fee = Decimal("0"), Decimal("0")
        if not started and row.weight is not None:
            account, change, fee = rebalance(account, row.period.execution_price, Decimal("1"))
            started = True
        records.append(Record(
            row.period, Decimal("1") if started else None, change, fee, account
        ))
    return records
