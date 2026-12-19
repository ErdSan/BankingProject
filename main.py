from datetime import datetime, timedelta
from pathlib import Path

from banking import (
    BankAccount,
    SavingsAccount,
    PremiumAccount,
    InvestmentAccount,
    Currency,
    Bank,
    Client,
    Transaction,
    TransactionQueue,
    TransactionProcessor,
    TransactionType,
    TransactionStatus,
    LogLevel,
    RiskAnalyzer,
    ReportBuilder,
    AccountFrozenError,
    AccountClosedError,
    AccountNotFoundError,
    InvalidOperationError,
    InsufficientFundsError,
    InvalidAssetTypeError,
    AuthenticationError,
    ClientBlockedError,
    AgeRestrictionError,
    NightOperationError,
)


def demo_day1():
    print("ДЕНЬ 1: Базовая модель банковских счетов")
    print("\n=== 1. Создание счетов ===")
    acc1 = BankAccount("Иван Иванов", Currency.RUB)
    acc2 = BankAccount("Мария Петрова", Currency.USD)
    acc2.freeze()
    print(acc1)
    print(acc2)

    print("\n=== 2. Операции над замороженным счётом ===")
    try:
        acc2.deposit(100)
    except AccountFrozenError as error:
        print("Ошибка:", error)

    try:
        acc2.withdraw(50)
    except AccountFrozenError as error:
        print("Ошибка:", error)

    print("\n=== 3. Валидное пополнение и снятие ===")
    acc1.deposit(1000)
    print("После пополнения:", acc1)
    acc1.withdraw(250.50)
    print("После снятия:    ", acc1)

    print("\n=== 4. Ошибки валидации ===")
    try:
        acc1.deposit(-100)
    except InvalidOperationError as error:
        print("Ошибка:", error)

    try:
        acc1.deposit("сто рублей")
    except InvalidOperationError as error:
        print("Ошибка:", error)

    try:
        acc1.withdraw(999999)
    except InsufficientFundsError as error:
        print("Ошибка:", error)

    print("\n=== 5. Разморозка и закрытие ===")
    acc2.unfreeze()
    acc2.deposit(500)
    print("Разморожен и пополнен:", acc2)

    acc2.close()
    try:
        acc2.unfreeze()
    except AccountClosedError as error:
        print("Ошибка:", error)

    print("\n=== 6. get_account_info() ===")
    print(acc1.get_account_info())
    print(acc2.get_account_info())


def demo_day2():
    print("\nДЕНЬ 2: Продвинутые типы банковских счетов\n")
    print("\n--- SavingsAccount ---")
    savings = SavingsAccount(
        "Анна Сберегательная", Currency.RUB,
        min_balance=1000.0, monthly_rate=0.02,
    )
    savings.deposit(5000)
    print("После пополнения:", savings)

    interest = savings.apply_monthly_interest()
    print(f"Начислены проценты: {interest:.2f}")
    print("После начисления:  ", savings)

    try:
        savings.withdraw(4500)  # max = 5100 - 1000 = 4100 → ошибка
    except InsufficientFundsError as error:
        print("Ошибка:", error)

    savings.withdraw(4000)
    print("После снятия 4000: ", savings)

    # ---------- PremiumAccount ----------
    print("\n--- PremiumAccount ---")
    premium = PremiumAccount(
        "Борис Премиальный", Currency.RUB,
        overdraft_limit=5000.0, commission=50.0, withdrawal_limit=10_000.0,
    )
    premium.deposit(1000)
    print("Начальный:", premium)

    premium.withdraw(3000)  # 1000 - 3000 - 50 = -2050
    print("После снятия 3000 (ушли в овердрафт):", premium)

    try:
        premium.withdraw(5000)  # лимит ок, но с овердрафтом не хватает
    except InsufficientFundsError as error:
        print("Ошибка:", error)

    try:
        premium.withdraw(20_000)  # выше лимита за одну операцию
    except InvalidOperationError as error:
        print("Ошибка:", error)

    premium.deposit(10_000)
    print("После возврата средств:", premium)

    # ---------- InvestmentAccount ----------
    print("\n--- InvestmentAccount ---")
    invest = InvestmentAccount("Виктор Инвестиционный", Currency.USD)
    invest.deposit(10_000)

    invest.invest("stocks", 5000)
    invest.invest("bonds", 3000)
    invest.invest("etf", 1500)
    print(invest)

    try:
        invest.invest("gold", 100)  # недопустимый актив
    except InvalidAssetTypeError as error:
        print("Ошибка:", error)

    try:
        invest.invest("stocks", 10_000)  # на балансе осталось только 500
    except InsufficientFundsError as error:
        print("Ошибка:", error)

    growth_rates = {"stocks": 0.10, "bonds": 0.04, "etf": 0.07}
    projection = invest.project_yearly_growth(growth_rates)
    print("Прогноз годового прироста:")
    for asset in InvestmentAccount.ALLOWED_ASSETS:
        p = projection[asset]
        print(
            f"  {asset:7s}: вложено {p['вложено']:.2f}, "
            f"ставка {p['ставка'] * 100:.0f}%, "
            f"прирост {p['прирост']:.2f}, "
            f"прогноз {p['прогноз']:.2f}"
        )
    print(f"  Итого прирост: {projection['итого_прирост']:.2f}, "
          f"прогноз: {projection['итого_прогноз']:.2f}")

    # ---------- Полиморфизм ----------
    print("\n--- Полиморфизм: общий список счетов ---")
    accounts = [savings, premium, invest]
    for account in accounts:
        print(account)
        info = account.get_account_info()
        print("  поля:", ", ".join(info.keys()))


