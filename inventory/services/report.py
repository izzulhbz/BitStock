"""F8 Dashboard and reports (read-only)."""
import csv
import io
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime, timedelta

from django.conf import settings
from django.utils import timezone

from ..dtos import AgeingRow, DashboardData, LeadTimeRow, SlowMovingRow, StockLevel
from ..errors import NotFound
from ..repositories import MovementLog, ProductRepository, PurchaseOrderRepository, StockRepository

REPORTS = ("stock_levels", "low_stock", "slow_moving", "ageing", "lead_times")


class ReportService:
    def __init__(
        self,
        stock: StockRepository,
        log: MovementLog,
        orders: PurchaseOrderRepository,
        products: ProductRepository,
    ) -> None:
        self._stock = stock
        self._log = log
        self._orders = orders
        self._products = products

    def stock_levels(self) -> list[StockLevel]:
        totals: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
        for unit in self._stock.units_on_hand():
            row = totals[unit.sku_id]
            row[0] += unit.on_hand()
            row[1] += unit.reserved_qty()
            row[2] += unit.available_qty()
        levels = []
        for sku in sorted(self._products.sellable_skus(), key=lambda s: s.code):
            on_hand, reserved, available = totals.get(sku.pk, (0, 0, 0))
            levels.append(
                StockLevel(
                    sku_code=sku.code,
                    product=sku.product.name,
                    on_hand=on_hand,
                    reserved=reserved,
                    available=available,
                    reorder_point=sku.reorder_point,
                    low_stock=available <= sku.reorder_point,
                )
            )
        return levels

    def dashboard(self) -> DashboardData:
        levels = self.stock_levels()
        open_orders = [
            {
                "po_id": po.pk,
                "supplier": po.supplier.name,
                "status": po.status,
                "outstanding": sum(line.outstanding() for line in po.lines.all()),
                "created_at": po.created_at,
            }
            for po in self._orders.open_orders()
        ]
        return DashboardData(
            total_skus=len(levels),
            total_units_on_hand=sum(level.on_hand for level in levels),
            low_stock=[level for level in levels if level.low_stock],
            stock_levels=levels,
            open_purchase_orders=open_orders,
        )

    def slow_moving(self, days: int | None = None) -> list[SlowMovingRow]:
        days = days or settings.INVENTORY_SLOW_MOVING_DAYS
        today = timezone.localdate()
        last_out = {sku_id: timezone.localtime(at).date() for sku_id, at in self._log.last_out_dates().items()}
        on_hand: dict[str, int] = defaultdict(int)
        oldest: dict[str, date] = {}
        sku_ids: dict[str, int] = {}
        for unit in self._stock.units_on_hand():
            code = unit.sku.code
            on_hand[code] += unit.on_hand()
            oldest[code] = min(oldest.get(code, unit.received_on), unit.received_on)
            sku_ids[code] = unit.sku_id
        rows = []
        for code in sorted(on_hand):
            if not on_hand[code]:
                continue
            last = last_out.get(sku_ids[code])
            since = last or oldest[code]  # never shipped: measure from the oldest stock still here
            if self._is_slow_moving(since, today, days):
                rows.append(SlowMovingRow(code, on_hand[code], last, (today - since).days))
        return rows

    def ageing(self) -> list[AgeingRow]:
        today = timezone.localdate()
        rows = []
        for unit in self._stock.units_on_hand():
            qty = unit.on_hand()
            if not qty:
                continue
            rows.append(
                AgeingRow(
                    sku_code=unit.sku.code,
                    unit_ref=unit.unit_ref,
                    kind=unit.kind,
                    batch_or_serial=getattr(unit, "batch_no", None) or getattr(unit, "serial_no", ""),
                    location_code=unit.location_code,
                    qty=qty,
                    received_on=unit.received_on,
                    age_days=(today - unit.received_on).days,
                    band=unit.age_band(today),
                )
            )
        return sorted(rows, key=lambda r: (-r.age_days, r.sku_code))

    def lead_times(self, since_days: int = 365) -> list[LeadTimeRow]:
        since = timezone.localdate() - timedelta(days=since_days)
        rows = []
        for po in self._orders.received_since(since):
            actual = (po.received_at - po.sent_at).days
            promised = po.supplier.lead_time_days
            rows.append(LeadTimeRow(po.pk, po.supplier.name, promised, actual, actual - promised))
        return sorted(rows, key=lambda r: r.po_id)

    def run(self, name: str, days: int | None = None) -> list:
        if name == "stock_levels":
            return self.stock_levels()
        if name == "low_stock":
            return [level for level in self.stock_levels() if level.low_stock]
        if name == "slow_moving":
            return self.slow_moving(days)
        if name == "ageing":
            return self.ageing()
        if name == "lead_times":
            return self.lead_times(days or 365)
        raise NotFound(f"Unknown report '{name}'.", reports=list(REPORTS))

    def export_csv(self, name: str, days: int | None = None) -> str:
        rows = [asdict(row) for row in self.run(name, days)]
        buffer = io.StringIO()
        if rows:
            writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return buffer.getvalue()

    @staticmethod
    def _is_slow_moving(last_out: date, today: date, days: int) -> bool:
        return (today - last_out).days > days
