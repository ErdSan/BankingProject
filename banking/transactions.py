from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from .accounts import PremiumAccount
from .currencies import convert
from .enums import (
    AccountStatus,
    Currency,
    TransactionStatus,
    TransactionType,
)
from .exceptions import (
    AccountClosedError,
    AccountFrozenError,
    BankError,
    InsufficientFundsError,
    InvalidOperationError,
    TransactionNotFoundError,
)
from .money import to_money, money, ZERO_MONEY


def _check_amount(amount):
    """Проверяет, что сумма — положительное число."""
    return to_money(amount, "Сумма", allow_zero=False)


def _check_commission(commission):
    """Проверяет, что комиссия — неотрицательное число."""
    return to_money(commission, "Комиссия", allow_zero=True)


class Transaction:
    """Одна транзакция: перевод, пополнение или снятие."""

    def __init__(
        self,
        amount,
        currency,
        sender=None,
        recipient=None,
        transaction_type=TransactionType.TRANSFER,
        commission=0.0,
        priority=0,
        created_at=None,
        external=False,
    ):
        amount = _check_amount(amount)
        commission = _check_commission(commission)

        if not isinstance(currency, Currency):
            raise InvalidOperationError("Валюта должна быть экземпляром Currency")
        if not isinstance(transaction_type, TransactionType):
            raise InvalidOperationError("Тип должен быть экземпляром TransactionType")
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise InvalidOperationError("Приоритет должен быть целым числом")
        if created_at is not None and not isinstance(created_at, datetime):
            raise InvalidOperationError("created_at должен быть datetime")
        if not isinstance(external, bool):
            raise InvalidOperationError("Признак external должен быть True или False")
        if external and transaction_type != TransactionType.TRANSFER:
            raise InvalidOperationError(
                "Внешним может быть только перевод (TRANSFER)"
            )

        self.transaction_id = uuid4().hex[:8].upper()
        self.transaction_type = transaction_type
        self.amount = amount
        self.currency = currency
        self.commission = commission
        self.sender = sender
        self.recipient = recipient
        self.priority = priority
        self.external = external

        # статус и причина отказа
        self.status = TransactionStatus.PENDING
        self.failure_reason = None

        # время жизни транзакции (created_at можно задать для демо)
        self.created_at = created_at or datetime.now()
        self.updated_at = self.created_at
        self.executed_at = None
        self.ready_at = None  # заполняет очередь при добавлении
        self.attempts = 0

    # --- изменение состояния ---
    def mark_attempt(self):
        self.attempts += 1
        self.updated_at = datetime.now()

    def mark_completed(self):
        self.status = TransactionStatus.COMPLETED
        self.failure_reason = None
        self.executed_at = datetime.now()
        self.updated_at = self.executed_at

    def mark_failed(self, reason):
        self.status = TransactionStatus.FAILED
        self.failure_reason = reason
        self.updated_at = datetime.now()

    def cancel(self, reason="отменена пользователем"):
        if self.status != TransactionStatus.PENDING:
            raise InvalidOperationError("Отменить можно только ожидающую транзакцию")
        self.status = TransactionStatus.CANCELLED
        self.failure_reason = reason
        self.updated_at = datetime.now()

    # --- информация ---
    def get_transaction_info(self):
        return {
            "id": self.transaction_id,
            "тип": self.transaction_type.value,
            "сумма": self.amount,
            "валюта": self.currency.value,
            "комиссия": self.commission,
            "отправитель": self.sender,
            "получатель": self.recipient,
            "внешний": self.external,
            "статус": self.status.value,
            "причина_отказа": self.failure_reason,
            "создана": self.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "выполнена": (
                self.executed_at.strftime("%Y-%m-%d %H:%M:%S")
                if self.executed_at else None
            ),
            "попыток": self.attempts,
        }

    def __str__(self):
        return (
            f"[Transaction] {self.transaction_id} | "
            f"{self.transaction_type.value} | "
            f"{self.amount} {self.currency.value} | "
            f"комиссия {self.commission} | "
            f"{self.sender or '-'} -> {self.recipient or '-'} | "
            f"{self.status.value}"
            + (" | внешний" if self.external else "")
        )