def demo_day3():
    print("\nДЕНЬ 3: Система Bank\n")

    # фиксируем дневное время, чтобы демо не зависело от реальных часов
    bank = Bank("Учебный банк", now_provider=lambda: datetime(2026, 1, 1, 12, 0))

    print("=== 1. Создание клиентов ===")
    anna = Client("C001", "Анна Иванова", 28, "anna123",
                  {"телефон": "+7 900 111-22-33"})
    boris = Client("C002", "Борис Петров", 35, "boris456",
                   {"телефон": "+7 900 444-55-66"})
    gleb = Client("C003", "Глеб Смирнов", 22, "gleb789")

    for client in (anna, boris, gleb):
        bank.add_client(client)
        print(client)

    try:
        bank.add_client(anna)
    except InvalidOperationError as error:
        print("Ошибка:", error)

    try:
        Client("C004", "Юный Клиент", 17, "young123")
    except AgeRestrictionError as error:
        print("Ошибка:", error)

    print("\n=== 2. Открытие счетов ===")
    anna_savings = bank.open_account(
        "C001", "savings", currency=Currency.RUB,
        min_balance=1000.0, monthly_rate=0.02,
    )
    boris_premium = bank.open_account(
        "C002", "premium", currency=Currency.RUB,
        overdraft_limit=3000.0, commission=50.0, withdrawal_limit=20_000.0,
    )
    boris_invest = bank.open_account(
        "C002", "investment", currency=Currency.RUB,
    )
    print(anna_savings)
    print(boris_premium)
    print(boris_invest)

    print("\n=== 3. Пополнение и снятие через банк ===")
    bank.deposit(anna_savings.account_number, 5000)
    bank.withdraw(anna_savings.account_number, 1000)
    print("Анна после операций:", anna_savings)

    bank.deposit(boris_premium.account_number, 2000)
    bank.withdraw(boris_premium.account_number, 500)
    print("Борис (премиум):   ", boris_premium)

    bank.deposit(boris_invest.account_number, 3000)
    boris_invest.invest("stocks", 1000)
    boris_invest.invest("bonds", 500)
    print("Борис (инвестиции):", boris_invest)

    print("\n=== 4. Вход в систему ===")
    print("Верный пароль:", bank.authenticate_client("C001", "anna123"))
    try:
        bank.authenticate_client("C001", "неверный")
    except AuthenticationError as error:
        print("Ошибка:", error)

    print("\n=== 5. Три неверные попытки = блокировка ===")
    for attempt in range(1, 4):
        try:
            bank.authenticate_client("C003", "неверный")
        except AuthenticationError as error:
            print(f"  Попытка {attempt}: {error}")
        except ClientBlockedError as error:
            print(f"  Попытка {attempt}: {error}")

    print("Статус Глеба:", gleb.status().value)

    print("\n=== 6. Заморозка и разморозка счёта ===")
    bank.freeze_account(boris_premium.account_number)
    print("После заморозки:", boris_premium)
    try:
        bank.deposit(boris_premium.account_number, 100)
    except AccountFrozenError as error:
        print("Ошибка:", error)

    bank.unfreeze_account(boris_premium.account_number)
    bank.deposit(boris_premium.account_number, 100)
    print("После разморозки:", boris_premium)

    print("\n=== 7. Ночной запрет операций ===")
    # отдельный банк, у которого «всегда» 02:30
    night_bank = Bank("Ночной банк", now_provider=lambda: datetime(2026, 1, 1, 2, 30))
    night_client = Client("C900", "Ночной Клиент", 30, "night123")
    night_bank.add_client(night_client)
    night_account = night_bank.open_account("C900", "bank")
    try:
        night_bank.deposit(night_account.account_number, 1000)
    except NightOperationError as error:
        print("Ошибка:", error)

    print("\n=== 8. Поиск счетов ===")
    for account in bank.search_accounts("Борис"):
        print("Найден:", account)
    for account in bank.search_accounts(anna_savings.account_number):
        print("Найден по номеру:", account)

    print("\n=== 9. Общий баланс и рейтинг клиентов ===")
    print(f"Общий баланс банка: {bank.get_total_balance():.2f} {Currency.RUB.value}")
    for place, row in enumerate(bank.get_clients_ranking(), start=1):
        print(f"  {place}. {row['клиент']} ({row['id']}): {row['баланс']:.2f}")

    print("\n=== 10. Закрытие счёта ===")
    temp_account = bank.open_account("C001", "bank")
    bank.deposit(temp_account.account_number, 100)
    try:
        bank.close_account(temp_account.account_number)
    except InvalidOperationError as error:
        print("Ошибка:", error)

    bank.withdraw(temp_account.account_number, 100)
    bank.close_account(temp_account.account_number)
    print("Счёт закрыт:", temp_account)
    try:
        bank.get_account(temp_account.account_number)
    except AccountNotFoundError as error:
        print("Ошибка:", error)

    print("\n=== 11. Подозрительные действия ===")
    for action in gleb.suspicious_actions():
        print("  Глеб:", action)
    for action in night_client.suspicious_actions():
        print("  Ночной клиент:", action)


