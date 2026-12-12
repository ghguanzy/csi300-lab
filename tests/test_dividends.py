import unittest
from datetime import date
from decimal import Decimal as D

from dividend_window import adjusted_closes
from daily import monthly_periods
from strategy import target_weight
from account import Account
from simulation import simulate


class DividendTests(unittest.TestCase):
    def test_two_events_at_successive_signal_dates(self):
        closes = [("2026-01-30", "10"), ("2026-02-02", "9"), ("2026-02-27", "9"),
                  ("2026-03-02", "8.1"), ("2026-03-31", "8.2")]
        events = [("2026-02-02", D("1")), ("2026-03-02", D("0.9"))]
        february = adjusted_closes(closes, "2026-02-27", events)
        self.assertEqual([p for _, p in february], [D("9")] * 3)
        march = dict(adjusted_closes(closes, "2026-03-31", events))
        monthly = [march[day] for day in ("2026-01-30", "2026-02-27", "2026-03-31")]
        self.assertEqual(monthly, [D("8.1"), D("8.1"), D("8.2")])
        self.assertEqual(target_weight(monthly), D("0.60"))

        rows = [dict(date=d, open=p, close=p) for d, p in closes + [("2026-04-01", "8.5")]]
        calendar = [date.fromisoformat(row["date"]) for row in rows]
        inputs = monthly_periods(rows, calendar, dividends=events)
        raw_record = simulate(monthly_periods(rows, calendar), Account(D("10000")))[-1]
        self.assertEqual((raw_record.weight, raw_record.share_change), (D("0.20"), D("200")))
        self.assertEqual(inputs[1].signal_closes, (D("9"), D("9")))
        record = simulate(inputs, Account(D("10000")))[-1]
        self.assertEqual((record.weight, record.share_change), (D("0.60"), D("700")))
        self.assertEqual(record.account.cash, D("4048.21"))
