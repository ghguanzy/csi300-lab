"""按510300历史收盘价核对一笔分红，持仓和现金为教学假设。"""

import json
from decimal import Decimal
from pathlib import Path

from account import Account


def signal_closes(closes, as_of, ex_date, per_share):
    """保留单次现金分红的调用方式。"""
    return adjusted_closes(closes, as_of, [(ex_date, per_share)])


def adjusted_closes(closes, as_of, dividends):
    """日期为 ISO 字符串；日线按时间排序且包含各除息前一交易日。"""
    raw = [(day, Decimal(price)) for day, price in closes if day <= as_of]
    adjusted = raw
    amounts = {}
    for ex_date, amount in dividends:
        if ex_date <= as_of:
            if not amount.is_finite() or amount < 0:
                raise ValueError("Invalid cash dividend.")
            amounts[ex_date] = amounts.get(ex_date, Decimal("0")) + amount
    for ex_date, amount in sorted(amounts.items()):
        previous = next((price for day, price in reversed(raw) if day < ex_date), None)
        if previous is None:
            continue
        if amount >= previous:
            raise ValueError("Dividend must be smaller than previous close.")
        factor = (previous - amount) / previous
        adjusted = [(day, price * factor if day < ex_date else price) for day, price in adjusted]
    return adjusted


def dividend_window_example() -> None:
    path = Path(__file__).resolve().parent / "data" / "510300_202601_dividend_window.json"
    window = json.loads(path.read_text(encoding="utf-8"))
    account = Account(cash=Decimal("2000"), shares=Decimal("1000"))
    eligible_shares = None
    print("\n510300 historical closes, hypothetical fixed holdings")
    print("date        close   cash      receivable  assets")
    for day, raw_close in window["closes"]:
        if day == window["record_date"]:
            eligible_shares = account.shares
        elif day == window["ex_date"]:
            if eligible_shares is None:
                raise ValueError("Missing record-date holdings.")
            dividend = eligible_shares * Decimal(window["cny_per_10_shares"]) / 10
            account = Account(account.cash, account.shares, dividend_receivable=dividend)
        elif day == window["payment_date"]:
            account = account.settle_dividend()
        close = Decimal(raw_close)
        print(f"{day}  {close:.3f}  {account.cash:8.2f}  "
              f"{account.dividend_receivable:8.2f}  {account.total_assets(close):8.2f}")
    print("\nSignal history as of ex-date (proportional dividend adjustment)")
    for day, price in signal_closes(window["closes"], window["ex_date"], window["ex_date"],
                                    Decimal(window["cny_per_10_shares"]) / 10):
        print(f"{day}  {price:.3f}")
