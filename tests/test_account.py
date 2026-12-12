"""验证记账守恒、价格变化和资金/份额约束。"""

import unittest
from decimal import Decimal as D

from account import Account


class AccountTests(unittest.TestCase):
    def test_trades_preserve_assets_at_same_price(self) -> None:
        initial = Account(D("10000"))
        bought = initial.trade(D("400"), D("10"))
        self.assertEqual((bought.cash, bought.shares), (D("6000"), D("400")))
        self.assertEqual(bought.total_assets(D("10")), initial.total_assets(D("10")))
        sold = bought.trade(D("-200"), D("11"))
        self.assertEqual((sold.cash, sold.shares), (D("8200"), D("200")))
        self.assertEqual(sold.total_assets(D("11")), bought.total_assets(D("11")))

    def test_price_changes_assets_without_changing_holdings(self) -> None:
        account = Account(D("6000"), D("400"))
        self.assertEqual(account.total_assets(D("11")), D("10400"))
        self.assertEqual(account.total_assets(D("9")), D("9600"))
        self.assertEqual((account.cash, account.shares), (D("6000"), D("400")))

    def test_insufficient_cash_or_shares_rejected(self) -> None:
        account = Account(D("100"), D("10"))
        for change in (D("11"), D("-11")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                account.trade(change, D("10"))
        self.assertEqual((account.cash, account.shares), (D("100"), D("10")))

    def test_invalid_values_rejected(self) -> None:
        account = Account(D("100"))
        for price in (D("0"), D("-1"), D("NaN"), D("Infinity")):
            with self.subTest(price=price), self.assertRaises(ValueError):
                account.total_assets(price)
        with self.assertRaises(ValueError):
            account.trade(D("NaN"), D("10"))
        with self.assertRaises(ValueError):
            Account(D("-1"))


if __name__ == "__main__":
    unittest.main()
