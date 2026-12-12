"""实验01开发段：510300未复权开收盘价、按日记账、月度成交。"""
import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from account import Account
from daily import DailyValue, monthly_periods, recovery_report
from simulation import rebalance
from strategy import target_weight

DATA = Path(__file__).resolve().parent / "data"


def read_rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def run():
    rows = read_rows("510300_history.csv")
    sessions = (DATA / "sh_index_sessions.txt").read_text().splitlines()
    if [r["date"] for r in rows] != sessions:
        raise ValueError("ETF sessions differ from Shanghai index sessions.")
    events = read_rows("510300_dividends.csv")
    for e in events:
        if not (e["record"] < e["ex"] <= e["pay"] and
                all(e[k] in sessions for k in ("record", "ex", "pay"))):
            raise ValueError(f"Invalid dividend dates: {e}")
    rows = [r for r in rows if r["date"] <= "2020-12-31"]
    periods = monthly_periods(rows, [date.fromisoformat(r["date"]) for r in rows],
                              dividends=[(e["ex"], D(e["per_share"])) for e in events])
    weights = {p.execution_date.isoformat(): target_weight(p.signal_closes) for p in periods}
    for name in ("strategy", "hold"):
        account = Account(D("10000"))
        fees = exposure_sum = D(0)
        values = []
        peak = D("10000")
        max_drawdown = D(0)
        started = False
        claims = {}
        for r in rows:
            day = r["date"]
            if day < "2016-01-01":
                continue
            for e in events:
                if day == e["ex"]:
                    account = replace(account, dividend_receivable=account.dividend_receivable + claims[e["ex"]])
                if day == e["pay"]:
                    paid = claims.pop(e["ex"])
                    account = replace(account, cash=account.cash + paid,
                                      dividend_receivable=account.dividend_receivable - paid)
                    if day == "2016-01-25":
                        print(name, day, "paid", paid)
            weight = weights.get(day)
            if weight is not None and (name == "strategy" or not started):
                account, change, fee = rebalance(account, D(r["open"]), weight if name == "strategy" else D(1))
                if not started:
                    print(name, day, "first open", r["open"], "shares", change, "fee", fee)
                fees += fee
                started = True
            for e in events:
                if day == e["record"]:
                    claims[e["ex"]] = account.shares * D(e["per_share"])
            assets = account.total_assets(D(r["close"]))
            peak = max(peak, assets)
            drawdown = 1 - assets / peak
            max_drawdown = max(max_drawdown, drawdown)
            exposure_sum += account.etf_value(D(r["close"])) / assets
            values.append(DailyValue(date.fromisoformat(day), assets, assets / 10000, drawdown))
        print(f"{name} final {assets:.2f}, return {assets / 10000 - 1:.2%}, "
              f"maximum close drawdown {max_drawdown:.2%}, fees {fees:.2f}")
        print(f"{len(values)} sessions, average ETF weight {exposure_sum / len(values):.2%}, "
              f"{recovery_report(values)}")


if __name__ == "__main__":
    run()