class TransactionQueue:
    """Очередь транзакций: приоритеты, отложенные операции и отмена."""

    def __init__(self):
        self._items = []

    def add(self, transaction, delay_minutes=0):
        if transaction.status != TransactionStatus.PENDING:
            raise InvalidOperationError(
                "В очередь можно добавлять только ожидающие транзакции"
            )
        if self._find(transaction.transaction_id) is not None:
            raise InvalidOperationError("Транзакция уже находится в очереди")

        transaction.ready_at = datetime.now() + timedelta(minutes=delay_minutes)
        self._items.append(transaction)
        return transaction

    def cancel(self, transaction_id):
        transaction = self._find(transaction_id)
        if transaction is None:
            raise TransactionNotFoundError(
                f"Транзакция {transaction_id} не найдена в очереди"
            )
        transaction.cancel()
        self._items.remove(transaction)
        return transaction

    def get_ready(self, now=None):
        """Транзакции, которые можно выполнять: сначала с большим приоритетом."""
        if now is None:
            now = datetime.now()
        ready = [
            t for t in self._items
            if t.status == TransactionStatus.PENDING and t.ready_at <= now
        ]
        ready.sort(key=lambda t: (-t.priority, t.created_at))
        return ready

    def delayed(self, now=None):
        """Транзакции, время которых ещё не пришло."""
        if now is None:
            now = datetime.now()
        return [
            t for t in self._items
            if t.status == TransactionStatus.PENDING and t.ready_at > now
        ]

    def remove_finished(self):
        self._items = [
            t for t in self._items if t.status == TransactionStatus.PENDING
        ]

    def all(self):
        return list(self._items)

    def size(self):
        return len(self._items)

    def _find(self, transaction_id):
        for transaction in self._items:
            if transaction.transaction_id == transaction_id:
                return transaction
        return None

    def __len__(self):
        return len(self._items)

    def __str__(self):
        return f"[TransactionQueue] в очереди: {len(self._items)}"


