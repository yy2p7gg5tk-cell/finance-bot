"""
Telegram-бот для учёта личных финансов.

Как пользоваться:
  - Просто пишите боту трату в свободной форме: "500 такси" или "кофе 250"
  - /report — отчёт за неделю
  - /month — отчёт за месяц
  - /budget 30000 — установить месячный бюджет
  - /help — список команд

Запуск:
  1. pip install -r requirements.txt
  2. Установите переменную окружения TELEGRAM_BOT_TOKEN (токен от @BotFather)
  3. python bot.py
"""

import logging
import os
from datetime import datetime, timedelta

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import database as db
from categorizer import parse_expense, categorize

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

WELCOME_TEXT = (
    "Привет! Я помогу вести учёт трат без лишней возни.\n\n"
    "Просто напиши мне трату в свободной форме, например:\n"
    "  500 такси\n"
    "  кофе 250\n"
    "  1200 продукты пятерочка\n\n"
    "Я сам определю сумму и категорию.\n\n"
    "Команды:\n"
    "/report — отчёт за неделю\n"
    "/month — отчёт за месяц\n"
    "/budget 30000 — установить месячный бюджет\n"
    "/help — эта справка"
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.ensure_user(user.id, user.username)
    await update.message.reply_text(WELCOME_TEXT)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME_TEXT)


async def handle_expense_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text.strip()

    db.ensure_user(user.id, user.username)

    amount, description = parse_expense(text)

    if amount is None:
        await update.message.reply_text(
            "Не понял сумму 🤔 Попробуй в формате: 500 такси или кофе 250"
        )
        return

    category = categorize(description)
    db.add_expense(user.id, amount, category, description)

    reply = f"Записал: {amount:.0f}₽ — {category}\n({description})"

    budget = db.get_budget(user.id)
    if budget > 0:
        month_total = db.get_month_total(user.id)
        percent = (month_total / budget) * 100
        if percent >= 100:
            reply += f"\n\n⚠️ Бюджет на месяц превышен! Потрачено {month_total:.0f}₽ из {budget:.0f}₽"
        elif percent >= 80:
            reply += f"\n\n⚠️ Уже потрачено {percent:.0f}% месячного бюджета ({month_total:.0f}₽ из {budget:.0f}₽)"

    await update.message.reply_text(reply)


def format_report(totals: list, period_label: str) -> str:
    if not totals:
        return f"За {period_label} трат пока нет."

    total_sum = sum(row["total"] for row in totals)
    lines = [f"📊 Отчёт за {period_label}\n"]
    for row in totals:
        share = (row["total"] / total_sum) * 100 if total_sum else 0
        lines.append(
            f"{row['category']}: {row['total']:.0f}₽ ({share:.0f}%, {row['count']} трат)"
        )
    lines.append(f"\nИтого: {total_sum:.0f}₽")
    return "\n".join(lines)


async def report_week(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    since = datetime.utcnow() - timedelta(days=7)
    totals = db.get_totals_by_category(user_id, since)
    await update.message.reply_text(format_report(totals, "неделю"))


async def report_month(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    since = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    totals = db.get_totals_by_category(user_id, since)
    await update.message.reply_text(format_report(totals, "месяц"))


async def set_budget(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if not context.args:
        current = db.get_budget(user_id)
        text = (
            f"Текущий бюджет: {current:.0f}₽\n\nЧтобы изменить, напиши: /budget 30000"
            if current
            else "Бюджет ещё не установлен.\n\nЧтобы установить, напиши: /budget 30000"
        )
        await update.message.reply_text(text)
        return

    try:
        amount = float(context.args[0].replace(",", "."))
    except ValueError:
        await update.message.reply_text("Укажи число, например: /budget 30000")
        return

    db.set_budget(user_id, amount)
    await update.message.reply_text(f"Готово! Месячный бюджет установлен: {amount:.0f}₽")


def main():
    if not TOKEN:
        raise RuntimeError(
            "Не найден TELEGRAM_BOT_TOKEN. Установи переменную окружения перед запуском."
        )

    db.init_db()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("report", report_week))
    app.add_handler(CommandHandler("month", report_month))
    app.add_handler(CommandHandler("budget", set_budget))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_expense_message))

    logger.info("Бот запущен")
    app.run_polling()


if __name__ == "__main__":
    main()
