from decimal import Decimal

from .enums import Currency
from .exceptions import InvalidOperationError
from .money import to_money, money

# Учебные курсы валют к рублю (единое место для всего проекта)
RATES_TO_RUB = {
    Currency.RUB: Decimal("1.00"),
    Currency.USD: Decimal("90.00"),
    Currency.EUR: Decimal("100.00"),
    Currency.KZT: Decimal("0.20"),
    Currency.CNY: Decimal("12.00"),
}


def _check_currency(currency):
    if not isinstance(currency, Currency):
        raise InvalidOperationError("Валюта должна быть экземпляром Currency")


def to_rub(amount, currency):
    """Переводит сумму в рубли по учебному курсу."""
    _check_currency(currency)
    amount = to_money(amount, "Сумма", allow_zero=True)
    return money(amount * RATES_TO_RUB[currency])


def convert(amount, source, target):
    """Переводит сумму из одной валюты в другую."""
    _check_currency(source)
    _check_currency(target)
    amount = to_money(amount, "Сумма", allow_zero=True)
    if source == target:
        return money(amount)
    result = amount * RATES_TO_RUB[source] / RATES_TO_RUB[target]
    return money(result)
