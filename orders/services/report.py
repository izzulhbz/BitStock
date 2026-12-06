"""F8 Orders dashboard and reports."""
import csv
import io
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from common.errors import DomainError, NotFound

from ..enums import OrderStatus, ParcelStatus, ReturnStage
from ..repositories import OrderRepository, ReturnRepository

REPORTS = ("orders_by_status", "late_orders", "courier_performance", "returns_summary")
RETURN_REPORTS = ("returns_summary",)  # Customer Service Staff may see these (FR-OD-05)


def _day_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    tz = timezone.get_current_timezone()
    return datetime.combine(start, time.min, tz), datetime.combine(end + timedelta(days=1), time.min, tz)


class OrderReportService:
    def __init__(self, orders: OrderRepository, returns: ReturnRepository) -> None:
        self._orders = orders
        self._returns = returns

    def dashboard(self, today: date | None = None) -> dict:
        """FR-OD-01."""
        today = today or timezone.localdate()
        placed = self._orders.paid_between(*_day_bounds(today, today))
        by_status = self._orders.count_by_status()
        return {
            "today": today,
            "orders_today": len(placed),
            "revenue_today": sum((o.payment.amount for o in placed if hasattr(o, "payment")), Decimal("0.00")),
            "waiting": {
                "to_pick": len(self._orders.pick_queue()),
                "picking": by_status.get(OrderStatus.PICKING, 0),
                "packed_to_book": self._orders.count_parcels(ParcelStatus.PACKED),
                "booked_awaiting_collection": self._orders.count_parcels(ParcelStatus.BOOKED),
            },
            "orders_by_status": by_status,
            "late_orders": self.late_orders(today),
            "returns": self.returns_summary(),
        }

    def late_orders(self, today: date | None = None) -> list[dict]:
        today = today or timezone.localdate()
        return [
            {"order_no": o.order_no, "customer_id": o.customer.customer_id, "status": o.status,
             "delivery_method": o.delivery_method, "promised_date": o.promised_date(),
             "days_late": (today - o.promised_date()).days}
            for o in self._orders.open_orders()
            if o.is_late(today)
        ]

    def orders_by_status(self) -> list[dict]:
        return [{"status": s, "orders": n} for s, n in sorted(self._orders.count_by_status().items())]

    def courier_performance(self, start: date, end: date) -> list[dict]:
        """FR-OD-02: parcels shipped, on-time rate and failed deliveries per courier."""
        if start > end:
            raise DomainError("start must be on or before end.", field="start")
        rows: dict[str, Counter] = defaultdict(Counter)
        for parcel in self._orders.parcels_despatched_between(*_day_bounds(start, end)):
            row = rows[parcel.courier_code]
            row["shipped"] += 1
            if parcel.status == ParcelStatus.FAILED:
                row["failed"] += 1
            if parcel.delivered_at:
                row["delivered"] += 1
                promised = parcel.order.promised_date()
                if promised is None or timezone.localtime(parcel.delivered_at).date() <= promised:
                    row["on_time"] += 1
        return [
            {"courier": code, "shipped": r["shipped"], "delivered": r["delivered"], "on_time": r["on_time"],
             "on_time_rate": round(r["on_time"] / r["delivered"], 3) if r["delivered"] else None,
             "failed": r["failed"]}
            for code, r in sorted(rows.items())
        ]

    def returns_summary(self) -> dict:
        """FR-OD-03."""
        lines = self._returns.lines()
        refunds = self._returns.issued_refunds()
        open_lines = [line for line in lines if line.stage != ReturnStage.CLOSED]
        days = [
            (r.issued_at - r.return_line.received_at).total_seconds() / 86400
            for r in refunds
            if r.return_line is not None and r.return_line.received_at and r.issued_at
        ]
        return {
            "open_by_stage": dict(Counter(line.stage for line in open_lines)),
            "by_reason": dict(Counter(line.reason for line in lines)),
            "by_sku": dict(Counter(line.order_line.sku_code for line in lines).most_common(20)),
            "total_refunded": sum((r.amount for r in refunds), Decimal("0.00")),
            "avg_days_received_to_refund": round(sum(days) / len(days), 1) if days else None,
        }

    def report(self, name: str, start: date | None = None, end: date | None = None):
        if name not in REPORTS:
            raise NotFound(f"No report '{name}'. Reports: {list(REPORTS)}.")
        if name == "courier_performance":
            end = end or timezone.localdate()
            return self.courier_performance(start or end - timedelta(days=30), end)
        if name == "returns_summary":
            return self.returns_summary()
        return getattr(self, name)()

    def export_csv(self, name: str, start: date | None = None, end: date | None = None) -> str:
        """FR-OD-04."""
        data = self.report(name, start, end)
        if isinstance(data, dict):  # returns summary: flatten into section/key/value rows
            rows = []
            for section, value in data.items():
                if isinstance(value, dict):
                    rows += [{"section": section, "key": k, "value": v} for k, v in value.items()]
                else:
                    rows.append({"section": section, "key": "", "value": value})
            data = rows
        out = io.StringIO()
        if data:
            writer = csv.DictWriter(out, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
        return out.getvalue()
