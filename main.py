from banking import (
    BankAccount,
    SavingsAccount,
    PremiumAccount,
    InvestmentAccount,
    Currency,
    AccountFrozenError,
    AccountClosedError,
    InvalidOperationError,
    InsufficientFundsError,
    InvalidAssetTypeError,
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


if __name__ == "__main__":
    demo_day1()
    demo_day2()