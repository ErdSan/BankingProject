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


class ClientNotFoundError(Exception):
    """Клиент с указанным ID не найден."""


class AccountNotFoundError(Exception):
    """Счёт с указанным номером не найден."""


class AuthenticationError(Exception):
    """Неверный пароль при входе в систему."""


class ClientBlockedError(Exception):
    """Клиент заблокирован после неудачных попыток входа."""


class AgeRestrictionError(Exception):
    """Клиент не достиг совершеннолетия."""


class NightOperationError(Exception):
    """Операции запрещены с 00:00 до 05:00."""