def demo_day4():
    print("\nДЕНЬ 4: Система транзакций\n")

    bank = Bank("Транзакционный банк",
                now_provider=lambda: datetime(2026, 1, 1, 12, 0))
    bank.add_client(Client("C401", "Анна Орлова", 30, "anna401"))
    bank.add_client(Client("C402", "Борис Крылов", 40, "boris402"))
    bank.add_client(Client("C403", "Виктор Зайцев", 25, "victor403"))

    anna_rub = bank.open_account("C401", "bank", currency=Currency.RUB)
    anna_usd = bank.open_account("C401", "bank", currency=Currency.USD)
    boris_premium = bank.open_account(
        "C402", "premium", currency=Currency.RUB,
        overdraft_limit=3000.0, commission=50.0, withdrawal_limit=20_000.0,
    )
    victor_rub = bank.open_account("C403", "bank", currency=Currency.RUB)

    bank.deposit(anna_rub.account_number, 20_000)
    bank.deposit(boris_premium.account_number, 1_000)
    bank.deposit(victor_rub.account_number, 500)

    # премиум-счёт можно увести в минус
    bank.withdraw(boris_premium.account_number, 1_500)
    # замороженный счёт не сможет отправить перевод
    bank.freeze_account(victor_rub.account_number)

    print("=== 1. Счета перед операциями ===")
    for account in (anna_rub, anna_usd, boris_premium, victor_rub):
        print(" ", account)

    print("\n=== 2. Создание 10 транзакций ===")
    transactions = [
        # обычный перевод между счетами в рублях
        Transaction(1_000, Currency.RUB, anna_rub.account_number,
                    boris_premium.account_number),
        # перевод с конвертацией RUB -> USD
        Transaction(9_000, Currency.RUB, anna_rub.account_number,
                    anna_usd.account_number),
        # внешний перевод — будет комиссия
        Transaction(2_000, Currency.RUB, anna_rub.account_number, "EXT-777",
                    external=True),
        # отправитель заморожен — перевод упадёт
        Transaction(100, Currency.RUB, victor_rub.account_number,
                    anna_rub.account_number),
        # с минусового премиум-счёта переводить можно (приоритет 5)
        Transaction(100, Currency.RUB, boris_premium.account_number,
                    anna_rub.account_number, priority=5),
        # слишком большая сумма — не хватит денег
        Transaction(999_999, Currency.RUB, anna_rub.account_number,
                    boris_premium.account_number),
        # пополнение и снятие
        Transaction(3_000, Currency.RUB, recipient=anna_rub.account_number,
                    transaction_type=TransactionType.DEPOSIT),
        Transaction(500, Currency.RUB, sender=anna_rub.account_number,
                    transaction_type=TransactionType.WITHDRAWAL),
        # приоритет 10 — выполнится самым первым
        Transaction(300, Currency.RUB, anna_rub.account_number,
                    boris_premium.account_number, priority=10),
        # отложенный внешний перевод на час
        Transaction(500, Currency.RUB, anna_rub.account_number, "EXT-888",
                    external=True),
    ]
    for transaction in transactions:
        print(" ", transaction)

    print("\n=== 3. Очередь: приоритеты, отложенная операция, отмена ===")
    queue = TransactionQueue()
    for index, transaction in enumerate(transactions, start=1):
        delay = 60 if index == 10 else 0  # последняя ждёт час
        queue.add(transaction, delay_minutes=delay)

    print("В очереди:", queue.size())
    print("Отложенных:", len(queue.delayed()))

    cancelled = queue.cancel(transactions[7].transaction_id)  # снятие 500
    print("Отменена:", cancelled)

    print("\n=== 4. Обработка очереди ===")
    processor = TransactionProcessor(bank)
    processed = processor.process(queue)
    print("Выполнено за проход:", len(processed))
    for transaction in processed:
        print(" ", transaction)
        if transaction.status == TransactionStatus.FAILED:
            print("     причина:", transaction.failure_reason)

    print("\n=== 5. Журнал ошибок процессора ===")
    for error in processor.get_errors():
        print(f"  {error['время']} | {error['транзакция']} | "
              f"попытка {error['попытка']}: {error['ошибка']}")

    print("\n=== 6. Отложенная операция ===")
    print("Осталось в очереди:", queue.size())
    for transaction in queue.delayed():
        print("  ждёт:", transaction)

    future = datetime.now() + timedelta(hours=2)
    for transaction in processor.process(queue, now=future):
        print("  выполнена:", transaction)

    print("\n=== 7. Итоговые балансы ===")
    for account in (anna_rub, anna_usd, boris_premium, victor_rub):
        print(" ", account)

    print("\nКомиссия за внешний перевод T3:",
          transactions[2].commission, transactions[2].currency.value)
    print("Конвертация T2: на USD-счёте", anna_usd.balance(), "USD")
    print("Премиум-счёт пережил перевод с минуса (T5)")
    print("Замороженный счёт Виктора:", victor_rub.status().value)

    print("\nПример get_transaction_info() для T3:")
    print(" ", transactions[2].get_transaction_info())


