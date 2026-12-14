from datetime import datetime, timedelta

from .enums import LogLevel, RiskLevel, TransactionType
from .exceptions import BankError, InvalidOperationError


class AuditLog:
    """Журнал аудита: события банка в памяти и (по желанию) в файле."""

    def __init__(self, file_path=None, now_provider=None):
        self._records = []
        self.file_path = file_path
        # now_provider позволяет в демо зафиксировать время записей
        self._now_provider = now_provider or datetime.now

    # --- запись событий ---
    def log(self, level, message, details=None):
        """Добавляет запись аудита и возвращает её."""
        if not isinstance(level, LogLevel):
            raise InvalidOperationError("Уровень должен быть экземпляром LogLevel")
        if not message or not str(message).strip():
            raise InvalidOperationError("Сообщение аудита не может быть пустым")

        record = {
            "время": self._now_provider().strftime("%Y-%m-%d %H:%M:%S"),
            "уровень": level.value,
            "сообщение": str(message),
            "детали": details or {},
        }
        self._records.append(record)

        # если файл указан сразу, пишем запись туда по мере появления
        if self.file_path:
            self._append_to_file(record)
        return record

    def info(self, message, details=None):
        return self.log(LogLevel.INFO, message, details)

    def warning(self, message, details=None):
        return self.log(LogLevel.WARNING, message, details)

    def error(self, message, details=None):
        return self.log(LogLevel.ERROR, message, details)

    def critical(self, message, details=None):
        return self.log(LogLevel.CRITICAL, message, details)

    # --- фильтрация ---
    def get_records(self, level=None, keyword=None):
        """Возвращает записи с фильтром по уровню и/или ключевому слову."""
        if level is not None and not isinstance(level, LogLevel):
            raise InvalidOperationError("Уровень фильтра должен быть LogLevel")

        result = []
        for record in self._records:
            if level is not None and record["уровень"] != level.value:
                continue
            if keyword:
                text = record["сообщение"] + " " + str(record["детали"])
                if str(keyword).lower() not in text.lower():
                    continue
            result.append(record)
        return result

    def by_level(self, level):
        """Все записи указанного уровня важности."""
        return self.get_records(level=level)

    def search(self, keyword):
        """Все записи, где встречается ключевое слово."""
        return self.get_records(keyword=keyword)

    def statistics(self):
        """Сколько записей каждого уровня накопилось в журнале."""
        stats = {level.value: 0 for level in LogLevel}
        for record in self._records:
            stats[record["уровень"]] += 1
        return stats

    def all(self):
        return list(self._records)

    def size(self):
        return len(self._records)

    def clear(self):
        self._records = []

    # --- сохранение в файл ---
    def save_to_file(self, path=None):
        """Сохраняет весь журнал в файл (перезаписывает его)."""
        target = path or self.file_path
        if not target:
            raise InvalidOperationError("Не указан путь к файлу аудита")

        with open(target, "w", encoding="utf-8") as file:
            for record in self._records:
                file.write(self._format_record(record))
        self.file_path = target
        return target

    def _append_to_file(self, record):
        with open(self.file_path, "a", encoding="utf-8") as file:
            file.write(self._format_record(record))

    def _format_record(self, record):
        lines = [
            f"{record['время']} | {record['уровень'].upper()} | "
            f"{record['сообщение']}"
        ]
        for key, value in record["детали"].items():
            lines.append(f"    {key}: {value}")
        return "\n".join(lines) + "\n"

    def __str__(self):
        return f"[AuditLog] записей: {len(self._records)}"


