class BankError(Exception):
    """Базовое исключение для всех ошибок банка."""


class InvalidOperationError(BankError):
    """Операция недопустима (некорректные параметры)."""


class AccountFrozenError(BankError):
    """Счёт заморожен — операции запрещены."""


class AccountClosedError(BankError):
    """Счёт закрыт — операции запрещены."""


class InsufficientFundsError(BankError):
    """Недостаточно средств на счёте."""


class InvalidAssetTypeError(BankError):
    """Недопустимый тип актива."""


class ClientNotFoundError(BankError):
    """Клиент с указанным ID не найден."""


class AccountNotFoundError(BankError):
    """Счёт с указанным номером не найден."""


class AuthenticationError(BankError):
    """Неверный пароль при входе в систему."""


class ClientBlockedError(BankError):
    """Клиент заблокирован после неудачных попыток входа."""


class AgeRestrictionError(BankError):
    """Клиент не достиг совершеннолетия."""


class NightOperationError(BankError):
    """Операции запрещены с 00:00 до 05:00."""


class TransactionNotFoundError(BankError):
    """Транзакция с указанным ID не найдена."""