def demo_day5():
    print("\nДЕНЬ 5: Аудит и риск-анализ\n")

    # фиксированное время — чтобы демо было одинаковым при каждом запуске
    fixed_time = datetime(2026, 1, 1, 12, 0)
    bank = Bank("Аудиторский банк", now_provider=lambda: fixed_time)

    anna = Client("C501", "Анна Смирнова", 30, "anna501")
    boris = Client("C502", "Борис Волков", 35, "boris502")
    victor = Client("C503", "Виктор Соколов", 28, "victor503")
    gleb = Client("C504", "Глеб Морозов", 22, "gleb504")

    print("=== 1. Подготовка клиентов и счетов ===")
    for client in (anna, boris, victor, gleb):
        bank.add_client(client)
        print(" ", client)

    anna_acc = bank.open_account("C501", "bank")
    boris_acc = bank.open_account("C502", "bank")
    victor_acc = bank.open_account("C503", "bank")
    gleb_acc = bank.open_account("C504", "bank")

    # начальные суммы (прямое пополнение через банк, без риск-анализа)
    bank.deposit(anna_acc.account_number, 500_000)
    bank.deposit(boris_acc.account_number, 500_000)
    bank.deposit(victor_acc.account_number, 500_000)
    bank.deposit(gleb_acc.account_number, 1_000)

    # подключаем анализатор риска к банку
    analyzer = RiskAnalyzer(bank)
    bank.risk_analyzer = analyzer

    processor = TransactionProcessor(bank, now_provider=lambda: fixed_time)

    def operation(amount, sender=None, recipient=None,
                  transaction_type=TransactionType.TRANSFER,
                  created_at=fixed_time, external=False):
        """Короткая обёртка, чтобы не повторять created_at в демо."""
        return Transaction(
            amount, Currency.RUB,
            sender=sender, recipient=recipient,
            transaction_type=transaction_type,
            created_at=created_at,
            external=external,
        )

    # --- обычные операции ---
    normal = [
        operation(
            5_000, recipient=anna_acc.account_number,
            transaction_type=TransactionType.DEPOSIT,
        ),
        operation(
            2_000, sender=anna_acc.account_number,
            transaction_type=TransactionType.WITHDRAWAL,
        ),
        operation(
            1_000, anna_acc.account_number, boris_acc.account_number,
        ),
        operation(
            2_000, victor_acc.account_number, anna_acc.account_number,
        ),
    ]

    queue = TransactionQueue()
    for transaction in normal:
        queue.add(transaction)

    print("\n=== 2. Обычные операции (низкий риск) ===")
    for transaction in processor.process(queue):
        analysis = analyzer.get_analysis(transaction.transaction_id)
        print(
            f"  {transaction.transaction_id} | {transaction.status.value} | "
            f"риск: {analysis['уровень']} | "
            f"{transaction.amount} {transaction.currency.value}"
        )

    # --- подозрительные операции днём ---
    suspicious_day = [
        # крупная сумма, но получатель внутренний: средний риск
        operation(
            150_000, boris_acc.account_number, anna_acc.account_number,
        ),
        # крупная сумма + новый внешний счёт + частые операции: высокий риск
        operation(
            150_000, anna_acc.account_number, "EXT-NEW-777",
            external=True,
        ),
        # серия переводов на новые внешние счета
        operation(1_000, victor_acc.account_number, "EXT-BURST-1",
                  external=True),
        operation(1_000, victor_acc.account_number, "EXT-BURST-2",
                  external=True),
        operation(1_000, victor_acc.account_number, "EXT-BURST-3",
                  external=True),
        operation(1_000, victor_acc.account_number, "EXT-BURST-4",
                  external=True),
    ]

    queue = TransactionQueue()
    for transaction in suspicious_day:
        queue.add(transaction)

    print("\n=== 3. Подозрительные операции днём ===")
    for transaction in processor.process(queue):
        analysis = analyzer.get_analysis(transaction.transaction_id)
        print(
            f"  {transaction.transaction_id} | {transaction.status.value} | "
            f"риск: {analysis['уровень']} | "
            f"{transaction.amount} {transaction.currency.value}"
        )
        if transaction.failure_reason:
            print("     причина:", transaction.failure_reason)
        for flag in analysis["признаки"]:
            print("     признак:", flag)

    # --- ночная операция ---
    night_time = datetime(2026, 1, 1, 2, 30)
    night_transaction = operation(
        1_000, boris_acc.account_number, anna_acc.account_number,
        created_at=night_time,
    )

    queue = TransactionQueue()
    queue.add(night_transaction)

    print("\n=== 4. Ночная операция ===")
    for transaction in processor.process(queue):
        analysis = analyzer.get_analysis(transaction.transaction_id)
        print(
            f"  {transaction.transaction_id} | {transaction.status.value} | "
            f"риск: {analysis['уровень']}"
        )
        print("     причина:", transaction.failure_reason)
        for flag in analysis["признаки"]:
            print("     признак:", flag)

    # --- операция с ошибкой (для статистики ошибок) ---
    error_transaction = operation(
        50_000, gleb_acc.account_number, anna_acc.account_number,
    )

    queue = TransactionQueue()
    queue.add(error_transaction)

    print("\n=== 5. Операция с недостатком средств ===")
    for transaction in processor.process(queue):
        analysis = analyzer.get_analysis(transaction.transaction_id)
        print(
            f"  {transaction.transaction_id} | {transaction.status.value} | "
            f"риск: {analysis['уровень']}"
        )
        print("     причина:", transaction.failure_reason)
        print("     попыток:", transaction.attempts)

    # --- отчёт по журналу аудита ---
    print("\n=== 6. Журнал аудита ===")
    print("Всего записей:", bank.audit_log.size())
    print("По уровням:", bank.audit_log.statistics())

    print("\nТолько критические записи:")
    for record in bank.audit_log.by_level(LogLevel.CRITICAL):
        print(f"  {record['время']} | {record['сообщение']}")

    print("\nПоиск по слову «заблокирована»:")
    for record in bank.audit_log.search("заблокирована"):
        print(f"  {record['уровень'].upper()} | {record['сообщение']}")
        print("     детали:", record["детали"])

    # --- отчёт по подозрительным операциям ---
    print("\n=== 7. Отчёт: подозрительные операции ===")
    for row in analyzer.get_suspicious_operations():
        print(
            f"  {row['transaction_id']} | {row['клиент']} | "
            f"{row['сумма']} {row['валюта']} | риск: {row['уровень']}"
        )
        for flag in row["признаки"]:
            print("     признак:", flag)

    # --- риск-профили клиентов ---
    print("\n=== 8. Отчёт: риск-профили клиентов ===")
    for client in (anna, boris, victor, gleb):
        profile = analyzer.get_client_risk_profile(client.client_id)
        print(
            f"  {profile['клиент']} ({profile['id']}): "
            f"операций {profile['всего_операций']}, "
            f"итоговый риск: {profile['итоговый_уровень']}"
        )
        print(
            f"     низкий: {profile['низкий']}, "
            f"средний: {profile['средний']}, "
            f"высокий: {profile['высокий']}, "
            f"подозрительных: {profile['подозрительных']}"
        )

    # --- статистика ошибок процессора ---
    print("\n=== 9. Отчёт: статистика ошибок ===")
    for reason, count in processor.get_error_statistics().items():
        print(f"  {count} раз: {reason}")

    # --- сохранение журнала в файл ---
    print("\n=== 10. Сохранение журнала аудита ===")
    path = bank.audit_log.save_to_file("audit_day5.log")
    print("Журнал сохранён в файл:", path)

    print("\n=== 11. Итоговые балансы ===")
    for account in (anna_acc, boris_acc, victor_acc, gleb_acc):
        print(" ", account)


