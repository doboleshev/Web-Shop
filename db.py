"""Работа с SQLite через явные SQL-запросы."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "shop.db"
SCHEMA_PATH = ROOT / "schema.sql"


class DatabaseError(Exception):
    """Ошибка при работе с базой данных."""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def query_all(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    try:
        with get_connection() as connection:
            return connection.execute(sql, params).fetchall()
    except sqlite3.Error as error:
        raise DatabaseError(f"Не удалось прочитать данные: {error}") from error


def query_one(sql: str, params: tuple = ()) -> sqlite3.Row | None:
    try:
        with get_connection() as connection:
            return connection.execute(sql, params).fetchone()
    except sqlite3.Error as error:
        raise DatabaseError(f"Не удалось прочитать запись: {error}") from error


def execute(sql: str, params: tuple = ()) -> int:
    try:
        with get_connection() as connection:
            cursor = connection.execute(sql, params)
            connection.commit()
            return cursor.lastrowid
    except sqlite3.IntegrityError as error:
        raise DatabaseError(f"Нарушено ограничение базы данных: {error}") from error
    except sqlite3.Error as error:
        raise DatabaseError(f"Не удалось сохранить данные: {error}") from error


def init_db() -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    try:
        with get_connection() as connection:
            connection.executescript(schema)
            connection.commit()
    except sqlite3.Error as error:
        raise DatabaseError(f"Не удалось создать таблицы: {error}") from error
    seed_if_empty()


def seed_if_empty() -> None:
    products_count = query_one("SELECT COUNT(*) AS cnt FROM products")
    if products_count and products_count["cnt"] > 0:
        return

    products = [
        ("Крем для лица", "Красота и здоровье", 1290.00, 24, "Увлажняющий крем на каждый день."),
        ("Беспроводные наушники", "Электроника", 4590.00, 15, "Лёгкие наушники с шумоподавлением."),
        ("Набор постельного белья", "Постель, стол, ванная", 3490.00, 18, "Сатин, евроразмер."),
        ("Коврик для йоги", "Спорт и отдых", 1890.00, 30, "Нескользящий коврик 183 см."),
        ("Клавиатура", "Компьютерные аксессуары", 2790.00, 12, "Тихая мембранная клавиатура."),
        ("Настольная лампа", "Мебель и декор", 2190.00, 20, "Тёплый свет для рабочего стола."),
    ]
    for name, category, price, stock, description in products:
        execute(
            """
            INSERT INTO products (name, category, price, stock, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, category, price, stock, description, now()),
        )

    customers = [
        ("Анна Смирнова", "anna.smirnova@mail.ru", "+7 916 111-22-33", "Москва", "Москва"),
        ("Иван Петров", "ivan.petrov@mail.ru", "+7 921 444-55-66", "Санкт-Петербург", "Санкт-Петербург"),
        ("Мария Кузнецова", "maria.kuznetsova@mail.ru", "+7 903 777-88-99", "Казань", "Республика Татарстан"),
    ]
    for full_name, email, phone, city, region in customers:
        execute(
            """
            INSERT INTO customers (full_name, email, phone, city, region, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (full_name, email, phone, city, region, now()),
        )
