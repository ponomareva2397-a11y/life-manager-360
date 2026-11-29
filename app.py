
import asyncio
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape

import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram.client.default import DefaultBotProperties
from apscheduler.schedulers.asyncio import AsyncIOScheduler


# =========================================================
# 1. CONFIGURATION
# =========================================================

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("ALLOWED_USER_ID", "0"))
TIMEZONE = ZoneInfo("Europe/Moscow")
DB_PATH = os.getenv("DATABASE_PATH", "life_manager.db")

if not BOT_TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")

if OWNER_ID == 0:
    logging.warning("ALLOWED_USER_ID не задан. Бот будет показывать ID через /id.")

logging.basicConfig(level=logging.INFO)

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode="HTML")
)

dp = Dispatcher()
scheduler = AsyncIOScheduler(timezone=TIMEZONE)

# Временное состояние диалога пользователя
pending = {}


def now():
    return datetime.now(TIMEZONE)


def is_owner(user_id):
    return OWNER_ID != 0 and user_id == OWNER_ID


# =========================================================
# 2. DATABASE
# =========================================================

async def db_execute(query, params=()):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(query, params)
        await db.commit()
        return cursor.lastrowid


async def db_fetchall(query, params=()):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(query, params)
        return await cursor.fetchall()


async def db_fetchone(query, params=()):
    rows = await db_fetchall(query, params)
    return rows[0] if rows else None


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            due_date TEXT,
            priority TEXT DEFAULT 'normal',
            status TEXT DEFAULT 'active',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT,
            description TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS habit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            habit_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            log_date TEXT NOT NULL,
            UNIQUE(habit_id, log_date)
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            progress INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS health_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS life_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            user_id INTEGER NOT NULL,
            setting_key TEXT NOT NULL,
            setting_value TEXT,
            PRIMARY KEY(user_id, setting_key)
        )
        """)

        await db.commit()


# =========================================================
# 3. KEYBOARDS
# =========================================================

def button(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            button("📅 Планирование", "planning"),
            button("💰 Финансы", "finance")
        ],
        [
            button("❤️ Здоровье", "health"),
            button("🔥 Привычки", "habits")
        ],
        [
            button("🎯 Цели", "goals"),
            button("🌿 Моя жизнь", "my_life")
        ],
        [
            button("📊 Аналитика", "analytics"),
            button("⚙️ Настройки", "settings")
        ]
    ])


def back_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("⬅️ Главное меню", "main_menu")]
    ])


def planning_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("➕ Добавить задачу", "add_task")],
        [button("📋 Мои задачи", "list_tasks")],
        [button("⬅️ Главное меню", "main_menu")]
    ])


def finance_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            button("➖ Расход", "add_expense"),
            button("➕ Доход", "add_income")
        ],
        [button("📊 Мои финансы", "finance_stats")],
        [button("⬅️ Главное меню", "main_menu")]
    ])


def health_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("📝 Добавить запись", "add_health")],
        [button("📖 История записей", "health_history")],
        [button("⬅️ Главное меню", "main_menu")]
    ])


def habits_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("➕ Добавить привычку", "add_habit")],
        [button("☑️ Отметить выполнение", "habit_list")],
        [button("📊 Мои привычки", "habit_stats")],
        [button("⬅️ Главное меню", "main_menu")]
    ])


def goals_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("➕ Добавить цель", "add_goal")],
        [button("📋 Мои цели", "list_goals")],
        [button("⬅️ Главное меню", "main_menu")]
    ])


def life_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("📚 Книги", "books")],
        [button("🎓 Обучение", "learning")],
        [button("🎨 Хобби и проекты", "hobbies")],
        [button("🎬 Фильмы и сериалы", "movies")],
        [button("✈️ Путешествия и места", "travel")],
        [button("📝 Идеи и заметки", "add_note")],
        [button("⬅️ Главное меню", "main_menu")]
    ])


# =========================================================
# 4. START AND ACCESS
# =========================================================

@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(
        "Твой Telegram ID:\n"
        f"<code>{message.from_user.id}</code>\n\n"
        "Этот номер понадобится для настройки личного доступа."
    )


@dp.message(Command("start"))
async def start(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer(
            "🔐 <b>Life Manager 360</b>\n\n"
            "Бот ещё не подключён к твоему аккаунту.\n"
            "Выполни команду /id и используй свой ID "
            "в настройках запуска."
        )
        return

    await message.answer(
        "🌿 <b>Добро пожаловать в Life Manager 360!</b>\n\n"
        "Твой персональный менеджер жизни готов.\n"
        f"Часовой пояс: <b>Europe/Moscow</b>\n\n"
        "Выбери нужный раздел:",
        reply_markup=main_keyboard()
    )


@dp.message(Command("menu"))
async def menu(message: Message):
    if not is_owner(message.from_user.id):
        return

    await message.answer(
        "🌿 <b>Life Manager 360</b>\nВыбери раздел:",
        reply_markup=main_keyboard()
    )


# =========================================================
# 5. ADDING INFORMATION
# =========================================================

@dp.message(F.text)
async def receive_text(message: Message):
    user_id = message.from_user.id

    if not is_owner(user_id):
        return

    action = pending.get(user_id)

    if not action:
        await message.answer(
            "Я пока не понял команду. Используй кнопки меню или /menu."
        )
        return

    value = message.text.strip()

    if not value:
        await message.answer("Запись не может быть пустой. Попробуй ещё раз.")
        return

    if action == "task":
        await db_execute(
            "INSERT INTO tasks (user_id, title) VALUES (?, ?)",
            (user_id, value)
        )
        response = f"✅ Задача добавлена:\n<b>{escape(value)}</b>"

    elif action in ("expense", "income"):
        parts = value.split(maxsplit=1)

        try:
            amount = float(parts[0].replace(",", "."))
            if amount <= 0:
                raise ValueError()
        except ValueError:
            await message.answer(
                "Укажи сумму в начале сообщения.\n"
                "Например: <code>750 продукты</code>"
            )
            return

        description = parts[1] if len(parts) > 1 else "Без категории"
        kind = "expense" if action == "expense" else "income"

        await db_execute(
            """INSERT INTO transactions
            (user_id, kind, amount, category, description)
            VALUES (?, ?, ?, ?, ?)""",
            (user_id, kind, amount, description, description)
        )

        label = "Расход" if kind == "expense" else "Доход"
        response = (
            f"✅ {label} записан: <b>{amount:,.2f} ₽</b>\n"
            f"Категория: {escape(description)}"
        )

    elif action == "health":
        await db_execute(
            """INSERT INTO health_logs
            (user_id, category, description)
            VALUES (?, ?, ?)""",
            (user_id, "Общее самочувствие", value)
        )
        response = f"❤️ Запись о здоровье сохранена:\n{escape(value)}"

    elif action == "habit":
        await db_execute(
            "INSERT INTO habits (user_id, title) VALUES (?, ?)",
            (user_id, value)
        )
        response = f"🔥 Привычка добавлена:\n<b>{escape(value)}</b>"

    elif action == "goal":
        await db_execute(
            "INSERT INTO goals (user_id, title) VALUES (?, ?)",
            (user_id, value)
        )
        response = f"🎯 Цель добавлена:\n<b>{escape(value)}</b>"

    elif action.startswith("note:"):
        category = action.split(":", 1)[1]
        await db_execute(
            """INSERT INTO life_notes
            (user_id, category, title)
            VALUES (?, ?, ?)""",
            (user_id, category, value)
        )
        response = f"📝 Сохранено в разделе «{escape(category)}»:\n{escape(value)}"

    else:
        response = "Неизвестная операция."

    pending.pop(user_id, None)

    await message.answer(
        response,
        reply_markup=back_keyboard()
    )


# =========================================================
# 6. CALLBACKS AND MODULES
# =========================================================

@dp.callback_query()
async def handle_buttons(callback: CallbackQuery):
    user_id = callback.from_user.id

    if not is_owner(user_id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    data = callback.data

    if data == "main_menu":
        await callback.message.edit_text(
            "🌿 <b>Life Manager 360</b>\nВыбери раздел:",
            reply_markup=main_keyboard()
        )

    elif data == "planning":
        await callback.message.edit_text(
            "📅 <b>ПЛАНИРОВАНИЕ</b>\n\n"
            "Управление задачами и делами.",
            reply_markup=planning_keyboard()
        )

    elif data == "finance":
        await callback.message.edit_text(
            "💰 <b>ФИНАНСЫ</b>\n\n"
            "Доходы, расходы и финансовая статистика.",
            reply_markup=finance_keyboard()
        )

    elif data == "health":
        await callback.message.edit_text(
            "❤️ <b>ЗДОРОВЬЕ</b>\n\n"
            "Личный дневник самочувствия.",
            reply_markup=health_keyboard()
        )

    elif data == "habits":
        await callback.message.edit_text(
            "🔥 <b>ПРИВЫЧКИ</b>\n\n"
            "Формирование привычек и контроль выполнения.",
            reply_markup=habits_keyboard()
        )

    elif data == "goals":
        await callback.message.edit_text(
            "🎯 <b>ЦЕЛИ</b>\n\n"
            "Твои планы и достижения.",
            reply_markup=goals_keyboard()
        )

    elif data == "my_life":
        await callback.message.edit_text(
            "🌿 <b>МОЯ ЖИЗНЬ</b>\n\n"
            "Развитие, творчество, путешествия и отдых.",
            reply_markup=life_keyboard()
        )

    elif data == "analytics":
        await show_analytics(callback)

    elif data == "settings":
        await callback.message.edit_text(
            "⚙️ <b>НАСТРОЙКИ</b>\n\n"
            "Часовой пояс: Europe/Moscow\n"
            "Уведомления: максимальный контроль\n"
            "Еженедельный отчёт: подробный\n"
            "Главная панель: все разделы\n\n"
            "Другие настройки добавим в следующих версиях.",
            reply_markup=back_keyboard()
        )

    # Создание записей

    elif data in ("add_task", "add_expense", "add_income",
                  "add_health", "add_habit", "add_goal"):

        prompts = {
            "add_task": ("task", "Напиши название задачи:"),
            "add_expense": ("expense", "Напиши сумму и категорию расхода.\nПример: <code>750 продукты</code>"),
            "add_income": ("income", "Напиши сумму и источник дохода.\nПример: <code>50000 зарплата</code>"),
            "add_health": ("health", "Опиши своё самочувствие или событие:"),
            "add_habit": ("habit", "Напиши название привычки:"),
            "add_goal": ("goal", "Напиши свою цель:")
        }

        action, prompt = prompts[data]
        pending[user_id] = action

        await callback.message.answer(
            prompt,
            reply_markup=back_keyboard()
        )

    elif data == "list_tasks":
        rows = await db_fetchall(
            """SELECT id, title, status FROM tasks
            WHERE user_id = ? ORDER BY id DESC LIMIT 30""",
            (user_id,)
        )

        if not rows:
            text = "📋 У тебя пока нет задач."
        else:
            text = "📋 <b>ТВОИ ЗАДАЧИ</b>\n\n"
            for row in rows:
                mark = "✅" if row["status"] == "done" else "▫️"
                text += f"{mark} {escape(row['title'])}\n"

        await callback.message.edit_text(text, reply_markup=back_keyboard())

    elif data == "finance_stats":
        await show_finances(callback)

    elif data == "health_history":
        rows = await db_fetchall(
            """SELECT description, created_at FROM health_logs
            WHERE user_id = ? ORDER BY id DESC LIMIT 10""",
            (user_id,)
        )

        text = "❤️ <b>ПОСЛЕДНИЕ ЗАПИСИ</b>\n\n"
        if not rows:
            text += "Записей пока нет."
        else:
            for row in rows:
                text += f"• {escape(row['description'])}\n"

        await callback.message.edit_text(text, reply_markup=back_keyboard())

    elif data == "habit_list":
        rows = await db_fetchall(
            """SELECT id, title FROM habits
            WHERE user_id = ? AND active = 1 ORDER BY id DESC""",
            (user_id,)
        )

        if not rows:
            await callback.message.edit_text(
                "Привычек пока нет.",
                reply_markup=back_keyboard()
            )
        else:
            buttons = [
                [button("☑️ " + row["title"][:35], f"habit_done:{row['id']}")]
                for row in rows
            ]
            buttons.append([button("⬅️ Главное меню", "main_menu")])

            await callback.message.edit_text(
                "Выбери привычку, которую выполнила сегодня:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
            )

    elif data.startswith("habit_done:"):
        habit_id = int(data.split(":")[1])

        habit = await db_fetchone(
            "SELECT id, title FROM habits WHERE id = ? AND user_id = ?",
            (habit_id, user_id)
        )

        if habit:
            try:
                await db_execute(
                    """INSERT INTO habit_logs (habit_id, user_id, log_date)
                    VALUES (?, ?, ?)""",
                    (habit_id, user_id, now().date().isoformat())
                )
                await callback.answer("Привычка отмечена!")
            except Exception:
                await callback.answer("Уже отмечено сегодня.")

        await callback.message.answer(
            "🔥 Отметка сохранена.",
            reply_markup=back_keyboard()
        )

    elif data == "habit_stats":
        total = await db_fetchone(
            "SELECT COUNT(*) AS n FROM habits WHERE user_id = ? AND active = 1",
            (user_id,)
        )
        done = await db_fetchone(
            """SELECT COUNT(*) AS n FROM habit_logs
            WHERE user_id = ? AND log_date = ?""",
            (user_id, now().date().isoformat())
        )

        await callback.message.edit_text(
            "🔥 <b>ПРИВЫЧКИ</b>\n\n"
            f"Активных привычек: {total['n']}\n"
            f"Выполнено сегодня: {done['n']}",
            reply_markup=back_keyboard()
        )

    elif data == "list_goals":
        rows = await db_fetchall(
            "SELECT title, progress FROM goals WHERE user_id = ? ORDER BY id DESC",
            (user_id,)
        )

        text = "🎯 <b>МОИ ЦЕЛИ</b>\n\n"
        if not rows:
            text += "Целей пока нет."
        else:
            for row in rows:
                text += f"• {escape(row['title'])} — {row['progress']}%\n"

        await callback.message.edit_text(text, reply_markup=back_keyboard())

    elif data in ("books", "learning", "hobbies", "movies", "travel", "add_note"):
        categories = {
            "books": "Книги",
            "learning": "Обучение",
            "hobbies": "Хобби и проекты",
            "movies": "Фильмы и сериалы",
            "travel": "Путешествия и места",
            "add_note": "Идеи и заметки"
        }

        category = categories[data]
        pending[user_id] = "note:" + category

        await callback.message.answer(
            f"🌿 Напиши, что добавить в раздел «{category}»:",
            reply_markup=back_keyboard()
        )

    await callback.answer()


# =========================================================
# 7. ANALYTICS
# =========================================================

async def show_analytics(callback):
    user_id = callback.from_user.id

    tasks = await db_fetchone(
        "SELECT COUNT(*) AS n FROM tasks WHERE user_id = ?",
        (user_id,)
    )

    done_tasks = await db_fetchone(
        "SELECT COUNT(*) AS n FROM tasks WHERE user_id = ? AND status = 'done'",
        (user_id,)
    )

    expenses = await db_fetchone(
        """SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions
        WHERE user_id = ? AND kind = 'expense'
        AND date(created_at) = date('now')""",
        (user_id,)
    )

    income = await db_fetchone(
        """SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions
        WHERE user_id = ? AND kind = 'income'
        AND date(created_at) = date('now')""",
        (user_id,)
    )

    habits = await db_fetchone(
        "SELECT COUNT(*) AS n FROM habits WHERE user_id = ? AND active = 1",
        (user_id,)
    )

    text = (
        "📊 <b>АНАЛИТИКА</b>\n\n"
        f"Всего задач: {tasks['n']}\n"
        f"Выполнено задач: {done_tasks['n']}\n\n"
        f"Расходы сегодня: {expenses['total']:.2f} ₽\n"
        f"Доходы сегодня: {income['total']:.2f} ₽\n\n"
        f"Активных привычек: {habits['n']}\n\n"
        "Это начальная статистика. Подробные отчёты по всем сферам "
        "будут добавлены в следующих версиях."
    )

    await callback.message.edit_text(text, reply_markup=back_keyboard())


async def show_finances(callback):
    user_id = callback.from_user.id

    income = await db_fetchone(
        """SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions WHERE user_id = ? AND kind = 'income'""",
        (user_id,)
    )

    expense = await db_fetchone(
        """SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions WHERE user_id = ? AND kind = 'expense'""",
        (user_id,)
    )

    balance = income["total"] - expense["total"]

    await callback.message.edit_text(
        "💰 <b>ФИНАНСЫ</b>\n\n"
        f"Доходы: {income['total']:.2f} ₽\n"
        f"Расходы: {expense['total']:.2f} ₽\n"
        f"Разница: {balance:.2f} ₽\n\n"
        "Пока учитываются только внесённые доходы и расходы.",
        reply_markup=back_keyboard()
    )


# =========================================================
# 8. AUTOMATIC REPORTS AND REMINDERS
# =========================================================

async def daily_report():
    if OWNER_ID == 0:
        return

    tasks = await db_fetchone(
        "SELECT COUNT(*) AS n FROM tasks WHERE user_id = ? AND status = 'active'",
        (OWNER_ID,)
    )

    done = await db_fetchone(
        "SELECT COUNT(*) AS n FROM tasks WHERE user_id = ? AND status = 'done'",
        (OWNER_ID,)
    )

    await bot.send_message(
        OWNER_ID,
        "🌙 <b>ВЕЧЕРНИЙ ОТЧЁТ</b>\n\n"
        f"Активных задач: {tasks['n']}\n"
        f"Выполнено задач: {done['n']}\n\n"
        "Не забудь проверить свои планы на завтра!"
    )


async def overdue_reminder():
    if OWNER_ID == 0:
        return

    today = now().date().isoformat()

    rows = await db_fetchall(
        """SELECT title FROM tasks
        WHERE user_id = ? AND status = 'active'
        AND due_date IS NOT NULL AND due_date < ?""",
        (OWNER_ID, today)
    )

    if rows:
        text = "⚠️ <b>ПРОСРОЧЕННЫЕ ЗАДАЧИ</b>\n\n"
        for row in rows[:10]:
            text += f"• {escape(row['title'])}\n"

        text += "\nПроверь сроки и перенеси задачи, если необходимо."

        await bot.send_message(OWNER_ID, text)


# =========================================================
# 9. RUN
# =========================================================

async def main():
    await init_db()

    scheduler.add_job(
        daily_report,
        trigger="cron",
        hour=20,
        minute=30,
        id="daily_report",
        replace_existing=True
    )

    scheduler.add_job(
        overdue_reminder,
        trigger="interval",
        minutes=60,
        id="overdue_reminder",
        replace_existing=True
    )

    scheduler.start()

    logging.info("Life Manager 360 запущен")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
