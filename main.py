"""运行课堂信号和独立账户示例，不连接真实交易。"""

import csv
import json
from statistics import stdev
from datetime import date
from decimal import Decimal
from pathlib import Path

from account import Account
from dividend_window import dividend_window_example
from returns import deposit_xirr
from daily import daily_values, monthly_periods, recovery_report
from simulation import Period, buy_and_hold, rebalance, simulate
from strategy import adjustment_amount, target_weight


def account_example() -> None:
    """手工指定成交，说明账户记账；这些成交并非均线策略信号。"""
    account = Account(Decimal("10000"))
    steps = [
        ("initial", Decimal("10"), Decimal("0")),
        ("buy_400", Decimal("10"), Decimal("400")),
        ("price_11", Decimal("11"), Decimal("0")),
        ("sell_200", Decimal("11"), Decimal("-200")),
    ]
    print("\nSeparate bookkeeping example: manually specified trades, NOT strategy trades.")
    print("step          price    cash      shares    ETF_value    total_assets")
    for label, price, change in steps:
        account = account.trade(change, price)
        print(
            f"{label:<12} {price:>6.2f} {account.cash:>9.2f}"
            f" {account.shares:>9.2f} {account.etf_value(price):>12.2f}"
            f" {account.total_assets(price):>15.2f}"
        )


def dividend_example() -> None:
    """用一笔真实分红和假设持仓展示三个日期的账户状态。"""
    path = Path(__file__).resolve().parent / "data" / "510300_dividend_202506.json"
    event = json.loads(path.read_text(encoding="utf-8"))
    registered = Account(cash=Decimal("2000"), shares=Decimal("1000"))
    eligible_shares = registered.shares
    per_share = Decimal(event["cny_per_10_shares"]) / 10
    ex_account = Account(
        cash=registered.cash,
        shares=registered.shares,
        dividend_receivable=eligible_shares * per_share,
    )
    paid = ex_account.settle_dividend()
    print("\n510300 dividend: published dates and rate, hypothetical holdings.")
    print("event    date          shares    cash   receivable")
    for label, day, account in (
        ("record", event["record_date"], registered),
        ("ex", event["ex_date"], ex_account),
        ("payment", event["payment_date"], paid),
    ):
        print(f"{label:<8} {day} {account.shares:>8} {account.cash:>8.2f} {account.dividend_receivable:>10.2f}")


def deposit_purchase_example(rows, trading_days, deposits):
    """独立定投账户：收盘入金，下一开市日尝试用可用现金整手买入。"""
    if [date.fromisoformat(row["date"]) for row in rows] != trading_days:
        raise ValueError("Daily prices must match the trading calendar.")
    if deposits.keys() - set(trading_days) or any(
        not amount.is_finite() or amount < 0 for amount in deposits.values()
    ):
        raise ValueError("Invalid deposit amount or date.")
    account = Account(cash=Decimal("0"))
    pending = False
    print("\nSeparate contribution-only account (synthetic prices)")
    for day, row in zip(trading_days, rows):
        if pending:
            price = Decimal(row["open"])
            account, bought, fee = rebalance(account, price, Decimal("1"))
            print(f"{day} open {price}: bought {bought} shares, fee {fee:.2f}, cash {account.cash:.2f}")
        deposit = deposits.get(day, Decimal("0"))
        pending = deposit > 0
        if pending:
            account = Account(cash=account.cash + deposit, shares=account.shares)
            print(f"{day} after close: deposit {deposit:.2f}, cash {account.cash:.2f}")
    return account


