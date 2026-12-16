from datetime import datetime, timedelta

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


if __name__ == "__main__":
    demo_day1()
    demo_day2()
    demo_day3()
    demo_day4()
    demo_day5()