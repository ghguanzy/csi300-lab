"""定投账户的资金加权年化收益率。"""

from datetime import date
from decimal import Decimal


def deposit_xirr(contributions: list[tuple[date, Decimal]], end_day: date,
                 end_assets: Decimal) -> Decimal | None:
    """按实际天数/365计算。输入为正数入金，以及一次期末账户估值。"""
    if not end_assets.is_finite() or end_assets < 0:
        raise ValueError("Invalid terminal value.")
    target = end_assets
    earlier = []
    for day, amount in contributions:
        if day > end_day or not amount.is_finite() or amount <= 0:
            raise ValueError("Expected a positive deposit on or before the valuation date.")
        if day == end_day:
            target -= amount  # 当天入金和估值之间没有计息时间。
        else:
            earlier.append(((end_day - day).days, amount))
    if not earlier or target <= 0:
        return None  # 无法确定大于-100%的唯一年化率
    total = sum(amount for _, amount in earlier)
    if target == total:
        return Decimal(0)

    # 假设所有钱都投入最短或最长天数，得到每日对数增长率的两个边界。
    log_growth = (target / total).ln()
    durations = [days for days, _ in earlier]
    low, high = sorted((log_growth / min(durations), log_growth / max(durations)))
    for _ in range(96):
        mid = (low + high) / 2
        if mid == low or mid == high:
            break
        value = sum(amount * (mid * days).exp() for days, amount in earlier)
        if value < target:
            low = mid
        else:
            high = mid
    return (((low + high) / 2) * 365).exp() - 1
