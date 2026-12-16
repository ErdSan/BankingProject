from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .exceptions import InvalidOperationError

# Все денежные суммы округляем до копеек/центов.
MONEY_PLACES = Decimal("0.01")
ZERO_MONEY = Decimal("0.00")


def to_money(value, field_name="Сумма", allow_zero=False):
    """Преобразует значение в Decimal-деньги и проверяет его.

    Принимает int, float, str, Decimal. bool, NaN и бесконечность запрещены.
    Float сначала переводится в строку, чтобы не тащить двоичный хвост.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise InvalidOperationError(
            f"{field_name} должна быть числом, получено: {value!r}"
        )

    try:
        if isinstance(value, float):
            text = repr(value)
            decimal_value = Decimal(text)
        elif isinstance(value, str):
            decimal_value = Decimal(value.strip())
        else:
            decimal_value = Decimal(value)
    except (InvalidOperation, ValueError):
        raise InvalidOperationError(
            f"{field_name} должна быть корректным числом, получено: {value!r}"
        )

    if not decimal_value.is_finite():
        raise InvalidOperationError(
            f"{field_name} должна быть конечным числом, получено: {value!r}"
        )

    decimal_value = decimal_value.quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)

    if allow_zero:
        if decimal_value < ZERO_MONEY:
            raise InvalidOperationError(
                f"{field_name} не может быть отрицательной: {decimal_value}"
            )
    else:
        if decimal_value <= ZERO_MONEY:
            raise InvalidOperationError(
                f"{field_name} должна быть больше нуля, получено: {decimal_value}"
            )

    return decimal_value


def to_decimal(value, field_name="Значение"):
    """Преобразует число в Decimal (для ставок и технических значений)."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise InvalidOperationError(
            f"{field_name} должно быть числом, получено: {value!r}"
        )
    try:
        decimal_value = Decimal(str(value)) if isinstance(value, float) else Decimal(value)
    except (InvalidOperation, ValueError):
        raise InvalidOperationError(
            f"{field_name} должно быть корректным числом, получено: {value!r}"
        )
    if not decimal_value.is_finite():
        raise InvalidOperationError(
            f"{field_name} должно быть конечным числом, получено: {value!r}"
        )
    return decimal_value


def money(value):
    """Преобразует Decimal/число в денежное значение с 2 знаками."""
    if isinstance(value, Decimal):
        return value.quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)
    return to_money(value, allow_zero=True)