class RiskAnalyzer:
    """Оценивает риск операций по нескольким простым признакам."""

    # порог крупной суммы (в рублях)
    LARGE_AMOUNT_RUB = 100_000.0

    # частые операции: сколько предыдущих операций за окно считаем нормой
    FREQUENT_LIMIT = 3
    FREQUENT_WINDOW_MINUTES = 10

    # ночные операции
    NIGHT_START = 0
    NIGHT_END = 5

    # учебные курсы валют (те же, что в TransactionProcessor)
    RATES_TO_RUB = {
        "RUB": 1.0,
        "USD": 90.0,
        "EUR": 100.0,
        "KZT": 0.20,
        "CNY": 12.0,
    }

    def __init__(self, bank):
        self.bank = bank
        self._history = []  # все проверенные операции
        # отправитель -> уже встречавшиеся внешние получатели
        self._known_external = {}

    # --- основная проверка ---
    def analyze(self, transaction):
        """Возвращает RiskLevel и запоминает результат проверки."""
        flags = []

        amount_rub = self._to_rub(transaction.amount, transaction.currency)
        if amount_rub >= self.LARGE_AMOUNT_RUB:
            flags.append(f"крупная сумма: {amount_rub:.2f} RUB")

        client = self._find_client(transaction)
        client_id = client.client_id if client is not None else None

        if client_id is not None:
            previous = self._count_recent(transaction, client_id)
            if previous >= self.FREQUENT_LIMIT:
                flags.append(
                    f"частые операции: {previous + 1} за "
                    f"{self.FREQUENT_WINDOW_MINUTES} мин"
                )

        if (
            transaction.transaction_type == TransactionType.TRANSFER
            and transaction.sender
            and transaction.recipient
        ):
            # счета внутри банка уже известны, проверяем внешних получателей
            if not self._account_exists(transaction.recipient):
                known = self._known_external.setdefault(transaction.sender, set())
                if transaction.recipient not in known:
                    flags.append("перевод на новый внешний счёт")
                known.add(transaction.recipient)

        if self.NIGHT_START <= transaction.created_at.hour < self.NIGHT_END:
            flags.append("ночная операция")

        # ночь или два признака сразу — высокий риск
        if "ночная операция" in flags or len(flags) >= 2:
            level = RiskLevel.HIGH
        elif flags:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        self._history.append({
            "время": transaction.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "created_at": transaction.created_at,
            "transaction_id": transaction.transaction_id,
            "клиент_id": client_id,
            "клиент": client.full_name if client is not None else "внешний",
            "тип": transaction.transaction_type.value,
            "сумма": transaction.amount,
            "валюта": transaction.currency.value,
            "уровень": level.value,
            "признаки": flags,
        })
        return level

    # --- отчёты ---
    def get_suspicious_operations(self):
        """Операции со средним и высоким риском."""
        return [
            row for row in self._history
            if row["уровень"] != RiskLevel.LOW.value
        ]

    def get_client_risk_profile(self, client_id):
        """Сводка по операциям одного клиента."""
        client = self.bank.get_client(client_id)
        rows = [row for row in self._history if row["клиент_id"] == client_id]

        low = sum(1 for row in rows if row["уровень"] == RiskLevel.LOW.value)
        medium = sum(1 for row in rows if row["уровень"] == RiskLevel.MEDIUM.value)
        high = sum(1 for row in rows if row["уровень"] == RiskLevel.HIGH.value)

        if high > 0:
            overall = RiskLevel.HIGH
        elif medium > 0:
            overall = RiskLevel.MEDIUM
        else:
            overall = RiskLevel.LOW

        return {
            "клиент": client.full_name,
            "id": client.client_id,
            "всего_операций": len(rows),
            "низкий": low,
            "средний": medium,
            "высокий": high,
            "подозрительных": medium + high,
            "итоговый_уровень": overall.value,
            "последние_признаки": rows[-1]["признаки"] if rows else [],
        }

    def get_analysis(self, transaction_id):
        """Результат проверки конкретной транзакции (или None)."""
        for row in reversed(self._history):
            if row["transaction_id"] == transaction_id:
                return dict(row)
        return None

    def all_analyses(self):
        return list(self._history)

    # --- вспомогательные методы ---
    def _to_rub(self, amount, currency):
        rate = self.RATES_TO_RUB.get(currency.value, 1.0)
        return round(amount * rate, 2)

    def _find_client(self, transaction):
        """Ищет клиента по счёту отправителя или получателя."""
        for account_number in (transaction.sender, transaction.recipient):
            if not account_number:
                continue
            try:
                return self.bank.get_client_by_account(account_number)
            except BankError:
                continue
        return None

    def _count_recent(self, transaction, client_id):
        """Сколько операций клиента было за окно до текущей."""
        start = transaction.created_at - timedelta(
            minutes=self.FREQUENT_WINDOW_MINUTES
        )
        count = 0
        for row in self._history:
            if row["клиент_id"] != client_id:
                continue
            moment = row["created_at"]
            if start <= moment <= transaction.created_at:
                count += 1
        return count

    def _account_exists(self, account_number):
        try:
            self.bank.get_account(account_number)
            return True
        except BankError:
            return False

    def __str__(self):
        return f"[RiskAnalyzer] проверено операций: {len(self._history)}"