def main() -> None:
    sample_path = Path(__file__).resolve().parent / "data" / "sample_monthly.csv"
    prices: list[Decimal] = []
    previous_month = ""
    periods: list[Period] = []

    print("Synthetic classroom data; NOT actual ETF market prices.")
    print("month     close    mean_3    target_ETF")
    with sample_path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            month = row["month"]
            if month <= previous_month:
                raise ValueError("Months must be unique and chronological.")
            previous_month = month
            prices.append(Decimal(row["close"]))
            periods.append(Period(
                date.fromisoformat(row["signal_date"]), prices[-1],
                date.fromisoformat(row["execution_date"]),
                Decimal(row["execution_price"]),
            ))

            # 每次只传入截至当月的数据，不使用后面的月份。
            weight = target_weight(prices)
            if weight is None:
                mean_text, weight_text = "--", "NO SIGNAL"
            else:
                mean_text = f"{sum(prices[-3:]) / 3:.4f}"
                weight_text = f"{weight:.0%}"
            print(f"{month}   {prices[-1]:.2f}    {mean_text:>7}    {weight_text}")

    amount = adjustment_amount(
        Decimal("10000"), Decimal("6000"), Decimal("0.20")
    )
    print(f"\nAccount example: adjustment = {amount:.2f} CNY")
    print("Positive: buy; negative: sell. No fees or lot-size constraints.")
    print("Signals are known after month-end close; execution is later.")
    account_example()
    print("\nStrategy simulation: later execution, 100-share lots, fee rate 0.03%.")
    print("signal_date execute_date target price  change fee    cash     shares assets   actual_weight")
    initial = Account(Decimal("10000"))
    strategy_records = simulate(periods, initial)
    for record in strategy_records:
        period, account = record.period, record.account
        total = account.total_assets(period.execution_price)
        actual = account.etf_value(period.execution_price) / total if total else Decimal("0")
        target = "--" if record.weight is None else f"{record.weight:.0%}"
        print(
            f"{period.signal_date}  {period.execution_date} {target:>4}"
            f" {period.execution_price:>5.2f} {record.share_change:>6.0f}"
            f" {record.fee:>5.2f} {account.cash:>8.2f} {account.shares:>6.0f}"
            f" {total:>8.2f} {actual:>8.2%}"
        )

    baseline_records = buy_and_hold(strategy_records, initial)
    print("\nSame-date comparison: buy-and-hold buys once at the first strategy signal execution.")
    print("execute_date strategy_assets hold_assets hold_shares hold_fee")
    for strategy_row, hold_row in zip(strategy_records, baseline_records):
        price = strategy_row.period.execution_price
        print(
            f"{strategy_row.period.execution_date}"
            f" {strategy_row.account.total_assets(price):>15.2f}"
            f" {hold_row.account.total_assets(price):>11.2f}"
            f" {hold_row.account.shares:>11.0f} {hold_row.fee:>8.2f}"
        )
    print("\nmethod         final_assets total_return total_fees")
    if strategy_records:
        for label, records in (("strategy", strategy_records), ("buy_and_hold", baseline_records)):
            last = records[-1]
            total = last.account.total_assets(last.period.execution_price)
            total_return = total / initial.cash - 1
            fees = sum((row.fee for row in records), Decimal("0"))
            print(f"{label:<13} {total:>12.2f} {total_return:>12.2%} {fees:>10.2f}")
    print("Returns use ending marked-to-market assets, without final liquidation fees.")
    print("Risk exposure differs. Sparse synthetic data cannot establish strategy superiority.")
    dividend_example()
    daily_path = Path(__file__).resolve().parent / "data" / "sample_daily.csv"
    calendar_path = daily_path.with_name("sample_trading_days.txt")
    trading_days = [date.fromisoformat(day) for day in calendar_path.read_text().splitlines()]
    with daily_path.open(encoding="utf-8", newline="") as file:
        print("\nSynthetic daily rows -> completed monthly periods:")
        rows = list(csv.DictReader(file))
        periods = monthly_periods(rows, trading_days)
        for period in periods:
            print(period)
    # 假设3、4月末已知价格为4.00和4.05，使这四天的练习覆盖一次真实的模拟调仓。
    records = simulate(periods, initial, prior_closes=(Decimal("4.00"), Decimal("4.05")))
    strategy = daily_values(rows, trading_days, records, initial)
    hold = daily_values(rows, trading_days, buy_and_hold(records, initial), initial)
    print("\nSynthetic daily close valuation (no dividends or deposits)")
    print("date        strategy_NAV drawdown  return   hold_NAV drawdown  return")
    for s, h in zip(strategy, hold):
        sr = "--" if s.daily_return is None else f"{s.daily_return:.2%}"
        hr = "--" if h.daily_return is None else f"{h.daily_return:.2%}"
        print(f"{s.day}  {s.nav:>12.6f} {s.drawdown:>8.2%} {sr:>7} "
              f"{h.nav:>10.6f} {h.drawdown:>8.2%} {hr:>7}")
    for label, values in (("strategy", strategy), ("buy-and-hold", hold)):
        returns = [v.daily_return for v in values if v.daily_return is not None]
        volatility = f"{stdev(returns):.2%}" if len(returns) >= 2 else "--"
        print(f"{label} daily volatility ({len(returns)} returns): {volatility}")
    if strategy:
        print(f"Maximum close drawdown: strategy {max(v.drawdown for v in strategy):.2%}, "
              f"buy-and-hold {max(v.drawdown for v in hold):.2%}")
        for label, values in (("strategy", strategy), ("buy-and-hold", hold)):
            print(f"{label} maximum drawdown recovery: {recovery_report(values)}")
    deposits = {trading_days[-1]: Decimal("4000")} if trading_days else {}
    for label, orders in (("strategy", records), ("buy-and-hold", buy_and_hold(records, initial))):
        funded = daily_values(rows, trading_days, orders, initial, deposits=deposits)
        if funded:
            end = funded[-1]
            total_invested = initial.cash + sum(day.deposit for day in funded)
            profit = end.assets - total_invested
            return_on_contributions = profit / total_invested
            time_weighted_return = end.nav - 1  # 期初净值为1，后续净值已剔除入金影响。
            contributions = [(funded[0].day, initial.cash)]
            contributions.extend((day.day, day.deposit) for day in funded if day.deposit)
            annual_rate = deposit_xirr(contributions, end.day, end.assets)
            annual_text = "--" if annual_rate is None else f"{annual_rate:.2%}"
            print(f"{label} after close deposit {end.deposit:.2f}: cash {end.cash:.2f}, "
                  f"assets {end.assets:.2f}, NAV {end.nav:.6f}, drawdown {end.drawdown:.2%}")
            print(f"{label}: invested {total_invested:.2f}, profit {profit:.2f}, "
                  f"return on contributions {return_on_contributions:.2%}, "
                  f"time-weighted return {time_weighted_return:.2%}, "
                  f"annualized XIRR {annual_text} ({(end.day - funded[0].day).days} calendar days)")
    if len(trading_days) >= 2:
        deposit_purchase_example(rows, trading_days, {trading_days[-2]: Decimal("4000")})
    dividend_window_example()


if __name__ == "__main__":
    main()
