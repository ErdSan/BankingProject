import csv
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from .enums import LogLevel, RiskLevel, TransactionStatus
from .exceptions import InvalidOperationError
from .money import money, ZERO_MONEY


class ReportBuilder:
    """Формирует текстовые, JSON и CSV отчёты и сохраняет графики."""

    def __init__(self, bank, audit_log=None, risk_analyzer=None, transactions=None):
        self.bank = bank
        self.audit_log = audit_log or getattr(bank, "audit_log", None)
        self.risk_analyzer = risk_analyzer or getattr(bank, "risk_analyzer", None)
        # список транзакций можно передать отдельно (например, из demo)
        self.transactions = list(transactions or [])

    # ------------------------------------------------------------------
    # Отчёт по клиенту
    # ------------------------------------------------------------------
    def generate_client_report(self, client_id):
        """Собирает отчёт по одному клиенту."""
        client = self.bank.get_client(client_id)
        accounts = []
        total_rub = ZERO_MONEY

        for number in client.account_numbers():
            account = self.bank.get_account(number)
            total = self.bank._account_total(account)
            total_rub = money(total_rub + self._to_rub(total, account.currency))
            accounts.append({
                "номер": account.account_number,
                "тип": type(account).__name__,
                "статус": account.status().value,
                "баланс": self._money_to_str(account.balance()),
                "валюта": account.currency.value,
                "итого_в_валюте_счёта": self._money_to_str(total),
                "итого_rub": self._money_to_str(self._to_rub(total, account.currency)),
            })

        client_transactions = self._transactions_for_client(client)
        operations = [self._transaction_row(t) for t in client_transactions]
        status_stats = self._count_by(operations, "статус")
        type_stats = self._count_by(operations, "тип")

        risk_profile = None
        if self.risk_analyzer is not None:
            risk_profile = self.risk_analyzer.get_client_risk_profile(client_id)

        report = {
            "тип": "client",
            "название": f"Отчёт по клиенту: {client.full_name}",
            "дата_формирования": self._now_text(),
            "клиент": {
                "id": client.client_id,
                "фио": client.full_name,
                "возраст": client.age,
                "статус": client.status().value,
                "количество_счетов": len(accounts),
                "общий_баланс_rub": self._money_to_str(total_rub),
            },
            "счета": accounts,
            "операции": operations,
            "статистика_операций": {
                "всего": len(operations),
                "по_статусам": status_stats,
                "по_типам": type_stats,
            },
            "риск_профиль": risk_profile,
            "подозрительные_действия": client.suspicious_actions(),
            # данные для линейного графика
            "динамика_баланса": self.build_client_balance_history(client_id),
        }
        return report

    # ------------------------------------------------------------------
    # Отчёт по банку
    # ------------------------------------------------------------------
    def generate_bank_report(self):
        """Собирает общий отчёт по банку."""
        accounts = self.bank.get_all_accounts()
        ranking = []
        for row in self.bank.get_clients_ranking():
            ranking.append({
                "id": row["id"],
                "клиент": row["клиент"],
                "баланс_rub": self._money_to_str(row["баланс"]),
            })

        account_rows = []
        by_status = {}
        by_type = {}
        by_currency = {}
        for account in accounts:
            status = account.status().value
            acc_type = type(account).__name__
            currency = account.currency.value
            by_status[status] = by_status.get(status, 0) + 1
            by_type[acc_type] = by_type.get(acc_type, 0) + 1
            by_currency[currency] = by_currency.get(currency, 0) + 1
            account_rows.append({
                "номер": account.account_number,
                "владелец": account.owner,
                "тип": acc_type,
                "статус": status,
                "валюта": currency,
                "баланс": self._money_to_str(account.balance()),
            })

        operations = [self._transaction_row(t) for t in self.transactions]
        tx_by_status = self._count_by(operations, "статус")
        tx_by_type = self._count_by(operations, "тип")

        audit_stats = {}
        if self.audit_log is not None:
            audit_stats = self.audit_log.statistics()

        report = {
            "тип": "bank",
            "название": f"Отчёт по банку: {self.bank.name}",
            "дата_формирования": self._now_text(),
            "банк": {
                "название": self.bank.name,
                "клиентов": len(self.bank._clients),
                "счетов": len(accounts),
                "общий_баланс_rub": self._money_to_str(self.bank.get_total_balance()),
            },
            "счета_по_статусам": by_status,
            "счета_по_типам": by_type,
            "счета_по_валютам": by_currency,
            "рейтинг_клиентов": ranking,
            "операции": operations,
            "статистика_операций": {
                "всего": len(operations),
                "по_статусам": tx_by_status,
                "по_типам": tx_by_type,
            },
            "статистика_аудита": audit_stats,
            "счета": account_rows,
            # данные для линейного графика
            "динамика_баланса": self.build_bank_balance_history(),
        }
        return report

    # ------------------------------------------------------------------
    # Отчёт по рискам
    # ------------------------------------------------------------------
    def generate_risk_report(self):
        """Собирает отчёт по рискам и подозрительным операциям."""
        if self.risk_analyzer is None:
            raise InvalidOperationError("Анализатор риска не подключён")

        analyses = self.risk_analyzer.all_analyses()
        suspicious = self.risk_analyzer.get_suspicious_operations()

        by_level = {level.value: 0 for level in RiskLevel}
        by_type = {}
        flag_counts = {}
        for row in analyses:
            level = row.get("уровень", "unknown")
            by_level[level] = by_level.get(level, 0) + 1
            tx_type = row.get("тип", "unknown")
            by_type[tx_type] = by_type.get(tx_type, 0) + 1
            for flag in row.get("признаки", []):
                # Берём короткое имя признака до двоеточия
                name = flag.split(":", 1)[0].strip()
                flag_counts[name] = flag_counts.get(name, 0) + 1

        # Профили клиентов, у которых были операции
        client_ids = []
        seen = set()
        for row in analyses:
            cid = row.get("клиент_id")
            if cid and cid not in seen:
                seen.add(cid)
                client_ids.append(cid)

        profiles = []
        for cid in client_ids:
            try:
                profiles.append(self.risk_analyzer.get_client_risk_profile(cid))
            except Exception:
                # если клиент был удалён, просто пропускаем
                continue

        audit_critical = []
        if self.audit_log is not None:
            for record in self.audit_log.by_level(LogLevel.CRITICAL):
                audit_critical.append({
                    "время": record["время"],
                    "сообщение": record["сообщение"],
                    "детали": record.get("детали", {}),
                })

        report = {
            "тип": "risk",
            "название": f"Отчёт по рискам: {self.bank.name}",
            "дата_формирования": self._now_text(),
            "сводка": {
                "всего_проверено": len(analyses),
                "подозрительных": len(suspicious),
                "по_уровням": by_level,
                "по_типам": by_type,
            },
            "признаки": flag_counts,
            "подозрительные_операции": suspicious,
            "риск_профили_клиентов": profiles,
            "критические_события_аудита": audit_critical,
            # данные для линейного графика
            "динамика_подозрительных": self.build_risk_history(),
        }
        return report

    # ------------------------------------------------------------------
    # Текстовый отчёт
    # ------------------------------------------------------------------
    def format_text_report(self, report):
        """Преобразует отчёт (dict) в читаемый текст."""
        lines = []
        lines.append("=" * 60)
        lines.append(report.get("название", "Отчёт"))
        lines.append(f"Дата формирования: {report.get('дата_формирования', '')}")
        lines.append("=" * 60)

        report_type = report.get("тип")
        if report_type == "client":
            self._text_client(report, lines)
        elif report_type == "bank":
            self._text_bank(report, lines)
        elif report_type == "risk":
            self._text_risk(report, lines)
        else:
            lines.append(json.dumps(report, ensure_ascii=False, indent=2, default=str))

        return "\n".join(lines)

    def _text_client(self, report, lines):
        client = report["клиент"]
        lines.append("")
        lines.append("[Клиент]")
        lines.append(f"  ID: {client['id']}")
        lines.append(f"  ФИО: {client['фио']}")
        lines.append(f"  Возраст: {client['возраст']}")
        lines.append(f"  Статус: {client['статус']}")
        lines.append(f"  Счетов: {client['количество_счетов']}")
        lines.append(f"  Общий баланс: {client['общий_баланс_rub']} RUB")

        lines.append("")
        lines.append("[Счета]")
        if not report["счета"]:
            lines.append("  (нет счетов)")
        for acc in report["счета"]:
            lines.append(
                f"  - {acc['номер']} | {acc['тип']} | {acc['статус']} | "
                f"{acc['баланс']} {acc['валюта']} (итого {acc['итого_rub']} RUB)"
            )

        stats = report["статистика_операций"]
        lines.append("")
        lines.append("[Операции]")
        lines.append(f"  Всего: {stats['всего']}")
        lines.append(f"  По статусам: {stats['по_статусам']}")
        lines.append(f"  По типам: {stats['по_типам']}")
        for op in report["операции"][-10:]:
            lines.append(
                f"  - {op['время']} | {op['id']} | {op['тип']} | {op['сумма']} {op['валюта']} | "
                f"{op['статус']} | риск: {op['риск']}"
            )

        rp = report.get("риск_профиль")
        lines.append("")
        lines.append("[Риск-профиль]")
        if rp:
            lines.append(f"  Итоговый уровень: {rp['итоговый_уровень']}")
            lines.append(
                f"  Низкий: {rp['низкий']}, средний: {rp['средний']}, высокий: {rp['высокий']}"
            )
        else:
            lines.append("  (анализатор риска не подключён)")

        lines.append("")
        lines.append("[Подозрительные действия клиента]")
        actions = report.get("подозрительные_действия", [])
        if not actions:
            lines.append("  (нет)")
        for action in actions:
            lines.append(f"  - {action}")

    def _text_bank(self, report, lines):
        bank = report["банк"]
        lines.append("")
        lines.append("[Банк]")
        lines.append(f"  Название: {bank['название']}")
        lines.append(f"  Клиентов: {bank['клиентов']}")
        lines.append(f"  Счетов: {bank['счетов']}")
        lines.append(f"  Общий баланс: {bank['общий_баланс_rub']} RUB")

        lines.append("")
        lines.append("[Счета]")
        lines.append(f"  По статусам: {report['счета_по_статусам']}")
        lines.append(f"  По типам: {report['счета_по_типам']}")
        lines.append(f"  По валютам: {report['счета_по_валютам']}")

        lines.append("")
        lines.append("[Рейтинг клиентов]")
        if not report["рейтинг_клиентов"]:
            lines.append("  (нет клиентов)")
        for i, row in enumerate(report["рейтинг_клиентов"], start=1):
            lines.append(f"  {i}. {row['клиент']} ({row['id']}): {row['баланс_rub']} RUB")

        stats = report["статистика_операций"]
        lines.append("")
        lines.append("[Операции]")
        lines.append(f"  Всего: {stats['всего']}")
        lines.append(f"  По статусам: {stats['по_статусам']}")
        lines.append(f"  По типам: {stats['по_типам']}")

        lines.append("")
        lines.append("[Аудит]")
        lines.append(f"  Статистика: {report.get('статистика_аудита', {})}")

    def _text_risk(self, report, lines):
        summary = report["сводка"]
        lines.append("")
        lines.append("[Сводка рисков]")
        lines.append(f"  Проверено операций: {summary['всего_проверено']}")
        lines.append(f"  Подозрительных: {summary['подозрительных']}")
        lines.append(f"  По уровням: {summary['по_уровням']}")
        lines.append(f"  По типам: {summary['по_типам']}")

        lines.append("")
        lines.append("[Признаки риска]")
        if not report["признаки"]:
            lines.append("  (нет)")
        for name, count in report["признаки"].items():
            lines.append(f"  - {name}: {count}")

        lines.append("")
        lines.append("[Подозрительные операции]")
        if not report["подозрительные_операции"]:
            lines.append("  (нет)")
        for row in report["подозрительные_операции"]:
            lines.append(
                f"  - {row.get('время', '')} | {row.get('transaction_id', '')} | "
                f"{row.get('клиент', '')} | {row.get('сумма', '')} {row.get('валюта', '')} | "
                f"риск: {row.get('уровень', '')}"
            )
            for flag in row.get("признаки", []):
                lines.append(f"      признак: {flag}")

        lines.append("")
        lines.append("[Риск-профили клиентов]")
        if not report["риск_профили_клиентов"]:
            lines.append("  (нет)")
        for p in report["риск_профили_клиентов"]:
            lines.append(
                f"  - {p['клиент']} ({p['id']}): итоговый={p['итоговый_уровень']}, "
                f"операций={p['всего_операций']}, подозрительных={p['подозрительных']}"
            )

        lines.append("")
        lines.append("[Критические события аудита]")
        if not report["критические_события_аудита"]:
            lines.append("  (нет)")
        for item in report["критические_события_аудита"]:
            lines.append(f"  - {item['время']} | {item['сообщение']}")

    # ------------------------------------------------------------------
    # Экспорт
    # ------------------------------------------------------------------
    def export_to_json(self, report, path):
        """Сохраняет отчёт в JSON."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(report, file, ensure_ascii=False, indent=2, default=self._json_default)
        return str(path)

    def export_to_csv(self, report, path):
        """Сохраняет табличную часть отчёта в CSV.

        Для client-отчёта сохраняются операции, для bank — счета,
        для risk — подозрительные операции.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        rows = self._csv_rows(report)
        fieldnames = self._csv_fieldnames(rows)
        # utf-8-sig добавляет BOM — так Excel на Windows корректно открывает кириллицу
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: self._csv_value(row.get(key)) for key in fieldnames})
        return str(path)

    def export_text(self, report, path):
        """Сохраняет текстовый отчёт в файл."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = self.format_text_report(report)
        path.write_text(text, encoding="utf-8")
        return str(path)

    def _csv_rows(self, report):
        report_type = report.get("тип")
        if report_type == "client":
            return report.get("операции", [])
        if report_type == "bank":
            # для банка удобнее выгружать счета; если счетов нет — операции
            return report.get("счета", []) or report.get("операции", [])
        if report_type == "risk":
            rows = []
            for row in report.get("подозрительные_операции", []):
                flat = dict(row)
                flat["признаки"] = "; ".join(row.get("признаки", []))
                rows.append(flat)
            return rows
        return []

    def _csv_fieldnames(self, rows):
        if not rows:
            return ["пусто"]
        # сохраняем порядок ключей из первой строки, добавляем новые из остальных
        names = list(rows[0].keys())
        seen = set(names)
        for row in rows[1:]:
            for key in row.keys():
                if key not in seen:
                    seen.add(key)
                    names.append(key)
        return names

    def _csv_value(self, value):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, default=self._json_default)
        return value

    # ------------------------------------------------------------------
    # Графики
    # ------------------------------------------------------------------
    def save_charts(self, report, output_dir="reports/charts"):
        """Создаёт графики по отчёту и сохраняет их в папку.

        Возвращает список путей к созданным файлам.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            import matplotlib
            matplotlib.use("Agg")  # без окна, просто сохранение в файл
            import matplotlib.pyplot as plt
        except ModuleNotFoundError as error:
            raise InvalidOperationError(
                "Для графиков нужна библиотека matplotlib. "
                "Установите её: pip install matplotlib"
            ) from error

        # Небольшая настройка шрифта для кириллицы
        plt.rcParams["font.family"] = "DejaVu Sans"

        paths = []
        report_type = report.get("тип", "report")
        prefix = output_dir / f"{report_type}_report"

        # Круговая диаграмма
        pie_labels, pie_values, pie_title = self._pie_data(report)
        if pie_values:
            fig, ax = plt.subplots(figsize=(7, 7))
            ax.pie(pie_values, labels=pie_labels, autopct="%1.1f%%", startangle=90)
            ax.set_title(pie_title)
            ax.axis("equal")
            pie_path = prefix.with_name(prefix.name + "_pie.png")
            fig.tight_layout()
            fig.savefig(pie_path, dpi=150)
            plt.close(fig)
            paths.append(str(pie_path))

        # Столбчатая диаграмма
        bar_labels, bar_values, bar_title, bar_xlabel, bar_ylabel = self._bar_data(report)
        if bar_values:
            fig, ax = plt.subplots(figsize=(9, 5))
            ax.bar(bar_labels, bar_values)
            ax.set_title(bar_title)
            ax.set_xlabel(bar_xlabel)
            ax.set_ylabel(bar_ylabel)
            ax.tick_params(axis="x", rotation=20)
            bar_path = prefix.with_name(prefix.name + "_bar.png")
            fig.tight_layout()
            fig.savefig(bar_path, dpi=150)
            plt.close(fig)
            paths.append(str(bar_path))

        # График движения баланса
        line_x, line_y, line_title, line_xlabel, line_ylabel = self._line_data(report)
        if line_y:
            fig, ax = plt.subplots(figsize=(9, 5))
            ax.plot(line_x, line_y, marker="o")
            ax.set_title(line_title)
            ax.set_xlabel(line_xlabel)
            ax.set_ylabel(line_ylabel)
            ax.tick_params(axis="x", rotation=20)
            ax.grid(True, alpha=0.3)
            line_path = prefix.with_name(prefix.name + "_balance.png")
            fig.tight_layout()
            fig.savefig(line_path, dpi=150)
            plt.close(fig)
            paths.append(str(line_path))

        return paths

    def _pie_data(self, report):
        report_type = report.get("тип")
        if report_type == "client":
            data = report.get("статистика_операций", {}).get("по_типам", {})
            return list(data.keys()), list(data.values()), "Типы операций клиента"
        if report_type == "bank":
            data = report.get("счета_по_типам", {})
            return list(data.keys()), list(data.values()), "Типы счетов в банке"
        if report_type == "risk":
            data = report.get("сводка", {}).get("по_уровням", {})
            # показываем только уровни, которые реально встретились
            labels = [k for k, v in data.items() if v > 0]
            values = [v for v in data.values() if v > 0]
            return labels, values, "Уровни риска операций"
        return [], [], ""

    def _bar_data(self, report):
        report_type = report.get("тип")
        if report_type == "client":
            # Балансы счетов клиента в RUB
            labels = []
            values = []
            for acc in report.get("счета", []):
                labels.append(acc["номер"][-4:])
                values.append(float(acc["итого_rub"]))
            return labels, values, "Балансы счетов клиента (RUB)", "Счёт", "Сумма, RUB"
        if report_type == "bank":
            # Топ клиентов по балансу
            labels = []
            values = []
            for row in report.get("рейтинг_клиентов", [])[:10]:
                labels.append(row["клиент"].split()[0])
                values.append(float(row["баланс_rub"]))
            return labels, values, "Рейтинг клиентов по балансу (RUB)", "Клиент", "Баланс, RUB"
        if report_type == "risk":
            data = report.get("признаки", {})
            return list(data.keys()), list(data.values()), "Частота признаков риска", "Признак", "Количество"
        return [], [], "", "", ""

    def _line_data(self, report):
        report_type = report.get("тип")
        if report_type == "client":
            points = report.get("динамика_баланса", [])
            x = [p["метка"] for p in points]
            y = [float(p["баланс"]) for p in points]
            return x, y, "Движение баланса клиента (RUB)", "Операция", "Баланс, RUB"
        if report_type == "bank":
            points = report.get("динамика_баланса", [])
            x = [p["метка"] for p in points]
            y = [float(p["баланс"]) for p in points]
            return x, y, "Движение общего баланса (RUB)", "Операция", "Баланс, RUB"
        if report_type == "risk":
            # Для риска покажем накопление подозрительных операций
            points = report.get("динамика_подозрительных", [])
            x = [p["метка"] for p in points]
            y = [p["количество"] for p in points]
            return x, y, "Накопление подозрительных операций", "Проверка", "Количество"
        return [], [], "", "", ""

    # ------------------------------------------------------------------
    # Динамика баланса (для графика линии)
    # ------------------------------------------------------------------
    def build_client_balance_history(self, client_id, start_balance_rub=0):
        """Строит простую историю баланса клиента по операциям.

        Это учебная модель: берём операции клиента в порядке обработки и
        считаем, как менялся общий RUB-баланс после каждой успешной операции.
        """
        client = self.bank.get_client(client_id)
        numbers = set(client.account_numbers())
        balance = money(start_balance_rub)
        points = [{"метка": "старт", "баланс": self._money_to_str(balance)}]

        for index, tx in enumerate(self._transactions_for_client(client), start=1):
            if tx.status != TransactionStatus.COMPLETED:
                continue
            delta = ZERO_MONEY
            # считаем влияние на счета клиента (в RUB)
            if tx.sender in numbers:
                sender = self._safe_get_account(tx.sender)
                if sender is not None:
                    sent = self._to_rub(
                        self._convert_amount(tx.amount, tx.currency, sender.currency),
                        sender.currency,
                    )
                    commission = self._to_rub(getattr(tx, "commission", ZERO_MONEY), sender.currency)
                    delta = money(delta - sent - commission)
            if tx.recipient in numbers:
                recipient = self._safe_get_account(tx.recipient)
                if recipient is not None:
                    received = self._to_rub(
                        self._convert_amount(tx.amount, tx.currency, recipient.currency),
                        recipient.currency,
                    )
                    delta = money(delta + received)
            balance = money(balance + delta)
            points.append({
                "метка": str(index),
                "баланс": self._money_to_str(balance),
                "transaction_id": tx.transaction_id,
            })
        return points

    def build_bank_balance_history(self):
        """Простая динамика общего баланса банка по успешным операциям.

        Для учебного графика считаем эффект успешных операций:
        - депозит увеличивает общий баланс;
        - снятие уменьшает;
        - внешний перевод уменьшает (деньги ушли из банка);
        - внутренний перевод общий баланс не меняет.
        """
        points = [{"метка": "старт", "баланс": "0.00"}]
        total = ZERO_MONEY
        step = 0
        for tx in self.transactions:
            if tx.status != TransactionStatus.COMPLETED:
                continue
            step += 1
            delta = ZERO_MONEY

            if tx.transaction_type.value == "deposit":
                recipient = self._safe_get_account(tx.recipient)
                if recipient is not None:
                    delta = self._to_rub(
                        self._convert_amount(tx.amount, tx.currency, recipient.currency),
                        recipient.currency,
                    )
            elif tx.transaction_type.value == "withdrawal":
                sender = self._safe_get_account(tx.sender)
                if sender is not None:
                    delta = money(ZERO_MONEY - self._to_rub(
                        self._convert_amount(tx.amount, tx.currency, sender.currency),
                        sender.currency,
                    ))
            elif tx.transaction_type.value == "transfer":
                # внутренний перевод баланс банка не меняет; внешний — уменьшает
                sender_internal = self._safe_get_account(tx.sender) is not None
                recipient_internal = self._safe_get_account(tx.recipient) is not None
                if sender_internal and not recipient_internal:
                    sender = self._safe_get_account(tx.sender)
                    amount = self._to_rub(
                        self._convert_amount(tx.amount, tx.currency, sender.currency),
                        sender.currency,
                    )
                    commission = self._to_rub(getattr(tx, "commission", ZERO_MONEY), sender.currency)
                    delta = money(ZERO_MONEY - amount - commission)

            total = money(total + delta)
            points.append({"метка": str(step), "баланс": self._money_to_str(total)})
        return points

    def build_risk_history(self):
        """Накопление подозрительных операций по мере проверок."""
        if self.risk_analyzer is None:
            return []
        points = [{"метка": "старт", "количество": 0}]
        suspicious = 0
        for index, row in enumerate(self.risk_analyzer.all_analyses(), start=1):
            if row.get("уровень") != RiskLevel.LOW.value:
                suspicious += 1
            points.append({"метка": str(index), "количество": suspicious})
        return points

    # ------------------------------------------------------------------
    # Вспомогательные методы
    # ------------------------------------------------------------------
    def _transactions_for_client(self, client):
        numbers = set(client.account_numbers())
        result = []
        for tx in self.transactions:
            if tx.sender in numbers or tx.recipient in numbers:
                result.append(tx)
        return result

    def _transaction_row(self, transaction):
        analysis = None
        if self.risk_analyzer is not None:
            analysis = self.risk_analyzer.get_analysis(transaction.transaction_id)
        return {
            "id": transaction.transaction_id,
            "тип": transaction.transaction_type.value,
            "статус": transaction.status.value,
            "сумма": self._money_to_str(transaction.amount),
            "валюта": transaction.currency.value,
            "отправитель": transaction.sender,
            "получатель": transaction.recipient,
            "комиссия": self._money_to_str(getattr(transaction, "commission", ZERO_MONEY)),
            "время": transaction.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "риск": analysis["уровень"] if analysis else "n/a",
            "причина": transaction.failure_reason,
        }

    def _count_by(self, rows, key):
        result = {}
        for row in rows:
            value = row.get(key, "unknown")
            result[value] = result.get(value, 0) + 1
        return result

    def _convert_amount(self, amount, source, target):
        # используем конвертацию как в проекте
        from .currencies import convert
        return convert(amount, source, target)

    def _to_rub(self, amount, currency):
        from .currencies import to_rub
        return to_rub(amount, currency)

    def _money_to_str(self, value):
        return str(money(value))

    def _now_text(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _safe_get_account(self, account_number):
        if not account_number:
            return None
        try:
            return self.bank.get_account(account_number)
        except Exception:
            return None

    def _json_default(self, value):
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        if hasattr(value, "value"):
            return value.value
        return str(value)
