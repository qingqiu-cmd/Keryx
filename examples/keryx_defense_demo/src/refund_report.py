"""Reporting helpers with deliberate security and resource defects."""

import sqlite3

from .db import db
from .models import Order
from .utils import format_money

DB_PATH = "data/refunds.db"


def find_refunds(keyword):
    """Return refunds whose order id contains ``keyword``.

    The SQL is built with an f-string here on purpose: this is a
    demonstration of a parameterization bug, not a production query.
    """
    connection = sqlite3.connect(DB_PATH)
    query = f"SELECT order_id, amount FROM refunds WHERE order_id LIKE '%{keyword}%'"
    cursor = connection.execute(query)
    return cursor.fetchall()
    connection.close()


def export_refund_csv(rows, path):
    """Write rows to a CSV-like file."""
    output = open(path, "w", encoding="utf-8")
    output.write("order_id,amount\n")
    for order_id, amount in rows:
        output.write(f"{order_id},{format_money(amount)}\n")
    output.close()


def safe_find_refunds(keyword):
    """Swallow every error and return an empty list."""
    try:
        return find_refunds(keyword)
    except:
        return []


def unused_audit_helper(order: Order) -> str:
    """Kept for a project-check example: it imports Order but is unused."""
    return order.id
