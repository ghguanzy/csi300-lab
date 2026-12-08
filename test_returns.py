from datetime import date
from decimal import Decimal as D
import unittest

from returns import deposit_xirr


class ReturnTests(unittest.TestCase):
    def test_staggered_investments_and_terminal_day_deposit(self):
        end = date(2027, 1, 1)
        deposits = [(date(2025, 1, 1), D(10000)), (date(2026, 1, 1), D(4000))]
        for extra in (0, 2500):
            flows = deposits + ([(end, D(extra))] if extra else [])
            rate = deposit_xirr(flows, end, D(16500 + extra))
            self.assertAlmostEqual(rate, D("0.10"), places=12)

    def test_loss_and_undefined_same_day_rate(self):
        end = date(2026, 1, 1)
        self.assertAlmostEqual(deposit_xirr([(date(2025, 1, 1), D(100))], end, D(90)),
                               D("-0.1"), places=12)
        self.assertIsNone(deposit_xirr([(end, D(100))], end, D(100)))
