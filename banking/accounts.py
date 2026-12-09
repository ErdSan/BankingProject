from abc import ABC, abstractmethod
from uuid import uuid4

from .enums import AccountStatus, Currency
from .exceptions import (
    AccountFrozenError,
    AccountClosedError,
    InsufficientFundsError,
    InvalidOperationError,
    InvalidAssetTypeError,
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


# ============================================================
#  SavingsAccount — сберегательный счёт
# ============================================================
class SavingsAccount(BankAccount):
    """Сберегательный счёт: нельзя снять ниже min_balance, начисляются проценты."""

    def __init__(self, owner, currency=Currency.RUB,
                 min_balance=0.0, monthly_rate=0.01):
        super().__init__(owner, currency)
        if min_balance < 0:
            raise InvalidOperationError("min_balance не может быть отрицательным")
        if monthly_rate < 0:
            raise InvalidOperationError("Ставка не может быть отрицательной")
        self.min_balance = min_balance
        # доля: 0.01 = 1% в месяц
        self.monthly_rate = monthly_rate

    def withdraw(self, amount):
        self._check_status()
        self._check_amount(amount)
        max_withdraw = self._balance - self.min_balance
        if amount > max_withdraw:
            raise InsufficientFundsError(
                f"Нельзя снять больше {max_withdraw}: на счёте {self._balance}, "
                f"минимальный остаток {self.min_balance}"
            )
        self._balance -= amount
        return self._balance

    def apply_monthly_interest(self):
        """Начисляет проценты за месяц. Возвращает сумму начисления."""
        self._check_status()
        interest = self._balance * self.monthly_rate
        self._balance += interest
        return interest

    def get_account_info(self):
        info = super().get_account_info()
        info["min_balance"] = self.min_balance
        info["monthly_rate"] = self.monthly_rate
        return info

    def __str__(self):
        base = super().__str__()
        return (
            f"{base} | min_balance={self.min_balance} | "
            f"ставка={self.monthly_rate * 100:.2f}%/мес"
        )


# ============================================================
#  PremiumAccount — премиум-счёт
# ============================================================
class PremiumAccount(BankAccount):
    """Премиум-счёт: овердрафт, повышенный лимит снятия, фиксированная комиссия."""

    def __init__(self, owner, currency=Currency.RUB,
                 overdraft_limit=5000.0, commission=50.0,
                 withdrawal_limit=100_000.0):
        super().__init__(owner, currency)
        if overdraft_limit < 0:
            raise InvalidOperationError("Овердрафт не может быть отрицательным")
        if commission < 0:
            raise InvalidOperationError("Комиссия не может быть отрицательной")
        if withdrawal_limit <= 0:
            raise InvalidOperationError("Лимит снятия должен быть больше нуля")
        self.overdraft_limit = overdraft_limit
        self.commission = commission
        self.withdrawal_limit = withdrawal_limit

    def withdraw(self, amount):
        self._check_status()
        self._check_amount(amount)

        if amount > self.withdrawal_limit:
            raise InvalidOperationError(
                f"Превышен лимит снятия за одну операцию: "
                f"{self.withdrawal_limit} {self.currency.value}"
            )

        total = amount + self.commission
        available = self._balance + self.overdraft_limit  # баланс может уйти в минус
        if total > available:
            raise InsufficientFundsError(
                f"Недостаточно средств с учётом овердрафта: "
                f"доступно {available}, нужно {total} "
                f"(включая комиссию {self.commission})"
            )

        self._balance -= total
        return self._balance

    def get_account_info(self):
        info = super().get_account_info()
        info["overdraft_limit"] = self.overdraft_limit
        info["commission"] = self.commission
        info["withdrawal_limit"] = self.withdrawal_limit
        return info

    def __str__(self):
        base = super().__str__()
        return (
            f"{base} | овердрафт до {self.overdraft_limit} | "
            f"комиссия {self.commission} | лимит {self.withdrawal_limit}"
        )


# ============================================================
#  InvestmentAccount — инвестиционный счёт
# ============================================================
class InvestmentAccount(BankAccount):
    """Инвестиционный счёт: свободные деньги + портфель stocks/bonds/etf."""

    ALLOWED_ASSETS = ("stocks", "bonds", "etf")

    def __init__(self, owner, currency=Currency.RUB):
        super().__init__(owner, currency)
        self.portfolio = {asset: 0.0 for asset in self.ALLOWED_ASSETS}

    def invest(self, asset_type, amount):
        """Переводит сумму со свободного баланса в выбранный актив."""
        self._check_status()

        if asset_type not in self.ALLOWED_ASSETS:
            raise InvalidAssetTypeError(
                f"Недопустимый тип актива: {asset_type!r}. "
                f"Допустимые: {', '.join(self.ALLOWED_ASSETS)}"
            )

        self._check_amount(amount)

        if amount > self._balance:
            raise InsufficientFundsError(
                f"Недостаточно средств для инвестиций: "
                f"на счёте {self._balance}, нужно {amount}"
            )

        self._balance -= amount
        self.portfolio[asset_type] += amount
        return self.portfolio[asset_type]

    def withdraw(self, amount):
        # Снимаем только свободные деньги; портфель не трогаем.
        return super().withdraw(amount)

    def project_yearly_growth(self, growth_rates):
        """Считает ожидаемый годовой прирост по ставкам {актив: доля}."""
        if not isinstance(growth_rates, dict):
            raise InvalidOperationError("growth_rates должен быть словарём")

        for asset_type, rate in growth_rates.items():
            if asset_type not in self.ALLOWED_ASSETS:
                raise InvalidAssetTypeError(
                    f"Недопустимый тип актива в growth_rates: {asset_type!r}"
                )
            if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate < 0:
                raise InvalidOperationError(
                    f"Ставка для {asset_type} должна быть неотрицательным числом"
                )

        breakdown = {}
        total_growth = 0.0
        total_projected = 0.0

        for asset_type, invested in self.portfolio.items():
            rate = growth_rates.get(asset_type, 0.0)
            growth = invested * rate
            projected = invested + growth
            breakdown[asset_type] = {
                "вложено": round(invested, 2),
                "ставка": rate,
                "прирост": round(growth, 2),
                "прогноз": round(projected, 2),
            }
            total_growth += growth
            total_projected += projected

        breakdown["итого_вложено"] = round(sum(self.portfolio.values()), 2)
        breakdown["итого_прирост"] = round(total_growth, 2)
        breakdown["итого_прогноз"] = round(total_projected, 2)
        return breakdown

    def get_account_info(self):
        info = super().get_account_info()
        info["портфель"] = {k: round(v, 2) for k, v in self.portfolio.items()}
        info["всего_инвестировано"] = round(sum(self.portfolio.values()), 2)
        return info

    def __str__(self):
        base = super().__str__()
        parts = [f"{k}={v:.2f}" for k, v in self.portfolio.items() if v > 0]
        portfolio_str = ", ".join(parts) if parts else "пусто"
        total = sum(self.portfolio.values())
        return f"{base} | Портфель: {portfolio_str} (всего {total:.2f})"