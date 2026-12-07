"""教学账户：记录现金和份额，按指定价格估值及成交。"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Account:
    cash: Decimal
    shares: Decimal = Decimal("0")
    dividend_receivable: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        for value in (self.cash, self.shares, self.dividend_receivable):
            if not value.is_finite() or value < 0:
                raise ValueError("Account balances must be finite and nonnegative.")

    def etf_value(self, price: Decimal) -> Decimal:
        if not price.is_finite() or price <= 0:
            raise ValueError("Price must be finite and positive.")
        return self.shares * price

    def total_assets(self, price: Decimal) -> Decimal:
        return self.cash + self.etf_value(price) + self.dividend_receivable

    def settle_dividend(self) -> "Account":
        """本课假设只有一笔待付红利，发放时全额转入现金。"""
        return Account(
            cash=self.cash + self.dividend_receivable,
            shares=self.shares,
            dividend_receivable=Decimal("0.00"),
        )

    def trade(
        self, share_change: Decimal, price: Decimal, fee: Decimal = Decimal("0")
    ) -> "Account":
        """正份额买入，负份额卖出；费用从现金扣除，不允许借钱或卖空。"""
        self.etf_value(price)  # 同时验证成交价格。
        if not share_change.is_finite():
            raise ValueError("Share change must be finite.")
        if not fee.is_finite() or fee < 0 or (share_change == 0 and fee != 0):
            raise ValueError("Fee must be nonnegative and zero when no trade occurs.")
        return Account(
            cash=self.cash - share_change * price - fee,
            shares=self.shares + share_change,
            dividend_receivable=self.dividend_receivable,
        )
