"""Проверка данных перед записью в SQL-базу."""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{0,20}$")
ORDER_STATUSES = ("новый", "в сборке", "отправлен", "доставлен", "отменён")
REGIONS = (
    "Москва",
    "Санкт-Петербург",
    "Московская область",
    "Краснодарский край",
    "Свердловская область",
    "Республика Татарстан",
    "Новосибирская область",
    "Нижегородская область",
    "Ростовская область",
    "Самарская область",
)


def _text(value: str | None) -> str:
    return (value or "").strip()


def validate_product(form: dict) -> tuple[dict, list[str]]:
    errors: list[str] = []
    name = _text(form.get("name"))
    category = _text(form.get("category"))
    description = _text(form.get("description"))
    price_raw = _text(form.get("price"))
    stock_raw = _text(form.get("stock"))

    if len(name) < 2 or len(name) > 120:
        errors.append("Название товара должно быть от 2 до 120 символов.")
    if len(category) < 2 or len(category) > 80:
        errors.append("Укажите категорию товара.")
    if len(description) > 500:
        errors.append("Описание не должно быть длиннее 500 символов.")

    try:
        price = round(float(price_raw.replace(",", ".")), 2)
        if price <= 0:
            errors.append("Цена должна быть больше нуля.")
    except ValueError:
        price = 0
        errors.append("Цена должна быть числом.")

    try:
        stock = int(stock_raw)
        if stock < 0:
            errors.append("Остаток не может быть отрицательным.")
    except ValueError:
        stock = 0
        errors.append("Остаток должен быть целым числом.")

    data = {
        "name": name,
        "category": category,
        "price": price,
        "stock": stock,
        "description": description,
    }
    return data, errors


def validate_customer(form: dict) -> tuple[dict, list[str]]:
    errors: list[str] = []
    full_name = _text(form.get("full_name"))
    email = _text(form.get("email")).lower()
    phone = _text(form.get("phone"))
    city = _text(form.get("city"))
    region = _text(form.get("region"))

    if len(full_name) < 3 or len(full_name) > 120:
        errors.append("ФИО должно быть от 3 до 120 символов.")
    if not EMAIL_RE.match(email):
        errors.append("Укажите корректный email.")
    if phone and not PHONE_RE.match(phone):
        errors.append("Телефон может содержать только цифры, пробелы и знаки + - ( ).")
    if len(city) < 2 or len(city) > 80:
        errors.append("Укажите город.")
    if region not in REGIONS:
        errors.append("Выберите регион из списка.")

    data = {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "city": city,
        "region": region,
    }
    return data, errors


def validate_order_status(status: str | None) -> tuple[str, list[str]]:
    value = _text(status)
    if value not in ORDER_STATUSES:
        return value, ["Выберите корректный статус заказа."]
    return value, []


def validate_quantity(raw: str | None) -> tuple[int, list[str]]:
    try:
        quantity = int(_text(raw) or "1")
    except ValueError:
        return 0, ["Количество должно быть целым числом."]
    if quantity < 1 or quantity > 99:
        return quantity, ["Количество должно быть от 1 до 99."]
    return quantity, []
