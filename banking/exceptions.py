class InvalidOperationError(Exception):
    """Операция недопустима (некорректные параметры)."""


class AccountFrozenError(Exception):
    """Счёт заморожен — операции запрещены."""


class AccountClosedError(Exception):
    """Счёт закрыт — операции запрещены."""


class InsufficientFundsError(Exception):
    """Недостаточно средств на счёте."""

class InvalidAssetTypeError(Exception):
    """Недопустимый тип актива."""