def demo_day6():
    print("\nДЕНЬ 6: Комплексная демонстрация банковской системы\n")

    # фиксируем время, чтобы отчёты не зависели от реальных часов
    base_time = datetime(2026, 2, 10, 9, 0)
    night_time = datetime(2026, 2, 10, 2, 30)
    bank = Bank("Демонстрационный банк", now_provider=lambda: base_time)

    # --- 1. Клиенты ---
    print("=== 1. Инициализация: клиенты ===")
    clients = [
        Client("C601", "Анна Иванова", 30, "anna601"),
        Client("C602", "Борис Петров", 35, "boris602"),
        Client("C603", "Виктор Сидоров", 28, "victor603"),
        Client("C604", "Мария Кузнецова", 26, "maria604"),
        Client("C605", "Дмитрий Орлов", 40, "dmitry605"),
        Client("C606", "Елена Соколова", 33, "elena606"),
    ]
    for client in clients:
        bank.add_client(client)
        print(" ", client)

    anna, boris, victor, maria, dmitry, elena = clients

    # --- 2. Счета ---
    print("\n=== 2. Инициализация: счета ===")

    def open_named(client_id, account_type, amount, **options):
        account = bank.open_account(client_id, account_type, **options)
        bank.deposit(account.account_number, amount)
        return account

    anna_main = open_named("C601", "bank", 200_000)
    anna_extra = open_named("C601", "bank", 30_000)
    anna_savings = open_named("C601", "savings", 100_000)

    boris_main = open_named("C602", "bank", 250_000)
    boris_premium = open_named("C602", "premium", 40_000, overdraft_limit=50_000)
    boris_invest = open_named("C602", "investment", 60_000)

    victor_main = open_named("C603", "bank", 80_000)
    victor_savings = open_named("C603", "savings", 50_000)

    maria_main = open_named("C604", "bank", 120_000)
    maria_extra = open_named("C604", "bank", 20_000)

    dmitry_premium = open_named("C605", "premium", 150_000, overdraft_limit=50_000)
    dmitry_main = open_named("C605", "bank", 70_000)

    elena_main = open_named("C606", "bank", 90_000)
    elena_invest = open_named("C606", "investment", 40_000)
    elena_frozen = open_named("C606", "bank", 5_000)

    # этот счёт заранее заморожен — на нём будут ошибочные операции
    bank.freeze_account(elena_frozen.account_number)

    all_accounts = bank.get_all_accounts()
    print("Всего счетов:", len(all_accounts))
    for account in all_accounts:
        print(" ", account)

    # подключаем анализатор риска и обработчик транзакций
    analyzer = RiskAnalyzer(bank)
    bank.risk_analyzer = analyzer
    processor = TransactionProcessor(bank, now_provider=lambda: base_time)

    def make(amount, sender=None, recipient=None,
             transaction_type=TransactionType.TRANSFER,
             minutes=0, priority=0, created_at=None, external=False):
        """Создаёт транзакцию с заданным временем."""
        moment = created_at or (base_time + timedelta(minutes=minutes))
        return Transaction(
            amount, Currency.RUB,
            sender=sender, recipient=recipient,
            transaction_type=transaction_type,
            priority=priority,
            created_at=moment,
            external=external,
        )

    # --- 3. 42 транзакции: обычные, ошибочные, подозрительные ---
    print("\n=== 3. Создание 41 дневной транзакции ===")
    transactions = [
        # 24 обычные операции
        make(5_000, anna_main.account_number, boris_main.account_number, minutes=0),
        make(3_000, boris_main.account_number, victor_main.account_number, minutes=5),
        make(4_000, victor_main.account_number, maria_main.account_number, minutes=10),
        make(2_000, maria_main.account_number, dmitry_main.account_number, minutes=15),
        make(6_000, dmitry_main.account_number, elena_main.account_number, minutes=20),
        make(7_000, elena_main.account_number, anna_main.account_number, minutes=25),
        make(8_000, anna_extra.account_number, anna_savings.account_number, minutes=30),
        make(9_000, boris_invest.account_number, boris_premium.account_number, minutes=35),
        make(1_000, anna_main.account_number, anna_extra.account_number, minutes=40),
        make(1_500, boris_main.account_number, boris_premium.account_number, minutes=45),
        make(2_000, victor_savings.account_number, victor_main.account_number, minutes=50),
        make(2_500, maria_extra.account_number, maria_main.account_number, minutes=55),
        make(3_000, dmitry_premium.account_number, dmitry_main.account_number, minutes=60),
        make(3_500, elena_invest.account_number, elena_main.account_number, minutes=65),
        make(10_000, recipient=anna_main.account_number,
             transaction_type=TransactionType.DEPOSIT, minutes=70),
        make(2_000, sender=boris_main.account_number,
             transaction_type=TransactionType.WITHDRAWAL, minutes=75),
        make(3_000, recipient=victor_main.account_number,
             transaction_type=TransactionType.DEPOSIT, minutes=80),
        make(1_000, sender=maria_main.account_number,
             transaction_type=TransactionType.WITHDRAWAL, minutes=85),
        make(4_000, recipient=dmitry_main.account_number,
             transaction_type=TransactionType.DEPOSIT, minutes=90),
        make(1_500, sender=elena_main.account_number,
             transaction_type=TransactionType.WITHDRAWAL, minutes=95),
        make(5_000, anna_savings.account_number, boris_main.account_number, minutes=100),
        make(4_000, boris_premium.account_number, anna_main.account_number, minutes=105),
        make(6_000, victor_main.account_number, elena_main.account_number, minutes=110),
        make(7_000, maria_main.account_number, dmitry_main.account_number, minutes=115),

        # 6 ошибочных операций
        make(1_000_000, anna_main.account_number, boris_main.account_number, minutes=120),  # недостаточно средств
        make(500, elena_frozen.account_number, anna_main.account_number, minutes=125),        # счёт заморожен
        make(200, recipient=elena_frozen.account_number,
             transaction_type=TransactionType.DEPOSIT, minutes=130),
        make(300, sender=elena_frozen.account_number,
             transaction_type=TransactionType.WITHDRAWAL, minutes=135),
        make(500_000, victor_main.account_number, maria_main.account_number, minutes=140),   # недостаточно средств
        make(400_000, sender=dmitry_main.account_number,
             transaction_type=TransactionType.WITHDRAWAL, minutes=145),

        # 11 подозрительных операций
        make(120_000, boris_main.account_number, anna_main.account_number, minutes=150),      # крупная сумма
        make(150_000, anna_main.account_number, "EXT-NEW-601", minutes=155, external=True),   # крупная + новый счёт
        make(1_000, maria_main.account_number, "EXT-RAPID-1", minutes=160, external=True),
        make(1_000, maria_main.account_number, "EXT-RAPID-2", minutes=161, external=True),
        make(1_000, maria_main.account_number, "EXT-RAPID-3", minutes=162, external=True),
        make(1_000, maria_main.account_number, "EXT-RAPID-4", minutes=163, external=True),
        make(1_000, maria_main.account_number, "EXT-RAPID-5", minutes=164, external=True),
        make(1_000, maria_main.account_number, "EXT-RAPID-6", minutes=165, external=True),
        make(110_000, dmitry_main.account_number, "EXT-NEW-602", minutes=170, external=True), # крупная + новый счёт
        make(100_000, elena_invest.account_number, anna_main.account_number, minutes=175),    # крупная сумма
        make(2_000, victor_main.account_number, "EXT-NEW-603", minutes=180, external=True),   # новый счёт
    ]
    print("Создано дневных:", len(transactions))

    night_transaction = make(
        1_000, elena_main.account_number, boris_main.account_number,
        created_at=night_time,
    )
    print("Ночная транзакция:", night_transaction)

    # --- 4. Попадание в очередь ---
    print("\n=== 4. Попадание в очередь ===")
    queue = TransactionQueue()
    for transaction in transactions:
        queue.add(transaction)
    night_queue = TransactionQueue()
    night_queue.add(night_transaction)

    print("Дневных в очереди:", queue.size())
    print("Ночных в очереди:", night_queue.size())
    print("Первые 5 в очереди:")
    for transaction in queue.all()[:5]:
        print("  ", transaction)

    # --- 5. Исполнение и отклонение ---
    print("\n=== 5. Исполнение и отклонение ===")
    history = []
    history.extend(processor.process(queue))
    history.extend(processor.process(night_queue))

    completed = [t for t in history if t.status == TransactionStatus.COMPLETED]
    failed = [t for t in history if t.status == TransactionStatus.FAILED]

    print("Обработано всего:", len(history))
    print("Исполнено:", len(completed))
    print("Отклонено:", len(failed))

    print("\nПримеры исполненных:")
    for transaction in completed[:5]:
        print("  ", transaction)

    print("\nВсе отклонённые операции:")
    for transaction in failed:
        analysis = analyzer.get_analysis(transaction.transaction_id)
        level = analysis["уровень"] if analysis else "n/a"
        print(
            f"  {transaction.transaction_id} | {transaction.amount} "
            f"{transaction.currency.value} | риск: {level}"
        )
        print("     причина:", transaction.failure_reason)

    # --- 6. Пользовательский сценарий: счета клиента ---
    print("\n=== 6. Сценарий: счета Анны ===")
    for number in anna.account_numbers():
        print("  ", bank.get_account(number))

    # --- 7. Пользовательский сценарий: история клиента ---
    print("\n=== 7. Сценарий: история операций Анны (последние 10) ===")
    anna_numbers = set(anna.account_numbers())
    anna_history = [
        t for t in history
        if t.sender in anna_numbers or t.recipient in anna_numbers
    ]
    for transaction in anna_history[-10:]:
        analysis = analyzer.get_analysis(transaction.transaction_id)
        level = analysis["уровень"] if analysis else "n/a"
        print(
            f"  {transaction.transaction_id} | {transaction.transaction_type.value} "
            f"| {transaction.amount} {transaction.currency.value} | "
            f"{transaction.status.value} | риск: {level}"
        )

    # --- 8. Пользовательский сценарий: подозрительные операции ---
    print("\n=== 8. Сценарий: подозрительные операции ===")
    print("Подозрительных действий у Анны:", len(anna.suspicious_actions()))
    for action in anna.suspicious_actions():
        print("  Анна:", action)
    print("Подозрительных операций в системе:", len(analyzer.get_suspicious_operations()))

    # --- 9. Отчёты ---
    print("\n=== 9. Отчёт: топ-3 клиентов ===")
    for place, row in enumerate(bank.get_clients_ranking()[:3], start=1):
        print(
            f"  {place}. {row['клиент']} ({row['id']}): "
            f"{row['баланс']:.2f} {Currency.RUB.value}"
        )

    print("\n=== 10. Отчёт: статистика транзакций ===")
    by_status = {}
    by_type = {}
    for transaction in history:
        status = transaction.status.value
        kind = transaction.transaction_type.value
        by_status[status] = by_status.get(status, 0) + 1
        by_type[kind] = by_type.get(kind, 0) + 1

    print("По статусам:", by_status)
    print("По типам:", by_type)

    blocked = sum(
        1 for t in failed
        if t.failure_reason and "Заблокировано" in t.failure_reason
    )
    print("Заблокировано риск-контролем:", blocked)
    print("Ошибок процессора:", len(processor.get_errors()))

    print("\n=== 11. Отчёт: общий баланс ===")
    print(
        f"Общий баланс банка: {bank.get_total_balance():.2f} "
        f"{Currency.RUB.value}"
    )
    print("Журнал аудита:", bank.audit_log.statistics())

    path = bank.audit_log.save_to_file("audit_day6.log")
    print("Журнал Дня 6 сохранён в файл:", path)


