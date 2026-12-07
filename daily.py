"""从按日期排序、交易日齐全的日线生成月末教学记录。"""

from datetime import date
from decimal import Decimal
from itertools import pairwise
from dataclasses import dataclass

from account import Account
from simulation import Period, Record


def monthly_periods(rows: list[dict[str, str]], trading_days: list[date]) -> list[Period]:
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
    return periods


@dataclass(frozen=True)
class DailyValue:
    day: date
    assets: Decimal
    nav: Decimal
    drawdown: Decimal


def daily_values(rows: list[dict[str, str]], trading_days: list[date],
                 records: list[Record], initial: Account) -> list[DailyValue]:
    """以纯现金起步，按成交日更新持仓，按每日收盘价估值。"""
    if initial.shares or initial.dividend_receivable or initial.cash <= 0:
        raise ValueError("Start with positive cash only.")
    days = [date.fromisoformat(row["date"]) for row in rows]
    if days != trading_days or any(a >= b for a, b in pairwise(days)):
        raise ValueError("Expected one chronological close for every trading day.")
    changes = {r.period.execution_date: r.account for r in records}
    if len(changes) != len(records) or changes.keys() - set(days):
        raise ValueError("Execution dates must be distinct and inside the valuation interval.")
    account = initial
    peak = initial.cash
    values = []
    for day, row in zip(days, rows):
        account = changes.get(day, account)
        assets = account.total_assets(Decimal(row["close"]))
        peak = max(peak, assets)
        values.append(DailyValue(day, assets, assets / initial.cash, (peak - assets) / peak))
    return values
