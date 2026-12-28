"""JSON-backed order repository."""

import json
from decimal import Decimal
from pathlib import Path

from .models import Order, OrderLine


class OrderRepository:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("[]", encoding="utf-8")

    def _read(self) -> list[dict]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, rows: list[dict]) -> None:
        self.path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    def add(self, order: Order) -> None:
        rows = self._read()
        rows.append(self._to_row(order))
        self._write(rows)

    def list(self) -> list[Order]:
        return [self._from_row(row) for row in self._read()]

    @staticmethod
    def _to_row(order: Order) -> dict:
        return {
            "order_id": order.order_id,
            "customer": order.customer,
            "discount": str(order.discount),
            "tax_rate": str(order.tax_rate),
            "total": str(order.total),
            "status": order.status,
            "idempotency_key": order.idempotency_key,
            "notes": list(order.notes),
            "created_on": order.created_on,
            "lines": [
                {"sku": line.sku, "quantity": line.quantity, "unit_price": str(line.unit_price)}
                for line in order.lines
            ],
        }

    @staticmethod
    def _from_row(row: dict) -> Order:
        return Order(
            order_id=row["order_id"],
            customer=row["customer"],
            discount=Decimal(row["discount"]),
            tax_rate=Decimal(row["tax_rate"]),
            total=Decimal(row["total"]),
            status=row.get("status", "new"),
            idempotency_key=row.get("idempotency_key", ""),
            notes=list(row.get("notes", [])),
            created_on=row.get("created_on", ""),
            lines=[
                OrderLine(item["sku"], int(item["quantity"]), Decimal(item["unit_price"]))
                for item in row.get("lines", [])
            ],
        )