def demo_day7():
    print("\nДЕНЬ 7: Система отчётности и визуализации\n")

    # фиксируем время, чтобы отчёты и графики были стабильными
    base_time = datetime(2026, 3, 1, 10, 0)
    bank = Bank("Отчётный банк", now_provider=lambda: base_time)

    print("=== 1. Подготовка данных ===")
    anna = Client("C701", "Анна Репортова", 29, "anna701")
    boris = Client("C702", "Борис Графиков", 36, "boris702")
    viktor = Client("C703", "Виктор Рисков", 31, "viktor703")
    for client in (anna, boris, viktor):
        bank.add_client(client)
        print(" ", client)

    anna_bank = bank.open_account("C701", "bank", currency=Currency.RUB)
    anna_savings = bank.open_account("C701", "savings", currency=Currency.RUB,
                                     min_balance=1000, monthly_rate=0.02)
    boris_bank = bank.open_account("C702", "bank", currency=Currency.RUB)
    boris_premium = bank.open_account("C702", "premium", currency=Currency.RUB,
                                      overdraft_limit=5000, commission=50,
                                      withdrawal_limit=50000)
    viktor_bank = bank.open_account("C703", "bank", currency=Currency.RUB)

    bank.deposit(anna_bank.account_number, 120_000)
    bank.deposit(anna_savings.account_number, 40_000)
    bank.deposit(boris_bank.account_number, 90_000)
    bank.deposit(boris_premium.account_number, 30_000)
    bank.deposit(viktor_bank.account_number, 70_000)

    # подключаем риск-анализатор и обработчик
    analyzer = RiskAnalyzer(bank)
    bank.risk_analyzer = analyzer
    processor = TransactionProcessor(bank, now_provider=lambda: base_time)

    def make(amount, sender=None, recipient=None,
             transaction_type=TransactionType.TRANSFER,
             minutes=0, external=False):
        return Transaction(
            amount, Currency.RUB,
            sender=sender, recipient=recipient,
            transaction_type=transaction_type,
            created_at=base_time + timedelta(minutes=minutes),
            external=external,
        )

    # Набор операций: обычные + подозрительные/ошибочные
    transactions = [
        make(5_000, anna_bank.account_number, boris_bank.account_number, minutes=0),
        make(3_000, boris_bank.account_number, anna_bank.account_number, minutes=10),
        make(10_000, recipient=anna_bank.account_number,
             transaction_type=TransactionType.DEPOSIT, minutes=20),
        make(2_000, sender=boris_bank.account_number,
             transaction_type=TransactionType.WITHDRAWAL, minutes=30),
        make(4_000, anna_bank.account_number, anna_savings.account_number, minutes=40),
        make(120_000, viktor_bank.account_number, anna_bank.account_number, minutes=50),  # крупная
        make(150_000, anna_bank.account_number, "EXT-701", minutes=60, external=True),    # крупная + внешний
        make(1_000, viktor_bank.account_number, "EXT-702", minutes=70, external=True),
        make(1_000, viktor_bank.account_number, "EXT-703", minutes=71, external=True),
        make(1_000, viktor_bank.account_number, "EXT-704", minutes=72, external=True),
        make(1_000, viktor_bank.account_number, "EXT-705", minutes=73, external=True),    # частые + новые
        make(500_000, boris_bank.account_number, anna_bank.account_number, minutes=80),   # ошибка: мало средств
    ]

    queue = TransactionQueue()
    for tx in transactions:
        queue.add(tx)

    history = processor.process(queue)
    print("Операций обработано:", len(history))
    print("Успешно:", len([t for t in history if t.status == TransactionStatus.COMPLETED]))
    print("Отклонено:", len([t for t in history if t.status == TransactionStatus.FAILED]))

    # --- генерация отчётов ---
    print("\n=== 2. Генерация отчётов ===")
    builder = ReportBuilder(
        bank,
        audit_log=bank.audit_log,
        risk_analyzer=analyzer,
        transactions=history,
    )

    client_report = builder.generate_client_report("C701")
    bank_report = builder.generate_bank_report()
    risk_report = builder.generate_risk_report()

    # Текстовые отчёты (формирование)
    client_text = builder.format_text_report(client_report)
    bank_text = builder.format_text_report(bank_report)
    risk_text = builder.format_text_report(risk_report)

    print("\n--- Текстовый отчёт по клиенту (фрагмент) ---")
    print("\n".join(client_text.splitlines()[:18]))
    print("...")

    print("\n--- Текстовый отчёт по банку (фрагмент) ---")
    print("\n".join(bank_text.splitlines()[:14]))
    print("...")

    print("\n--- Текстовый отчёт по рискам (фрагмент) ---")
    print("\n".join(risk_text.splitlines()[:16]))
    print("...")

    # --- экспорт ---
    print("\n=== 3. Экспорт JSON / CSV / текст ===")
    out_dir = Path("reports/day7")
    files = []
    files.append(builder.export_to_json(client_report, out_dir / "client_report.json"))
    files.append(builder.export_to_csv(client_report, out_dir / "client_report.csv"))
    files.append(builder.export_text(client_report, out_dir / "client_report.txt"))

    files.append(builder.export_to_json(bank_report, out_dir / "bank_report.json"))
    files.append(builder.export_to_csv(bank_report, out_dir / "bank_report.csv"))
    files.append(builder.export_text(bank_report, out_dir / "bank_report.txt"))

    files.append(builder.export_to_json(risk_report, out_dir / "risk_report.json"))
    files.append(builder.export_to_csv(risk_report, out_dir / "risk_report.csv"))
    files.append(builder.export_text(risk_report, out_dir / "risk_report.txt"))

    for path in files:
        print("  сохранён файл:", path)

    # --- графики ---
    print("\n=== 4. Сохранение графиков ===")
    chart_paths = []
    chart_paths.extend(builder.save_charts(client_report, out_dir / "charts"))
    chart_paths.extend(builder.save_charts(bank_report, out_dir / "charts"))
    chart_paths.extend(builder.save_charts(risk_report, out_dir / "charts"))

    for path in chart_paths:
        print("  сохранён график:", path)

    print("\nИтого графиков:", len(chart_paths))
    print("Итого файлов отчётов:", len(files))


if __name__ == "__main__":
    demo_day1()
    demo_day2()
    demo_day3()
    demo_day4()
    demo_day5()
    demo_day6()
    demo_day7()

