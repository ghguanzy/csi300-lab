"""运行课堂示例：只输出信号和调整金额，不模拟收益、不下单。"""

import csv
from decimal import Decimal
from pathlib import Path

from strategy import adjustment_amount, target_weight


def main() -> None:
    sample_path = Path(__file__).resolve().parent / "data" / "sample_monthly.csv"
    prices: list[Decimal] = []
    previous_month = ""

    print("Synthetic classroom data; NOT actual ETF market prices.")
    print("month     close    mean_3    target_ETF")
    with sample_path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            month = row["month"]
            if month <= previous_month:
                raise ValueError("Months must be unique and chronological.")
            previous_month = month
            prices.append(Decimal(row["close"]))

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


if __name__ == "__main__":
    main()