class TransactionProcessor:
    """Выполняет транзакции из очереди: комиссии, конвертация, повторы."""

    MAX_ATTEMPTS = 3            # первая попытка + 2 повторные
    EXTERNAL_COMMISSION_RATE = Decimal("0.01")  # 1% за внешний перевод

    # учебная модель: повторяем любую ошибку банка (в реальности — только временные)

    def __init__(self, bank, now_provider=None):
        self.bank = bank
        self._now_provider = now_provider or datetime.now
        self._errors = []
        # ключ идемпотентности: какие операции уже применены по факту
        self._applied = set()

    def process(self, queue, now=None):
        """Обрабатывает все готовые транзакции очереди и возвращает их список."""
        ready = queue.get_ready(now)
        for transaction in ready:
            self._process_one(transaction)
        queue.remove_finished()
        return ready

    def _process_one(self, transaction):
        # опасные операции банк блокирует сразу, без повторных попыток
        if self.bank.check_risk(transaction):
            transaction.mark_attempt()
            transaction.mark_failed("Заблокировано банком: высокий уровень риска")
            return transaction

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            transaction.mark_attempt()
            try:
                self._execute(transaction)
                transaction.mark_completed()
                return transaction
            except BankError as error:
                self._log_error(transaction, attempt, error)
                if attempt == self.MAX_ATTEMPTS:
                    transaction.mark_failed(str(error))
        return transaction

    def _execute(self, transaction):
        key = transaction.transaction_id
        if key in self._applied:
            # операция уже применена — повторять списание нельзя
            return

        if transaction.transaction_type == TransactionType.TRANSFER:
            self._execute_transfer(transaction)
        elif transaction.transaction_type == TransactionType.DEPOSIT:
            self._execute_deposit(transaction)
        elif transaction.transaction_type == TransactionType.WITHDRAWAL:
            self._execute_withdrawal(transaction)
        else:
            raise InvalidOperationError(
                f"Неизвестный тип транзакции: {transaction.transaction_type}"
            )

        self._applied.add(key)

    def _execute_transfer(self, transaction):
        if not transaction.sender:
            raise InvalidOperationError("Не указан отправитель перевода")
        if not transaction.recipient:
            raise InvalidOperationError("Не указан получатель перевода")

        sender = self.bank.get_account(transaction.sender)
        self._ensure_active(sender)

        if transaction.external:
            recipient = None
        else:
            # внутренний перевод: счёт обязан существовать,
            # иначе опечатка в номере не должна превращаться в «внешний»
            recipient = self.bank.get_account(transaction.recipient)
            self._ensure_active(recipient)

        # запрет переводов при минусе — кроме премиум-счёта
        if sender.balance() < ZERO_MONEY and not isinstance(sender, PremiumAccount):
            raise InvalidOperationError(
                "Перевод с отрицательного баланса запрещён (кроме премиум-счёта)"
            )

        debit = self._convert(
            transaction.amount, transaction.currency, sender.currency
        )

        # комиссия за внешний перевод + возможная комиссия самого счёта
        external_commission = ZERO_MONEY
        if recipient is None:
            external_commission = money(debit * self.EXTERNAL_COMMISSION_RATE)
        account_commission = sender.withdrawal_commission()
        # фиксируем полную комиссию до списания
        transaction.commission = money(external_commission + account_commission)

        total = money(debit + external_commission)

        # у обычного счёта денег должно хватать; премиум может уйти в овердрафт
        if not isinstance(sender, PremiumAccount) and total > sender.balance():
            raise InsufficientFundsError(
                f"Недостаточно средств: нужно {total} {sender.currency.value}, "
                f"доступно {sender.balance()}"
            )

        if recipient is None:
            self.bank.withdraw(transaction.sender, total)
        else:
            credit = self._convert(
                transaction.amount, transaction.currency, recipient.currency
            )
            # атомарный перевод: либо списание и зачисление вместе, либо откат
            self.bank.transfer_between_accounts(
                transaction.sender, transaction.recipient, debit, credit
            )

    def _execute_deposit(self, transaction):
        if not transaction.recipient:
            raise InvalidOperationError("Не указан получатель пополнения")

        recipient = self.bank.get_account(transaction.recipient)
        self._ensure_active(recipient)
        transaction.commission = ZERO_MONEY

        credit = self._convert(
            transaction.amount, transaction.currency, recipient.currency
        )
        self.bank.deposit(transaction.recipient, credit)

    def _execute_withdrawal(self, transaction):
        if not transaction.sender:
            raise InvalidOperationError("Не указан отправитель снятия")

        sender = self.bank.get_account(transaction.sender)
        self._ensure_active(sender)
        # фиксируем полную комиссию, которую удержит счёт
        transaction.commission = sender.withdrawal_commission()

        debit = self._convert(
            transaction.amount, transaction.currency, sender.currency
        )
        if not isinstance(sender, PremiumAccount) and debit > sender.balance():
            raise InsufficientFundsError(
                f"Недостаточно средств: нужно {debit} {sender.currency.value}, "
                f"доступно {sender.balance()}"
            )

        self.bank.withdraw(transaction.sender, debit)

    # --- вспомогательные методы ---
    def _ensure_active(self, account):
        if account.status() == AccountStatus.FROZEN:
            raise AccountFrozenError(f"Счёт {account.account_number} заморожен")
        if account.status() == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {account.account_number} закрыт")

    def _convert(self, amount, source, target):
        return convert(amount, source, target)

    def _log_error(self, transaction, attempt, error):
        moment = self._now_provider().strftime("%Y-%m-%d %H:%M:%S")
        self._errors.append({
            "время": moment,
            "транзакция": transaction.transaction_id,
            "попытка": attempt,
            "ошибка": str(error),
        })
        self.bank.audit_log.error(
            "Ошибка обработки транзакции",
            {
                "транзакция": transaction.transaction_id,
                "попытка": attempt,
                "ошибка": str(error),
            },
        )

    def get_errors(self):
        return list(self._errors)

    def get_error_statistics(self):
        """Сколько раз встречалась каждая ошибка."""
        stats = {}
        for error in self._errors:
            text = error["ошибка"]
            stats[text] = stats.get(text, 0) + 1
        return stats

    def clear_errors(self):
        self._errors = []
