"""从按日期排序、交易日齐全的日线生成月末教学记录。"""

from datetime import date
from decimal import Decimal
from itertools import pairwise
from dataclasses import dataclass

from account import Account
from simulation import Period, Record, with_adjusted_signals


def monthly_periods(rows: list[dict[str, str]], trading_days: list[date], *,
                    dividends: list[tuple[str, Decimal]] | None = None) -> list[Period]:
    """trading_days 是独立日历中本次核对区间内的开市日，含首尾。"""
    if any(first >= second for first, second in pairwise(trading_days)):
        raise ValueError("Calendar dates must be unique and in ascending order.")
    prices = {}
    previous_date = None
    for row in rows:
        day = date.fromisoformat(row["date"])
        if previous_date is not None and day <= previous_date:
            raise ValueError("Daily rows must have unique dates in ascending order.")
        prices[day] = row
        previous_date = day
    unexpected = prices.keys() - set(trading_days)
    if unexpected:
        raise ValueError(f"Date outside supplied trading calendar: {min(unexpected)}")

    periods = []
    for signal_date, execution_date in pairwise(trading_days):
        if (signal_date.year, signal_date.month) != (execution_date.year, execution_date.month):
            if signal_date not in prices:
                raise ValueError(f"Missing month-end signal price: {signal_date}")
            if execution_date not in prices:
                raise ValueError(f"Missing next-session execution price: {execution_date}")
            periods.append(Period(
                signal_date=signal_date,
                close=Decimal(prices[signal_date]["close"]),
                execution_date=execution_date,
                execution_price=Decimal(prices[execution_date]["open"]),
            ))
    if dividends:
        # 除息系数需要紧邻除息日的前一交易日原始收盘价。
        event_dates = {date.fromisoformat(day) for day, _ in dividends}
        for previous, current in pairwise(trading_days):
            if current in event_dates and previous not in prices:
                raise ValueError(f"Missing pre-dividend close: {previous}")
        closes = [(row["date"], row["close"]) for row in rows]
        return with_adjusted_signals(periods, closes, dividends)
    return periods


@dataclass(frozen=True)
class DailyValue:
    day: date
    assets: Decimal
    nav: Decimal
    drawdown: Decimal
    daily_return: Decimal | None = None
    deposit: Decimal = Decimal("0")
    cash: Decimal = Decimal("0")


def daily_values(rows: list[dict[str, str]], trading_days: list[date],
                 records: list[Record], initial: Account, *,
                 deposits: dict[date, Decimal] | None = None) -> list[DailyValue]:
    """按已有成交记录估值；指定日期收盘后入金，追加资金保留为现金。"""
    if initial.shares or initial.dividend_receivable or initial.cash <= 0:
        raise ValueError("Start with positive cash only.")
    days = [date.fromisoformat(row["date"]) for row in rows]
    if days != trading_days or any(a >= b for a, b in pairwise(days)):
        raise ValueError("Expected one chronological close for every trading day.")
    changes = {r.period.execution_date: r.account for r in records}
    if len(changes) != len(records) or changes.keys() - set(days):
        raise ValueError("Execution dates must be distinct and inside the valuation interval.")
    deposits = deposits or {}
    if deposits.keys() - set(days) or any(not d.is_finite() or d < 0 for d in deposits.values()):
        raise ValueError("Deposits must be nonnegative finite amounts on valuation dates.")
    account = initial
    extra_cash = Decimal("0")
    peak = Decimal("1")
    values = []
    for day, row in zip(days, rows):
        account = changes.get(day, account)
        before = account.total_assets(Decimal(row["close"])) + extra_cash
        if values and values[-1].assets > 0:
            daily_return = before / values[-1].assets - 1
        else:
            daily_return = None
        if extra_cash and values:
            if daily_return is None:
                raise ValueError("Cannot link returns after a zero balance.")
            nav = values[-1].nav * (1 + daily_return)
        else:
            nav = before / initial.cash
        peak = max(peak, nav)
        deposit = deposits.get(day, Decimal("0"))
        extra_cash += deposit
        values.append(DailyValue(day, before + deposit, nav, (peak - nav) / peak,
                                 daily_return, deposit, account.cash + extra_cash))
    return values


def recovery_report(values: list[DailyValue]) -> str:
    """首个最大回撤的恢复情况；交易日数按相邻收盘记录的间隔计算。"""
    if not values:
        return "no observations"
    trough = max(range(len(values)), key=lambda i: values[i].drawdown)
    if values[trough].drawdown == 0:
        return "no drawdown"
    # -1 表示第一次收盘前的初始净值，当日收盘就可能已经亏损。
    peak = trough - 1
    while peak >= 0 and values[peak].drawdown > 0:
        peak -= 1
    peak_label = str(values[peak].day) if peak >= 0 else "initial balance"
    details = f"peak {peak_label}, trough {values[trough].day}"
    for i in range(trough + 1, len(values)):
        if values[i].drawdown == 0:
            return (f"{details}, recovered {values[i].day}; "
                    f"{i - peak} sessions from peak, {i - trough} from trough")
    elapsed = len(values) - 1 - peak
    return f"{details}, unrecovered as of {values[-1].day}; {elapsed} sessions since peak"
