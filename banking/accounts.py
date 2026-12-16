from abc import ABC, abstractmethod
from decimal import Decimal
from uuid import uuid4

from .enums import AccountStatus, Currency
from .exceptions import (
    AccountFrozenError,
    AccountClosedError,
    InsufficientFundsError,
    InvalidOperationError,
    InvalidAssetTypeError,
)
from .money import to_money, money, to_decimal, ZERO_MONEY


class AbstractAccount(ABC):
    """Базовый класс для всех типов счетов."""

    def __init__(self, owner, currency=Currency.RUB, account_number=None):
        if not owner or not owner.strip():
            raise InvalidOperationError("Имя владельца не может быть пустым")
        if not isinstance(currency, Currency):
            raise InvalidOperationError("Валюта должна быть экземпляром Currency")

        # Если номер не передан — генерируем короткий UUID
        self.account_number = account_number or uuid4().hex[:8].upper()
        self.owner = owner.strip()
        self.currency = currency

        # защищённые поля: меняются только через методы
        self._balance = ZERO_MONEY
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
        return to_money(amount, "Сумма", allow_zero=False)

    def withdrawal_commission(self):
        """Дополнительная комиссия счёта за снятие (по умолчанию нет)."""
        return ZERO_MONEY

    def _restore_balance(self, balance):
        """Восстанавливает баланс при откате незавершённой операции."""
        self._balance = money(balance)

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
        amount = self._check_amount(amount)
        self._balance = money(self._balance + amount)
        return self._balance

    def withdraw(self, amount):
        self._check_status()
        amount = self._check_amount(amount)
        if amount > self._balance:
            raise InsufficientFundsError(
                f"Недостаточно средств: на счёте {self._balance} {self.currency.value}, "
                f"запрошено {amount}"
            )
        self._balance = money(self._balance - amount)
        return self._balance

    def withdraw_all(self):
        """Выводит весь остаток — используется при закрытии счёта."""
        self._check_status()
        if self._balance < ZERO_MONEY:
            raise InvalidOperationError(
                f"Нельзя закрыть счёт с отрицательным балансом: {self._balance}"
            )
        amount = self._balance
        self._balance = ZERO_MONEY
        return amount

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
        self.min_balance = to_money(min_balance, "min_balance", allow_zero=True)
        rate = to_decimal(monthly_rate, "Ставка")
        if rate < 0:
            raise InvalidOperationError("Ставка не может быть отрицательной")
        self.monthly_rate = rate

    def withdraw(self, amount):
        self._check_status()
        amount = self._check_amount(amount)
        max_withdraw = money(self._balance - self.min_balance)
        if amount > max_withdraw:
            raise InsufficientFundsError(
                f"Нельзя снять больше {max_withdraw}: на счёте {self._balance}, "
                f"минимальный остаток {self.min_balance}"
            )
        self._balance = money(self._balance - amount)
        return self._balance

    def apply_monthly_interest(self):
        """Начисляет проценты за месяц. Возвращает сумму начисления."""
        self._check_status()
        interest = money(self._balance * self.monthly_rate)
        self._balance = money(self._balance + interest)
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
            f"ставка={self.monthly_rate * Decimal('100'):.2f}%/мес"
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
        self.overdraft_limit = to_money(overdraft_limit, "Овердрафт",
                                        allow_zero=True)
        self.commission = to_money(commission, "Комиссия", allow_zero=True)
        self.withdrawal_limit = to_money(withdrawal_limit, "Лимит снятия",
                                         allow_zero=False)

    def withdrawal_commission(self):
        return self.commission

    def withdraw(self, amount):
        self._check_status()
        amount = self._check_amount(amount)

        if amount > self.withdrawal_limit:
            raise InvalidOperationError(
                f"Превышен лимит снятия за одну операцию: "
                f"{self.withdrawal_limit} {self.currency.value}"
            )

        total = money(amount + self.commission)
        available = money(self._balance + self.overdraft_limit)  # баланс может уйти в минус
        if total > available:
            raise InsufficientFundsError(
                f"Недостаточно средств с учётом овердрафта: "
                f"доступно {available}, нужно {total} "
                f"(включая комиссию {self.commission})"
            )

        self._balance = money(self._balance - total)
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
        self.portfolio = {asset: ZERO_MONEY for asset in self.ALLOWED_ASSETS}

    def invest(self, asset_type, amount):
        """Переводит сумму со свободного баланса в выбранный актив."""
        self._check_status()

        if asset_type not in self.ALLOWED_ASSETS:
            raise InvalidAssetTypeError(
                f"Недопустимый тип актива: {asset_type!r}. "
                f"Допустимые: {', '.join(self.ALLOWED_ASSETS)}"
            )

        amount = self._check_amount(amount)

        if amount > self._balance:
            raise InsufficientFundsError(
                f"Недостаточно средств для инвестиций: "
                f"на счёте {self._balance}, нужно {amount}"
            )

        self._balance = money(self._balance - amount)
        self.portfolio[asset_type] = money(self.portfolio[asset_type] + amount)
        return self.portfolio[asset_type]

    def withdraw(self, amount):
        # Снимаем только свободные деньги; портфель не трогаем.
        return super().withdraw(amount)

    def liquidate_portfolio(self):
        """Продаёт все активы и зачисляет выручку на свободный баланс."""
        self._check_status()
        total = money(sum(self.portfolio.values(), ZERO_MONEY))
        for asset_type in self.portfolio:
            self.portfolio[asset_type] = ZERO_MONEY
        self._balance = money(self._balance + total)
        return total

    def withdraw_all(self):
        """При закрытии счёта сначала продаём активы, затем выводим всё."""
        self.liquidate_portfolio()
        return super().withdraw_all()

    def project_yearly_growth(self, growth_rates):
        """Считает ожидаемый годовой прирост по ставкам {актив: доля}."""
        if not isinstance(growth_rates, dict):
            raise InvalidOperationError("growth_rates должен быть словарём")

        for asset_type, rate in growth_rates.items():
            if asset_type not in self.ALLOWED_ASSETS:
                raise InvalidAssetTypeError(
                    f"Недопустимый тип актива в growth_rates: {asset_type!r}"
                )
            rate = to_decimal(rate, f"Ставка для {asset_type}")
            if rate < 0:
                raise InvalidOperationError(
                    f"Ставка для {asset_type} должна быть неотрицательным числом"
                )

        breakdown = {}
        total_growth = ZERO_MONEY
        total_projected = ZERO_MONEY

        for asset_type, invested in self.portfolio.items():
            rate = growth_rates.get(asset_type, 0)
            rate = to_decimal(rate, f"Ставка для {asset_type}")
            growth = money(invested * rate)
            projected = money(invested + growth)
            breakdown[asset_type] = {
                "вложено": invested,
                "ставка": rate,
                "прирост": growth,
                "прогноз": projected,
            }
            total_growth = money(total_growth + growth)
            total_projected = money(total_projected + projected)

        breakdown["итого_вложено"] = money(sum(self.portfolio.values(), ZERO_MONEY))
        breakdown["итого_прирост"] = total_growth
        breakdown["итого_прогноз"] = total_projected
        return breakdown

    def get_account_info(self):
        info = super().get_account_info()
        info["портфель"] = {k: money(v) for k, v in self.portfolio.items()}
        info["всего_инвестировано"] = money(sum(self.portfolio.values(), ZERO_MONEY))
        return info

    def __str__(self):
        base = super().__str__()
        parts = [f"{k}={v:.2f}" for k, v in self.portfolio.items() if v > 0]
        portfolio_str = ", ".join(parts) if parts else "пусто"
        total = money(sum(self.portfolio.values(), ZERO_MONEY))
        return f"{base} | Портфель: {portfolio_str} (всего {total:.2f})"
