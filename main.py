from banking import (
    BankAccount,
    Currency,
    AccountFrozenError,
    AccountClosedError,
    InvalidOperationError,
    InsufficientFundsError,
)


def main():
    print("=== 1. Создание счетов ===")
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


if __name__ == "__main__":
    main()