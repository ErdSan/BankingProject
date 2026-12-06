from abc import ABC, abstractmethod
from uuid import uuid4

from .enums import AccountStatus, Currency
from .exceptions import (
    AccountFrozenError,
    AccountClosedError,
    InsufficientFundsError,
    InvalidOperationError,
)


class AbstractAccount(ABC):
    """Базовый класс для всех типов счетов."""

    def __init__(self, owner, currency=Currency.RUB, account_number=None):
        if not owner or not owner.strip():
            raise InvalidOperationError("Имя владельца не может быть пустым")

        # Если номер не передан — генерируем короткий UUID
        self.account_number = account_number or uuid4().hex[:8].upper()
        self.owner = owner.strip()
        self.currency = currency

        # защищённые поля: меняются только через методы
        self._balance = 0.0
        self._status = AccountStatus.ACTIVE

    # --- свойства только для чтения ---
    def balance(self):
        return self._balance

    def status(self):
        return self._status

    # --- управление статусом ---
    def freeze(self):
        if self._status == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {self.account_number} закрыт")
        self._status = AccountStatus.FROZEN

    def unfreeze(self):
        if self._status == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {self.account_number} закрыт")
        self._status = AccountStatus.ACTIVE

    def close(self):
        if self._status == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {self.account_number} уже закрыт")
        self._status = AccountStatus.CLOSED

    # --- общие проверки (используются в наследниках) ---
    def _check_status(self):
        if self._status == AccountStatus.FROZEN:
            raise AccountFrozenError(f"Счёт {self.account_number} заморожен")
        if self._status == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {self.account_number} закрыт")

    def _check_amount(self, amount):
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            raise InvalidOperationError(f"Сумма должна быть числом, а не {type(amount).__name__}")
        if amount <= 0:
            raise InvalidOperationError(f"Сумма должна быть больше нуля, получено: {amount}")

    # --- абстрактные методы ---
    @abstractmethod
    def deposit(self, amount):
        pass

    @abstractmethod
    def withdraw(self, amount):
        pass

    @abstractmethod
    def get_account_info(self):
        pass


class BankAccount(AbstractAccount):
    """Обычный банковский счёт."""

    def deposit(self, amount):
        self._check_status()
        self._check_amount(amount)
        self._balance += amount
        return self._balance

    def withdraw(self, amount):
        self._check_status()
        self._check_amount(amount)
        if amount > self._balance:
            raise InsufficientFundsError(
                f"Недостаточно средств: на счёте {self._balance} {self.currency.value}, "
                f"запрошено {amount}"
            )
        self._balance -= amount
        return self._balance

    def get_account_info(self):
        return {
            "тип": type(self).__name__,
            "номер": self.account_number,
            "владелец": self.owner,
            "баланс": self._balance,
            "валюта": self.currency.value,
            "статус": self._status.value,
        }

    def __str__(self):
        last4 = self.account_number[-4:]
        return (
            f"[{type(self).__name__}] {self.owner} | "
            f"****{last4} | "
            f"{self._status.value} | "
            f"{self._balance} {self.currency.value}"
        )