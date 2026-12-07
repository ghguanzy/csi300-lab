import unittest
from datetime import date

from daily import monthly_periods


class CalendarTests(unittest.TestCase):
    def test_missing_boundary_price_cannot_move_signal_or_execution(self):
        days = [date.fromisoformat(s) for s in
                ("2026-05-28", "2026-05-29", "2026-06-01", "2026-06-02")]
        for missing in (days[1], days[2]):
            with self.subTest(missing=missing):
                rows = [dict(date=d.isoformat(), open="4", close="5") for d in days if d != missing]
                with self.assertRaisesRegex(ValueError, missing.isoformat()):
                    monthly_periods(rows, days)
