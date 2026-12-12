"""核对信号时序、成交定价、整手约束和费用。"""

import unittest
from datetime import date
from decimal import Decimal as D

from account import Account
from simulation import Period, Record, buy_and_hold, rebalance, simulate


def sample_periods(last_price: str = "10.20") -> list[Period]:
    return [
        Period(date(2026, 1, 30), D("10"), date(2026, 2, 2), D("10.1")),
        Period(date(2026, 2, 27), D("10.2"), date(2026, 3, 2), D("10.3")),
        Period(date(2026, 3, 31), D("10.1"), date(2026, 4, 1), D(last_price)),
    ]


class SimulationTests(unittest.TestCase):
    def test_signal_inside_window_execution_outside(self) -> None:
        periods = sample_periods()
        account = Account(D("10000"))
        # 3月31日已经知道信号，但4月1日才能成交。
        march = simulate(periods, account, end_date=date(2026, 3, 31))
        self.assertEqual(march, simulate(periods[:2], account))
        april = simulate(periods, account, start_date=date(2026, 4, 1), end_date=date(2026, 4, 1))
        self.assertEqual(len(april), 1)
        self.assertEqual(april[0].share_change, D("100"))
        with self.assertRaises(ValueError):
            simulate(periods, account, start_date=date(2026, 4, 1), end_date=date(2026, 3, 31))

    def test_warm_up_uses_prices_without_carrying_early_trades(self) -> None:
        periods = sample_periods()
        periods.append(Period(date(2026, 4, 30), D("11"), date(2026, 5, 6), D("10")))
        initial = Account(D("10000"))
        start = date(2026, 5, 6)
        records = simulate(periods, initial, start_date=start)
        self.assertEqual(len(records), 1)
        first = records[0]
        self.assertEqual(first.period.execution_date, start)
        self.assertEqual((first.weight, first.share_change, first.account.cash),
                         (D("0.60"), D("600"), D("3998.20")))
        baseline = buy_and_hold(records, initial)
        self.assertEqual((baseline[0].period.execution_date, baseline[0].share_change),
                         (start, D("900")))

    def test_dividend_survives_sale_then_moves_to_cash_once(self) -> None:
        initial = Account(cash=D("2000"), shares=D("1000"), dividend_receivable=D("123"))
        sold, change, fee = rebalance(initial, D("4.800"), D("0.60"))
        self.assertEqual((change, fee), (D("-200"), D("0.29")))
        self.assertEqual((sold.cash, sold.dividend_receivable), (D("2959.71"), D("123")))
        paid = sold.settle_dividend()
        self.assertEqual(paid, Account(D("3082.71"), D("800")))
        self.assertEqual(paid.total_assets(D("4.800")), D("6922.71"))
        self.assertEqual(paid.total_assets(D("4.800")), sold.total_assets(D("4.800")))
        self.assertEqual(paid.settle_dividend(), paid)

    def test_no_signal_keeps_existing_position(self) -> None:
        account = Account(D("6000"), D("400"))
        records = simulate(sample_periods()[:2], account)
        self.assertTrue(all(row.account == account for row in records))
        self.assertTrue(all(row.weight is None and row.fee == 0 for row in records))

    def test_execution_price_sizes_order_but_does_not_change_signal(self) -> None:
        normal = simulate(sample_periods(), Account(D("10000")))[-1]
        gap_down = simulate(sample_periods("9"), Account(D("10000")))[-1]
        self.assertEqual(normal.weight, D("0.20"))
        self.assertEqual(gap_down.weight, normal.weight)
        # 2000元目标金额：10.20元只能买100份，9元可以买200份。
        self.assertEqual(normal.share_change, D("100"))
        self.assertEqual(gap_down.share_change, D("200"))
        self.assertEqual(normal.fee, D("0.31"))
        self.assertEqual(normal.account.cash, D("8979.69"))
        self.assertEqual(normal.account.total_assets(D("10.2")), D("9999.69"))

    def test_future_period_cannot_change_previous_records(self) -> None:
        periods = sample_periods()
        prefix = simulate(periods, Account(D("10000")))
        periods.append(Period(date(2026, 4, 30), D("100"), date(2026, 5, 6), D("101")))
        self.assertEqual(simulate(periods, Account(D("10000")))[:3], prefix)

    def test_full_target_reserves_fee_and_zero_trade_has_no_fee(self) -> None:
        account, change, fee = rebalance(Account(D("10000")), D("10"), D("1"))
        self.assertEqual((change, fee, account.cash), (D("900"), D("2.70"), D("997.30")))
        same, change, fee = rebalance(account, D("10"), D("1"))
        self.assertEqual((same, change, fee), (account, D("0"), D("0")))

    def test_sale_uses_execution_assets_and_deducts_fee(self) -> None:
        initial = Account(D("4000"), D("600"))
        account, change, fee = rebalance(initial, D("11"), D("0.2"))
        self.assertEqual((change, fee), (D("-500"), D("1.65")))
        self.assertEqual((account.cash, account.shares), (D("9498.35"), D("100")))
        self.assertEqual(account.total_assets(D("11")), initial.total_assets(D("11")) - fee)

    def test_execution_order_rejected(self) -> None:
        bad = Period(date(2026, 1, 30), D("10"), date(2026, 1, 30), D("10"))
        with self.assertRaises(ValueError):
            simulate([bad], Account(D("10000")))
        with self.assertRaises(ValueError):
            simulate(list(reversed(sample_periods())), Account(D("10000")))

    def test_baseline_buys_on_common_start_and_then_holds(self) -> None:
        periods = sample_periods()
        periods.append(Period(date(2026, 4, 30), D("9"), date(2026, 5, 6), D("11")))
        initial = Account(D("10000"))
        reference = simulate(periods, initial)
        baseline = buy_and_hold(reference, initial)
        self.assertEqual([row.share_change for row in baseline], [D("0"), D("0"), D("900"), D("0")])
        self.assertEqual(baseline[2].fee, D("2.75"))
        self.assertEqual(baseline[2].account.cash, D("817.25"))
        self.assertEqual(baseline[3].account, baseline[2].account)
        self.assertEqual(baseline[3].fee, D("0"))
        self.assertEqual(baseline[3].account.total_assets(D("11")), D("10717.25"))

    def test_baseline_without_signal_or_without_enough_cash(self) -> None:
        initial = Account(D("100"))
        reference = simulate(sample_periods(), initial)
        reference.append(Record(
            Period(date(2026, 4, 30), D("0.5"), date(2026, 5, 6), D("0.5")),
            D("0.2"), D("0"), D("0"), initial,
        ))
        baseline = buy_and_hold(reference, initial)
        self.assertTrue(all(row.account == initial and row.fee == 0 for row in baseline))
        self.assertEqual(buy_and_hold([], initial), [])


if __name__ == "__main__":
    unittest.main()
