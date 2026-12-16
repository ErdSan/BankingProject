from datetime import datetime

from .accounts import (
    BankAccount,
    SavingsAccount,
    PremiumAccount,
    InvestmentAccount,
)
from .clients import Client
from .audit import AuditLog
from .currencies import to_rub
from .enums import Currency, RiskLevel
from .exceptions import (
    AccountNotFoundError,
    AuthenticationError,
    ClientBlockedError,
    ClientNotFoundError,
    InvalidOperationError,
    NightOperationError,
)
from .money import money, ZERO_MONEY


class Bank:
    """Управляющий класс: клиенты, счета и правила безопасности."""

    NIGHT_START = 0
    NIGHT_END = 5

    def __init__(self, name="Банк", now_provider=None):
        self.name = name
        # now_provider позволяет в демо сымитировать нужное время суток
        self._now_provider = now_provider or datetime.now

        # хранилища данных (учебная модель — всё в памяти)
        self._clients = {}        # client_id -> Client
        self._accounts = {}       # account_number -> счёт
        self._account_owners = {}  # account_number -> client_id

        # анализатор риска подключается при желании (см. День 5)
        self.risk_analyzer = None

        # журнал аудита ведёт сам банк
        self.audit_log = AuditLog(now_provider=self._now_provider)

    # --- поиск клиента и счёта ---
    def get_client(self, client_id):
        client = self._clients.get(client_id)
        if client is None:
            raise ClientNotFoundError(f"Клиент с ID {client_id} не найден")
        return client

    def get_account(self, account_number):
        account = self._accounts.get(account_number)
        if account is None:
            raise AccountNotFoundError(f"Счёт {account_number} не найден")
        return account

    def get_client_by_account(self, account_number):
        client_id = self._account_owners.get(account_number)
        if client_id is None:
            raise AccountNotFoundError(
                f"Счёт {account_number} не привязан к клиенту"
            )
        return self.get_client(client_id)

    def get_all_accounts(self):
        return list(self._accounts.values())

    # --- клиенты ---
    def add_client(self, client):
        if not isinstance(client, Client):
            raise InvalidOperationError("В банк можно добавить только объект Client")
        if client.client_id in self._clients:
            raise InvalidOperationError(
                f"Клиент с ID {client.client_id} уже существует"
            )
        self._clients[client.client_id] = client
        self.audit_log.info(
            "Добавлен клиент",
            {"id": client.client_id, "фио": client.full_name},
        )
        return client

    # --- счета ---
    def open_account(self, client_id, account_type="bank", **options):
        client = self.get_client(client_id)
        if client.is_blocked():
            client.mark_suspicious("попытка открыть счёт заблокированным клиентом")
            raise ClientBlockedError(f"Клиент {client_id} заблокирован")

        account = self._create_account(client.full_name, account_type, options)
        self._accounts[account.account_number] = account
        self._account_owners[account.account_number] = client.client_id
        client.add_account(account.account_number)
        self.audit_log.info(
            "Открыт счёт",
            {
                "счёт": account.account_number,
                "тип": type(account).__name__,
                "клиент": client.full_name,
            },
        )
        return account

    def _create_account(self, owner, account_type, options):
        currency = options.get("currency", Currency.RUB)

        if account_type == "bank":
            return BankAccount(owner, currency)

        if account_type == "savings":
            return SavingsAccount(
                owner, currency,
                min_balance=options.get("min_balance", 0.0),
                monthly_rate=options.get("monthly_rate", 0.01),
            )

        if account_type == "premium":
            return PremiumAccount(
                owner, currency,
                overdraft_limit=options.get("overdraft_limit", 5000.0),
                commission=options.get("commission", 50.0),
                withdrawal_limit=options.get("withdrawal_limit", 100_000.0),
            )

        if account_type == "investment":
            return InvestmentAccount(owner, currency)

        raise InvalidOperationError(f"Неизвестный тип счёта: {account_type!r}")

    def close_account(self, account_number, withdraw_all=False):
        account = self.get_account(account_number)

        if withdraw_all:
            # отдельный сценарий закрытия: выводим все деньги и активы
            portfolio = {}
            if isinstance(account, InvestmentAccount):
                portfolio = {
                    asset: money(value)
                    for asset, value in account.portfolio.items()
                    if value > ZERO_MONEY
                }

            withdrawn = account.withdraw_all()
            details = {
                "счёт": account_number,
                "выведено": withdrawn,
                "валюта": account.currency.value,
            }
            if portfolio:
                details["проданные_активы"] = portfolio
            self.audit_log.info("Средства выведены при закрытии", details)
        else:
            # обычное закрытие: счёт должен быть пустым
            if account.balance() != ZERO_MONEY:
                raise InvalidOperationError(
                    f"Нельзя закрыть счёт с остатком "
                    f"{account.balance()} {account.currency.value}. "
                    f"Используйте close_account(..., withdraw_all=True)"
                )
            if (isinstance(account, InvestmentAccount)
                    and sum(account.portfolio.values(), ZERO_MONEY) != ZERO_MONEY):
                raise InvalidOperationError(
                    "Нельзя закрыть инвестиционный счёт с активами. "
                    "Используйте close_account(..., withdraw_all=True)"
                )

        account.close()

        client_id = self._account_owners.get(account_number)
        client = self._clients.get(client_id)
        if client is not None:
            client.remove_account(account_number)

        # закрытый счёт убираем из банка
        del self._accounts[account_number]
        self._account_owners.pop(account_number, None)
        self.audit_log.info("Закрыт счёт", {"счёт": account_number})
        return account

    def freeze_account(self, account_number):
        account = self.get_account(account_number)
        account.freeze()
        self.audit_log.warning("Счёт заморожен", {"счёт": account_number})
        return account

    def unfreeze_account(self, account_number):
        account = self.get_account(account_number)
        account.unfreeze()
        self.audit_log.info("Счёт разморожен", {"счёт": account_number})
        return account

    # --- безопасность ---
    def authenticate_client(self, client_id, password):
        client = self.get_client(client_id)

        if client.is_blocked():
            client.mark_suspicious("вход в заблокированный аккаунт")
            self.audit_log.critical(
                "Попытка входа в заблокированный аккаунт",
                {"id": client_id},
            )
            raise ClientBlockedError(f"Клиент {client_id} заблокирован")

        if client.is_password_correct(password):
            client.reset_failed_attempts()
            self.audit_log.info("Успешный вход клиента", {"id": client_id})
            return True

        attempts = client.register_failed_attempt()
        client.mark_suspicious(f"неудачная попытка входа (попытка {attempts})")
        self.audit_log.warning(
            "Неудачная попытка входа",
            {"id": client_id, "попытка": attempts},
        )

        if attempts >= Client.MAX_FAILED_ATTEMPTS:
            client.block()
            self.audit_log.critical(
                "Клиент заблокирован после неудачных попыток входа",
                {"id": client_id, "попыток": attempts},
            )
            raise ClientBlockedError(
                f"Клиент {client_id} заблокирован после "
                f"{attempts} неудачных попыток входа"
            )

        left = Client.MAX_FAILED_ATTEMPTS - attempts
        raise AuthenticationError(f"Неверный пароль. Осталось попыток: {left}")

    def _current_hour(self):
        return self._now_provider().hour

    def _check_operation_time(self):
        hour = self._current_hour()
        if self.NIGHT_START <= hour < self.NIGHT_END:
            raise NightOperationError(
                "Операции запрещены с 00:00 до 05:00. Попробуйте позже"
            )

    # --- денежные операции (через банк действует ночной запрет) ---
    def deposit(self, account_number, amount):
        account = self.get_account(account_number)
        try:
            self._check_operation_time()
        except NightOperationError:
            self._mark_owner_suspicious(account_number, "попытка операции ночью")
            self.audit_log.warning(
                "Пополнение ночью отклонено",
                {"счёт": account_number, "сумма": amount},
            )
            raise
        result = account.deposit(amount)
        self.audit_log.info(
            "Пополнение счёта",
            {
                "счёт": account_number,
                "сумма": amount,
                "валюта": account.currency.value,
            },
        )
        return result

    def withdraw(self, account_number, amount):
        account = self.get_account(account_number)
        try:
            self._check_operation_time()
        except NightOperationError:
            self._mark_owner_suspicious(account_number, "попытка операции ночью")
            self.audit_log.warning(
                "Снятие ночью отклонено",
                {"счёт": account_number, "сумма": amount},
            )
            raise
        result = account.withdraw(amount)
        self.audit_log.info(
            "Снятие со счёта",
            {
                "счёт": account_number,
                "сумма": amount,
                "валюта": account.currency.value,
            },
        )
        return result

    def transfer_between_accounts(self, sender_number, recipient_number,
                                  debit, credit):
        """Атомарный внутренний перевод: либо обе операции, либо откат.

        Сначала запоминаем балансы, затем списываем и зачисляем.
        Если зачисление не удалось, возвращаем счета в исходное состояние.
        """
        sender = self.get_account(sender_number)
        recipient = self.get_account(recipient_number)

        # ночной запрет проверяем один раз до любых изменений
        try:
            self._check_operation_time()
        except NightOperationError:
            self._mark_owner_suspicious(sender_number, "попытка операции ночью")
            self.audit_log.warning(
                "Перевод ночью отклонён",
                {"отправитель": sender_number, "получатель": recipient_number},
            )
            raise

        sender_before = sender.balance()
        recipient_before = recipient.balance()

        try:
            # меняем балансы на уровне счетов (без повторной ночной проверки)
            sender.withdraw(debit)
            recipient.deposit(credit)
        except Exception:
            # откат: ни одна часть перевода не должна остаться применённой
            sender._restore_balance(sender_before)
            recipient._restore_balance(recipient_before)
            self.audit_log.warning(
                "Перевод отменён, балансы восстановлены",
                {"отправитель": sender_number, "получатель": recipient_number},
            )
            raise

        self.audit_log.info(
            "Перевод между счетами",
            {
                "отправитель": sender_number,
                "получатель": recipient_number,
                "списано": debit,
                "зачислено": credit,
                "валюта_списания": sender.currency.value,
                "валюта_зачисления": recipient.currency.value,
            },
        )
        return debit

    def _mark_owner_suspicious(self, account_number, reason):
        client_id = self._account_owners.get(account_number)
        client = self._clients.get(client_id)
        if client is not None:
            client.mark_suspicious(reason)

    def _mark_high_risk_suspicious(self, transaction):
        """Отмечает клиента, чью операцию заблокировал риск-контроль."""
        for account_number in (transaction.sender, transaction.recipient):
            if not account_number:
                continue
            try:
                client = self.get_client_by_account(account_number)
            except (AccountNotFoundError, ClientNotFoundError):
                continue
            client.mark_suspicious(
                f"операция с высоким риском: {transaction.transaction_id}"
            )
            return

    # --- риск-контроль ---
    def check_risk(self, transaction):
        """Возвращает True, если операцию нужно заблокировать."""
        if self.risk_analyzer is None:
            return False

        level = self.risk_analyzer.analyze(transaction)
        if level != RiskLevel.LOW:
            analysis = self.risk_analyzer.get_analysis(transaction.transaction_id)
            details = {
                "транзакция": transaction.transaction_id,
                "сумма": f"{transaction.amount} {transaction.currency.value}",
                "уровень": level.value,
                "признаки": analysis["признаки"] if analysis else [],
            }
            if level == RiskLevel.HIGH:
                self._mark_high_risk_suspicious(transaction)
                self.audit_log.critical(
                    "Опасная операция заблокирована", details
                )
            else:
                self.audit_log.warning(
                    "Операция с повышенным риском", details
                )
        return level == RiskLevel.HIGH

    # --- поиск и аналитика ---
    def search_accounts(self, query):
        if not query or not str(query).strip():
            raise InvalidOperationError("Поисковый запрос не может быть пустым")

        query = str(query).strip().lower()
        result = []
        for account in self._accounts.values():
            if query in account.owner.lower() or query in account.account_number.lower():
                result.append(account)
        return result

    def _account_total(self, account):
        """Свободные деньги на счёте + инвестиционный портфель (если есть)."""
        total = money(account.balance())
        if isinstance(account, InvestmentAccount):
            total = money(total + sum(account.portfolio.values(), ZERO_MONEY))
        return total

    def get_total_balance(self):
        """Суммарный баланс всех счетов, переведённый в рубли."""
        total = ZERO_MONEY
        for account in self._accounts.values():
            total = money(total + to_rub(self._account_total(account), account.currency))
        return total

    def get_clients_ranking(self):
        """Рейтинг клиентов по сумме средств в рублях (по убыванию)."""
        ranking = []
        for client in self._clients.values():
            total = ZERO_MONEY
            for number in client.account_numbers():
                account = self._accounts.get(number)
                if account is not None:
                    total = money(total + to_rub(
                        self._account_total(account), account.currency
                    ))
            ranking.append({
                "клиент": client.full_name,
                "id": client.client_id,
                "баланс": total,
            })
        return sorted(ranking, key=lambda row: row["баланс"], reverse=True)
