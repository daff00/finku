from decimal import Decimal, ROUND_HALF_UP


Money = Decimal
CENT = Decimal("0.01")


def to_money(value: Decimal | str | int) -> Money:
    if isinstance(value, float):
        raise TypeError("Money values must not be floats")
    return Decimal(value)


def quantize_money(value: Money) -> Money:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)
