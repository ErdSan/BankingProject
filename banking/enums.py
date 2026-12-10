from enum import Enum


class AccountStatus(str, Enum):
    """Статусы банковского счёта."""
    ACTIVE = "active"
    FROZEN = "frozen"
    CLOSED = "closed"


class Currency(str, Enum):
    """Поддерживаемые валюты."""
    RUB = "RUB"
    USD = "USD"
    EUR = "EUR"
    KZT = "KZT"
    CNY = "CNY"


class ClientStatus(str, Enum):
    """Статусы клиента банка."""
    ACTIVE = "active"
    BLOCKED = "blocked"