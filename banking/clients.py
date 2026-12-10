from datetime import datetime

from .enums import ClientStatus
from .exceptions import AgeRestrictionError, InvalidOperationError


class Client:
    """Клиент банка: личные данные, статус и список счетов."""

    # после 3 неудачных попыток клиент блокируется
    MAX_FAILED_ATTEMPTS = 3

    def __init__(self, client_id, full_name, age, password, contacts=None):
        if not client_id:
            raise InvalidOperationError("ID клиента не может быть пустым")
        if not full_name or not full_name.strip():
            raise InvalidOperationError("ФИО не может быть пустым")
        if isinstance(age, bool) or not isinstance(age, int):
            raise InvalidOperationError(
                f"Возраст должен быть целым числом, а не {type(age).__name__}"
            )
        if age < 18:
            raise AgeRestrictionError(
                f"Клиент должен быть не младше 18 лет, получено: {age}"
            )
        if not password:
            raise InvalidOperationError("Пароль не может быть пустым")

        self.client_id = client_id
        self.full_name = full_name.strip()
        self.age = age
        self.contacts = contacts or {}

        # защищённые поля: меняются только через методы
        # (учебная модель — пароль хранится как есть)
        self._password = password
        self._status = ClientStatus.ACTIVE
        self._account_numbers = []
        self._failed_attempts = 0
        self._suspicious_actions = []

    # --- свойства только для чтения ---
    def status(self):
        return self._status

    def account_numbers(self):
        return list(self._account_numbers)

    def failed_attempts(self):
        return self._failed_attempts

    def suspicious_actions(self):
        return list(self._suspicious_actions)

    # --- счета клиента ---
    def add_account(self, account_number):
        if account_number not in self._account_numbers:
            self._account_numbers.append(account_number)

    def remove_account(self, account_number):
        if account_number in self._account_numbers:
            self._account_numbers.remove(account_number)

    # --- статус и безопасность ---
    def is_blocked(self):
        return self._status == ClientStatus.BLOCKED

    def block(self):
        self._status = ClientStatus.BLOCKED

    def unblock(self):
        self._status = ClientStatus.ACTIVE
        self._failed_attempts = 0

    def is_password_correct(self, password):
        return password == self._password

    def register_failed_attempt(self):
        """Увеличивает счётчик неудачных попыток и возвращает новое значение."""
        self._failed_attempts += 1
        return self._failed_attempts

    def reset_failed_attempts(self):
        self._failed_attempts = 0

    def mark_suspicious(self, reason):
        """Записывает подозрительное действие с отметкой времени."""
        moment = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._suspicious_actions.append(f"{moment} — {reason}")

    # --- информация ---
    def get_client_info(self):
        return {
            "id": self.client_id,
            "фио": self.full_name,
            "возраст": self.age,
            "статус": self._status.value,
            "счета": self.account_numbers(),
            "контакты": self.contacts,
        }

    def __str__(self):
        return (
            f"[Client] {self.full_name} | ID: {self.client_id} | "
            f"возраст: {self.age} | {self._status.value} | "
            f"счетов: {len(self._account_numbers)}"
        )
