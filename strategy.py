"""课堂策略：输入截至信号日的价格，输出目标仓位。"""

from decimal import Decimal


def target_weight(prices: list[Decimal]) -> Decimal | None:
    """最近3期均价包含当期；不足3期时不产生信号。"""
    if any(not price.is_finite() or price <= 0 for price in prices):
        raise ValueError("Prices must be finite and positive.")
    if len(prices) < 3:
        return None

    # 比较 price * 3 和总和，避免均值除法舍入影响相等边界。
    if prices[-1] * 3 > sum(prices[-3:], Decimal("0")):
        return Decimal("0.60")
    return Decimal("0.20")


def adjustment_amount(
    total_assets: Decimal, etf_value: Decimal, weight: Decimal
) -> Decimal:
    """理想调整金额：正数买入，负数卖出；不含费用和交易单位。"""
    values = (total_assets, etf_value, weight)
    if any(not value.is_finite() for value in values):
        raise ValueError("Inputs must be finite.")
    if not 0 <= etf_value <= total_assets or not 0 <= weight <= 1:
        raise ValueError("Invalid account values or target weight.")
    return total_assets * weight - etf_value
