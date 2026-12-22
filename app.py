"""Веб-приложение интернет-магазина на Flask и SQLite."""

from __future__ import annotations

import sqlite3

from flask import Flask, flash, redirect, render_template, request, session, url_for

from db import DatabaseError, execute, init_db, now, query_all, query_one
from validators import (
    ORDER_STATUSES,
    REGIONS,
    validate_customer,
    validate_order_status,
    validate_product,
    validate_quantity,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = "web-shop-prototype-key"


def cart_items() -> list[dict]:
    cart = session.get("cart", {})
    items = []
    for product_id, quantity in cart.items():
        product = query_one("SELECT * FROM products WHERE id = ?", (int(product_id),))
        if product is None:
            continue
        items.append(
            {
                "product": product,
                "quantity": quantity,
                "line_total": round(product["price"] * quantity, 2),
            }
        )
    return items


def cart_total(items: list[dict]) -> float:
    return round(sum(item["line_total"] for item in items), 2)


@app.context_processor
def inject_globals():
    items = cart_items()
    return {
        "cart_count": sum(item["quantity"] for item in items),
        "regions": REGIONS,
        "order_statuses": ORDER_STATUSES,
    }


@app.errorhandler(DatabaseError)
def handle_database_error(error: DatabaseError):
    return render_template("error.html", message=str(error)), 500


@app.errorhandler(404)
def handle_not_found(_error):
    return render_template("error.html", message="Страница или запись не найдены."), 404


@app.route("/")
def catalog():
    products = query_all("SELECT * FROM products ORDER BY name")
    return render_template("catalog.html", products=products)


@app.route("/cart")
def cart():
    items = cart_items()
    customers = query_all("SELECT id, full_name, email FROM customers ORDER BY full_name")
    return render_template("cart.html", items=items, total=cart_total(items), customers=customers)


@app.route("/cart/add/<int:product_id>", methods=["POST"])
def cart_add(product_id: int):
    product = query_one("SELECT * FROM products WHERE id = ?", (product_id,))
    if product is None:
        flash("Товар не найден.", "error")
        return redirect(url_for("catalog"))

    quantity, errors = validate_quantity(request.form.get("quantity"))
    if errors:
        flash(errors[0], "error")
        return redirect(url_for("catalog"))
    if quantity > product["stock"]:
        flash("Нельзя добавить больше, чем есть на складе.", "error")
        return redirect(url_for("catalog"))

    cart = session.get("cart", {})
    new_quantity = cart.get(str(product_id), 0) + quantity
    if new_quantity > product["stock"]:
        flash("В корзине уже максимальное доступное количество.", "error")
        return redirect(url_for("catalog"))

    cart[str(product_id)] = new_quantity
    session["cart"] = cart
    flash(f"Товар «{product['name']}» добавлен в корзину.", "success")
    return redirect(url_for("catalog"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
def cart_remove(product_id: int):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart
    flash("Товар удалён из корзины.", "success")
    return redirect(url_for("cart"))


@app.route("/cart/checkout", methods=["POST"])
def cart_checkout():
    items = cart_items()
    if not items:
        flash("Корзина пуста.", "error")
        return redirect(url_for("cart"))

    try:
        customer_id = int(request.form.get("customer_id", "0"))
    except ValueError:
        customer_id = 0

    customer = query_one("SELECT * FROM customers WHERE id = ?", (customer_id,))
    if customer is None:
        flash("Выберите покупателя для оформления заказа.", "error")
        return redirect(url_for("cart"))

    connection = None
    try:
        connection = sqlite3.connect("data/shop.db")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.execute("BEGIN")

        total = 0.0
        prepared_items = []
        for item in items:
            product = connection.execute(
                "SELECT * FROM products WHERE id = ?",
                (item["product"]["id"],),
            ).fetchone()
            if product is None:
                raise DatabaseError("Один из товаров больше не существует.")
            if item["quantity"] > product["stock"]:
                raise DatabaseError(f"Недостаточно товара «{product['name']}» на складе.")
            line_total = round(product["price"] * item["quantity"], 2)
            total += line_total
            prepared_items.append((product, item["quantity"]))

        cursor = connection.execute(
            """
            INSERT INTO orders (customer_id, status, total, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (customer_id, "новый", round(total, 2), now()),
        )
        order_id = cursor.lastrowid

        for product, quantity in prepared_items:
            connection.execute(
                """
                INSERT INTO order_items (order_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, product["id"], quantity, product["price"]),
            )
            connection.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ?",
                (quantity, product["id"]),
            )

        connection.commit()
    except DatabaseError as error:
        if connection is not None:
            connection.rollback()
        flash(str(error), "error")
        return redirect(url_for("cart"))
    except sqlite3.Error as error:
        if connection is not None:
            connection.rollback()
        flash(f"Не удалось оформить заказ: {error}", "error")
        return redirect(url_for("cart"))
    finally:
        if connection is not None:
            connection.close()

    session["cart"] = {}
    flash(f"Заказ №{order_id} оформлен.", "success")
    return redirect(url_for("order_detail", order_id=order_id))


@app.route("/products")
def products():
    rows = query_all("SELECT * FROM products ORDER BY id DESC")
    return render_template("products.html", products=rows)


@app.route("/products/new", methods=["GET", "POST"])
def product_create():
    if request.method == "POST":
        data, errors = validate_product(request.form)
        if errors:
            return render_template("product_form.html", product=data, errors=errors, title="Новый товар")
        execute(
            """
            INSERT INTO products (name, category, price, stock, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (data["name"], data["category"], data["price"], data["stock"], data["description"], now()),
        )
        flash("Товар создан.", "success")
        return redirect(url_for("products"))
    return render_template("product_form.html", product={}, errors=[], title="Новый товар")


@app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
def product_edit(product_id: int):
    product = query_one("SELECT * FROM products WHERE id = ?", (product_id,))
    if product is None:
        flash("Товар не найден.", "error")
        return redirect(url_for("products"))

    if request.method == "POST":
        data, errors = validate_product(request.form)
        if errors:
            data["id"] = product_id
            return render_template("product_form.html", product=data, errors=errors, title="Редактирование товара")
        execute(
            """
            UPDATE products
            SET name = ?, category = ?, price = ?, stock = ?, description = ?
            WHERE id = ?
            """,
            (data["name"], data["category"], data["price"], data["stock"], data["description"], product_id),
        )
        flash("Товар обновлён.", "success")
        return redirect(url_for("products"))

    return render_template("product_form.html", product=product, errors=[], title="Редактирование товара")


@app.route("/products/<int:product_id>/delete", methods=["POST"])
def product_delete(product_id: int):
    used = query_one("SELECT COUNT(*) AS cnt FROM order_items WHERE product_id = ?", (product_id,))
    if used and used["cnt"] > 0:
        flash("Нельзя удалить товар, который уже есть в заказах.", "error")
        return redirect(url_for("products"))
    execute("DELETE FROM products WHERE id = ?", (product_id,))
    flash("Товар удалён.", "success")
    return redirect(url_for("products"))


@app.route("/customers")
def customers():
    rows = query_all("SELECT * FROM customers ORDER BY id DESC")
    return render_template("customers.html", customers=rows)


@app.route("/customers/new", methods=["GET", "POST"])
def customer_create():
    if request.method == "POST":
        data, errors = validate_customer(request.form)
        if errors:
            return render_template("customer_form.html", customer=data, errors=errors, title="Новый покупатель")
        try:
            execute(
                """
                INSERT INTO customers (full_name, email, phone, city, region, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (data["full_name"], data["email"], data["phone"], data["city"], data["region"], now()),
            )
        except DatabaseError as error:
            errors = ["Покупатель с таким email уже есть."] if "UNIQUE" in str(error).upper() else [str(error)]
            return render_template("customer_form.html", customer=data, errors=errors, title="Новый покупатель")
        flash("Покупатель создан.", "success")
        return redirect(url_for("customers"))
    return render_template("customer_form.html", customer={}, errors=[], title="Новый покупатель")


@app.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
def customer_edit(customer_id: int):
    customer = query_one("SELECT * FROM customers WHERE id = ?", (customer_id,))
    if customer is None:
        flash("Покупатель не найден.", "error")
        return redirect(url_for("customers"))

    if request.method == "POST":
        data, errors = validate_customer(request.form)
        if errors:
            data["id"] = customer_id
            return render_template("customer_form.html", customer=data, errors=errors, title="Редактирование покупателя")
        try:
            execute(
                """
                UPDATE customers
                SET full_name = ?, email = ?, phone = ?, city = ?, region = ?
                WHERE id = ?
                """,
                (data["full_name"], data["email"], data["phone"], data["city"], data["region"], customer_id),
            )
        except DatabaseError as error:
            errors = ["Покупатель с таким email уже есть."] if "UNIQUE" in str(error).upper() else [str(error)]
            data["id"] = customer_id
            return render_template("customer_form.html", customer=data, errors=errors, title="Редактирование покупателя")
        flash("Покупатель обновлён.", "success")
        return redirect(url_for("customers"))

    return render_template("customer_form.html", customer=customer, errors=[], title="Редактирование покупателя")


@app.route("/customers/<int:customer_id>/delete", methods=["POST"])
def customer_delete(customer_id: int):
    used = query_one("SELECT COUNT(*) AS cnt FROM orders WHERE customer_id = ?", (customer_id,))
    if used and used["cnt"] > 0:
        flash("Нельзя удалить покупателя, у которого есть заказы.", "error")
        return redirect(url_for("customers"))
    execute("DELETE FROM customers WHERE id = ?", (customer_id,))
    flash("Покупатель удалён.", "success")
    return redirect(url_for("customers"))


@app.route("/orders")
def orders():
    rows = query_all(
        """
        SELECT orders.*, customers.full_name
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        ORDER BY orders.id DESC
        """
    )
    return render_template("orders.html", orders=rows)


@app.route("/orders/<int:order_id>")
def order_detail(order_id: int):
    order = query_one(
        """
        SELECT orders.*, customers.full_name, customers.email, customers.city, customers.region
        FROM orders
        JOIN customers ON customers.id = orders.customer_id
        WHERE orders.id = ?
        """,
        (order_id,),
    )
    if order is None:
        flash("Заказ не найден.", "error")
        return redirect(url_for("orders"))
    items = query_all(
        """
        SELECT order_items.*, products.name
        FROM order_items
        JOIN products ON products.id = order_items.product_id
        WHERE order_items.order_id = ?
        """,
        (order_id,),
    )
    return render_template("order_detail.html", order=order, items=items)


@app.route("/orders/<int:order_id>/status", methods=["POST"])
def order_update_status(order_id: int):
    order = query_one("SELECT * FROM orders WHERE id = ?", (order_id,))
    if order is None:
        flash("Заказ не найден.", "error")
        return redirect(url_for("orders"))

    status, errors = validate_order_status(request.form.get("status"))
    if errors:
        flash(errors[0], "error")
        return redirect(url_for("order_detail", order_id=order_id))

    execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    flash("Статус заказа обновлён.", "success")
    return redirect(url_for("order_detail", order_id=order_id))


@app.route("/orders/<int:order_id>/delete", methods=["POST"])
def order_delete(order_id: int):
    order = query_one("SELECT * FROM orders WHERE id = ?", (order_id,))
    if order is None:
        flash("Заказ не найден.", "error")
        return redirect(url_for("orders"))

    connection = None
    try:
        connection = sqlite3.connect("data/shop.db")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.execute("BEGIN")
        items = connection.execute(
            "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        if order["status"] != "отменён":
            for item in items:
                connection.execute(
                    "UPDATE products SET stock = stock + ? WHERE id = ?",
                    (item["quantity"], item["product_id"]),
                )
        connection.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
        connection.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        connection.commit()
    except sqlite3.Error as error:
        if connection is not None:
            connection.rollback()
        flash(f"Не удалось удалить заказ: {error}", "error")
        return redirect(url_for("orders"))
    finally:
        if connection is not None:
            connection.close()

    flash("Заказ удалён, остатки возвращены на склад.", "success")
    return redirect(url_for("orders"))


init_db()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
