"""BitStock system class diagram: Inventory (Module 2), the shared contracts and Orders (Module 1) in one picture.

Layout on a grid + automatic orthogonal routing -> SVG and draw.io. Styling follows the team's draw.io
reference: draw.io's default palette per ECB stereotype, <<Stereotype>> headers, "name(args): Type" members.

Regenerate class-diagram.svg and class-diagram.drawio (the PNG is an export of the SVG):
    python docs/design/class_diagram.py docs/design
"""
import sys, os, re, heapq, time
from xml.sax.saxutils import escape

OUT = sys.argv[1]
NAME = 'class-diagram'
os.makedirs(OUT, exist_ok=True)
G = 14  # routing grid
CW, NW, LH, HEAD, PAD = 6.9, 7.9, 15, 40, 5
FONT = "Helvetica, Arial, sans-serif"
# (fill, stroke, font colour), taken from the reference diagram
ST = {
    'Controller': ('#dae8fc', '#6c8ebf', '#000000'), 'Boundary': ('#dae8fc', '#6c8ebf', '#000000'),
    'Control': ('#d5e8d4', '#82b366', '#000000'), 'Interface': ('#e1d5e7', '#9673a6', '#000000'),
    'Entity': ('#ffe6cc', '#d79b00', '#000000'), 'Abstract': ('#ffe6cc', '#d79b00', '#000000'),
    'DTO': ('#ffe6cc', '#d79b00', '#000000'), 'Enumeration': ('#f5f5f5', '#666666', '#333333'),
}
SHOWN = {'Controller': 'Boundary'}  # views are ECB boundaries
B = {}
SKIP = {'InventoryModule', 'OrdersModule'}  # placeholders from the per-module diagrams: the real classes are drawn here


def up(v): return int(-(-v // G) * G)


def fmt(line):
    """'+ get(code: str) Sku' -> '+ get(code: str): Sku', the reference diagram's member style."""
    if line[:1] in '+-' and '(' in line:
        m = re.match(r'^(.*\))\s+([^(\s].*)$', line)
        if m:
            return f'{m.group(1)}: {m.group(2)}'
    return line


def text_px(s, size=12, bold=False):
    w = 0.0
    for ch in s:
        if ch.isupper(): w += 0.69
        elif ch.islower(): w += 0.53 if ch not in 'ijlft' else 0.28
        elif ch.isdigit() or ch == '_': w += 0.56
        elif ch == ' ': w += 0.28
        elif ch in '[]().,:;|': w += 0.3
        else: w += 0.58
    return w * size * (1.08 if bold else 1.0)


def C(name, st, attrs=(), methods=()):
    if name in B or name in SKIP:  # first definition wins: the contracts are defined once, below
        return
    attrs, methods = list(attrs), [fmt(m) for m in methods]
    lines = attrs + methods
    w = max(text_px(name, bold=True), text_px(f'<<{st}>>', 10), max([text_px(s) for s in lines] or [0])) + 22
    sec = lambda n: PAD * 2 + n * LH if n else 10
    h = HEAD + sec(len(attrs)) + (sec(len(methods)) if st != 'Enumeration' else 0)
    B[name] = dict(st=st, attrs=attrs, methods=methods, w=up(max(154, w)), h=up(h), x=0, y=0)


# ---------------- the contracts (contracts/), defined once and shared by both modules ----------------
C('ProductCatalogue', 'Interface', [], ['+ get_sku(code: str) SkuDTO', '+ search(query: CatalogueQuery) list[SkuDTO]',
                                        '+ product_types() list[ProductTypeDTO]', '+ brands() list[str]'])
C('StockReservation', 'Interface', [], ['+ available(sku_code: str) int', '+ reserve(order_line_ref, sku_code, qty) ReservationResult',
                                        '+ release(order_line_ref: str) None', '+ commit(order_line_ref: str) None',
                                        '+ allocations(order_line_ref: str) list[AllocationDTO]'])
C('StockReturn', 'Interface', [], ['+ restock(unit_ref, location_code, qty) None', '+ write_off(unit_ref, reason, qty) None'])
C('StockEventListener', 'Interface', [], ['+ on_low_stock(sku_code: str) None', '+ on_out_of_stock(sku_code: str) None',
                                          '+ on_back_in_stock(sku_code: str) None'])
C('SkuDTO', 'DTO', ['+ code: str', '+ name: str', '+ unit_price: Decimal', '+ unit_weight_g: int', '+ category: str',
                    '+ brand: Optional[str]', '+ type_slug: str', '+ specs: dict', '+ warranty_months: int',
                    '+ variant: dict'])
C('CatalogueQuery', 'DTO', ['+ text: str', '+ type_slug: Optional[str]', '+ brand: Optional[str]', '+ specs: dict[str, list[str]]'])
C('ProductTypeDTO', 'DTO', ['+ slug: str', '+ name: str', '+ parent_slug: Optional[str]', '+ spec_fields: list[SpecFieldDTO]'])
C('SpecFieldDTO', 'DTO', ['+ key: str', '+ label: str', '+ kind: SpecKind', '+ unit: str', '+ filterable: bool'])
C('ReservationResult', 'DTO', ['+ ok: bool', '+ shortfall: int'])
C('AllocationDTO', 'DTO', ['+ unit_ref: str', '+ location_code: str', '+ serial_no: Optional[str]', '+ qty: int'])
C('ReservationService', 'Control', ['- stock: StockRepository', '- log: MovementLog', '- events: StockEventPublisher'],
  ['+ available(sku_code) int', '+ reserve(order_line_ref, sku_code, qty) ReservationResult', '+ release(order_line_ref) None',
   '+ commit(order_line_ref) None', '+ allocations(order_line_ref) list[AllocationDTO]', '+ restock(unit_ref, location_code, qty) None',
   '+ write_off(unit_ref, reason, qty) None', '- allocate_oldest_first(units, qty) list'])

# ---------------- Inventory (Module 2) ----------------
C('ProductViews', 'Controller', ['- catalogue: CatalogueService'],
  ['+ list(request)', '+ detail(request, code)', '+ create(request)', '+ edit(request, code)', '+ deactivate(request, code)',
   '+ product_types(request)', '+ create_type(request)', '+ brands(request)', '+ create_brand(request)'])
C('StockViews', 'Controller', ['- stock: StockService'], ['+ sku_stock(request, code)', '+ quarantine(request, unit_ref)'])
C('ReceivingViews', 'Controller', ['- receiving: ReceivingService'],
  ['+ receive(request, po_id)', '+ move(request, unit_ref)'])
C('AdjustmentViews', 'Controller', ['- adjustments: AdjustmentService'],
  ['+ adjust(request, unit_ref)', '+ start_count(request)', '+ record_count(request, count_id)', '+ approve_count(request, count_id)'])
C('SupplierViews', 'Controller', ['- suppliers: SupplierService'],
  ['+ list(request)', '+ detail(request, supplier_id)', '+ create(request)', '+ edit(request, supplier_id)',
   '+ deactivate(request, supplier_id)', '+ reactivate(request, supplier_id)', '+ delete(request, supplier_id)',
   '+ link_sku(request, supplier_id)', '+ unlink_sku(request, supplier_id, code)', '+ set_preferred(request, supplier_id, code)'])
C('PurchaseOrderViews', 'Controller', ['- restock: RestockService'],
  ['+ list(request)', '+ low_stock(request)', '+ supplier_options(request, code)', '+ create(request)',
   '+ approve(request, po_id)', '+ send(request, po_id)', '+ cancel(request, po_id)'])
C('DashboardView', 'Controller', ['- reports: ReportService'], ['+ dashboard(request)', '+ report(request, name)', '+ export_csv(request, name)'])

C('ProductCatalogue', 'Interface', [], ['+ get_sku(code: str) SkuDTO', '+ search(query: CatalogueQuery) list[SkuDTO]',
                                        '+ product_types() list[ProductTypeDTO]', '+ brands() list[str]'])
C('StockEventListener', 'Interface', [], ['+ on_low_stock(sku_code: str) None', '+ on_out_of_stock(sku_code: str) None', '+ on_back_in_stock(sku_code: str) None'])
C('StockReservation', 'Interface', [], ['+ available(sku_code: str) int', '+ reserve(order_line_ref, sku_code, qty) ReservationResult',
                                        '+ release(order_line_ref: str) None', '+ commit(order_line_ref: str) None'])
C('StockReturn', 'Interface', [], ['+ restock(unit_ref, location_code) None', '+ write_off(unit_ref, reason) None'])
C('SkuDTO', 'DTO', ['+ code: str', '+ name: str', '+ unit_price: Decimal', '+ unit_weight_g: int', '+ category: ProductCategory',
                    '+ brand: Optional[str]', '+ type_slug: str', '+ specs: dict', '+ warranty_months: int',
                    '+ variant: dict'])
C('CatalogueQuery', 'DTO', ['+ text: str', '+ type_slug: Optional[str]', '+ brand: Optional[str]', '+ specs: dict[str, list[str]]'])
C('ProductTypeDTO', 'DTO', ['+ slug: str', '+ name: str', '+ parent_slug: Optional[str]', '+ spec_fields: list[SpecFieldDTO]'])
C('SpecFieldDTO', 'DTO', ['+ key: str', '+ label: str', '+ kind: SpecKind', '+ unit: str', '+ filterable: bool'])
C('ReservationResult', 'DTO', ['+ ok: bool', '+ shortfall: int'])
C('OrdersModule', 'External', ['(Module 1: uses the contracts only)'])

C('CatalogueService', 'Control', ['- products: ProductRepository'],
  ['+ create_type(slug, name, parent_slug, spec_fields, sort_order) ProductType', '+ create_brand(name: str) Brand',
   '+ create_product(name, type_slug, brand, category, specs, warranty_months, description) Product', '+ add_sku(product_id, code, variant, weight, price) Sku',
   '+ deactivate_sku(code: str) None', '+ get_sku(code: str) SkuDTO', '+ search(query: CatalogueQuery) list[SkuDTO]',
   '+ product_types() list[ProductTypeDTO]', '+ brands() list[str]', '+ check_specs(product_type, specs, field) dict', '+ check_variant(product, variant, exclude_code) dict'])
C('StockService', 'Control', ['- stock: StockRepository'],
  ['+ summary(sku_code: str) StockSummary', '+ units_for(sku_code: str) list[StockUnit]', '+ quarantine(unit_ref, reason) None'])
C('ReceivingService', 'Control', ['- orders: PurchaseOrderRepository', '- stock: StockRepository', '- log: MovementLog', '- events: StockEventPublisher'],
  ['+ receive(po_line_id, qty, location_code?, batch_no?, serials?) None', '+ move(unit_ref, to_location_code) None'])
C('AdjustmentService', 'Control', ['- stock: StockRepository', '- log: MovementLog'],
  ['+ adjust(unit_ref, qty_change, reason, user) None', '+ start_count(location_code, user) CycleCount',
   '+ record(count_id, sku_code, counted_qty) None', '+ approve_count(count_id, manager) None'])
C('SupplierService', 'Control', ['- suppliers: SupplierRepository'],
  ['+ create(name, contact_email, lead_time_days, trust_group) Supplier', '+ update(supplier_id, changes) None',
   '+ deactivate(supplier_id) None', '+ reactivate(supplier_id) Supplier', '+ delete(supplier_id) None',
   '+ link_sku(supplier_id, sku_code, unit_cost) None', '+ unlink_sku(supplier_id, sku_code) None', '+ set_preferred(supplier_id, sku_code) None'])
C('RestockService', 'Control', ['- orders: PurchaseOrderRepository', '- suppliers: SupplierRepository', '- select: SupplierSelector  (by_lead_time | by_trust_group)'],
  ['+ low_stock() list[Sku]', '+ supplier_options(sku_code) list[SupplierSku]', '+ recommend(options) SupplierSku',
   '+ suggest_po(sku_code) PurchaseOrder', '+ create_po(supplier_id, lines, user) PurchaseOrder',
   '+ approve_po(po_id, manager) None', '+ send_po(po_id) None', '+ cancel_po(po_id) None', '+ on_low_stock(sku_code) None'])
C('ReservationService', 'Control', ['- stock: StockRepository', '- log: MovementLog', '- events: StockEventPublisher'],
  ['+ available(sku_code) int', '+ reserve(order_line_ref, sku_code, qty) ReservationResult', '+ release(order_line_ref) None',
   '+ commit(order_line_ref) None', '+ restock(unit_ref, location_code) None', '+ write_off(unit_ref, reason) None',
   '- allocate_oldest_first(units, qty) list'])
C('ReportService', 'Control', ['- stock: StockRepository', '- log: MovementLog', '- orders: PurchaseOrderRepository'],
  ['+ dashboard() DashboardData', '+ slow_moving(days: int) list[Sku]', '+ ageing() list[AgeingRow]', '+ lead_times() list[LeadTimeRow]', '+ export_csv(report: str) str',
   '- is_slow_moving(last_out, today, days) bool'])
C('StockEventPublisher', 'Control', ['- listeners: list[StockEventListener]'],
  ['+ subscribe(listener) None', '+ publish_low_stock(sku_code) None', '+ publish_out_of_stock(sku_code) None', '+ publish_back_in_stock(sku_code) None'])

C('ProductRepository', 'Interface', [], ['+ get_sku(code) Sku', '+ search(query: CatalogueQuery, category, active) list[Sku]', '+ get_type(slug) ProductType',
                                         '+ types() list[ProductType]', '+ get_brand(name) Brand', '+ brands() list[Brand]', '+ save(obj) None'])
C('StockRepository', 'Interface', [], ['+ units_for_update(sku_code) list[StockUnit]', '+ get_reservation(order_line_ref) Reservation',
                                       '+ get_count(count_id) CycleCount', '+ save(obj) None'])
C('SupplierRepository', 'Interface', [], ['+ get(supplier_id) Supplier', '+ options_for(sku_code) list[SupplierSku]', '+ order_count(supplier_id) int',
                                          '+ save(obj) None', '+ delete(obj) None'])
C('PurchaseOrderRepository', 'Interface', [], ['+ get(po_id) PurchaseOrder', '+ open_lines(sku_code) list[PurchaseOrderLine]',
                                               '+ received_since(since: date) list[PurchaseOrder]', '+ save(po) None'])
C('MovementLog', 'Interface', [], ['+ append(movement) None', '+ history(sku_code) list[StockMovement]'])
REPOS = ['ProductRepository', 'StockRepository', 'SupplierRepository', 'PurchaseOrderRepository', 'MovementLog']
for r in REPOS:
    C('Django' + r, 'Boundary', [], list(B[r]['methods']))

C('Product', 'Entity', ['+ name: str', '+ description: str', '+ category: ProductCategory', '+ specs: dict', '+ warranty_months: int',
                        '+ is_active: bool'],
  ['+ handling_rule() HandlingRule', '+ deactivate() None'])
C('Brand', 'Entity', ['+ name: str', '+ is_active: bool'], [])
C('ProductType', 'Entity', ['+ slug: str', '+ name: str', '+ parent: Optional[ProductType]', '+ sort_order: int'],
  ['+ path() list[ProductType]', '+ all_spec_fields() list[SpecField]', '+ subtree() list[ProductType]'])
C('SpecField', 'Entity', ['+ key: str', '+ label: str', '+ kind: SpecKind', '+ unit: str', '+ filterable: bool'],
  ['+ parse(value) str | Decimal | bool'])
C('Sku', 'Entity', ['+ code: str', '+ variant: dict', '+ unit_weight_g: int', '+ unit_price: Decimal', '+ tracking: TrackingMethod',
                    '+ reorder_point: int', '+ reorder_qty: int', '+ is_active: bool'],
  ['+ specs() dict', '+ available_qty() int', '+ needs_reorder() bool', '+ deactivate() None'])
C('HandlingRule', 'Abstract', [], ['+ pack_instructions() str', '+ can_ship_by(mode: ShippingMode) bool'])
for r in ['StandardRule', 'FragileRule', 'BatteryRule']:
    C(r, 'Entity', [], ['+ pack_instructions() str', '+ can_ship_by(mode) bool'])
C('StockUnit', 'Abstract', ['+ location_code: str', '+ received_on: date', '+ status: StockStatus'],
  ['+ available_qty() int', '+ age_band(today: date) str', '+ reserve(qty: int) None', '+ release(qty: int) None', '+ ship(qty: int) None', '+ write_off(qty: int) None'])
C('BatchStock', 'Entity', ['+ batch_no: str', '+ qty_on_hand: int', '+ qty_reserved: int'], ['+ available_qty() int', '+ reserve(qty: int) None'])
C('SerialisedStock', 'Entity', ['+ serial_no: str'], ['+ available_qty() int', '+ reserve(qty: int) None'])
C('Reservation', 'Entity', ['+ order_line_ref: str', '+ qty: int', '+ status: ReservationStatus'], ['+ release() None', '+ commit() None'])
C('Allocation', 'Entity', ['+ qty: int'], [])
C('StockMovement', 'Entity', ['+ qty_change: int', '+ type: MovementType', '+ reason: Optional[AdjustmentReason]', '+ user: User', '+ at: datetime'],
  ['(append-only: no update or delete)'])
C('CycleCount', 'Entity', ['+ location_code: str', '+ status: CountStatus', '+ counted_by: User'], ['+ approve(manager: User) None'])
C('CountLine', 'Entity', ['+ system_qty: int', '+ counted_qty: int'], ['+ variance() int'])
C('Supplier', 'Entity', ['+ name: str', '+ contact_email: str', '+ lead_time_days: int', '+ trust_group: TrustGroup', '+ is_active: bool'], [])
C('SupplierSku', 'Entity', ['+ unit_cost: Decimal', '+ is_preferred: bool'], [])
C('PurchaseOrder', 'Entity', ['+ status: POStatus', '+ created_by: User', '+ approved_by: Optional[User]',
                               '+ sent_at: Optional[datetime]', '+ received_at: Optional[datetime]'],
  ['+ needs_approval() bool', '+ approve(manager: User) None', '+ send() None', '+ cancel() None'])
C('PurchaseOrderLine', 'Entity', ['+ qty_ordered: int', '+ qty_received: int'], ['+ outstanding() int', '+ receive(qty: int) None'])
ENUMS = [('ProductCategory', ['STANDARD', 'FRAGILE', 'BATTERY']), ('TrackingMethod', ['BATCH', 'SERIAL']),
         ('StockStatus', ['AVAILABLE', 'RESERVED', 'QUARANTINED', 'SHIPPED', 'WRITTEN_OFF']),
         ('MovementType', ['RECEIPT', 'MOVE', 'RESERVE', 'RELEASE', 'SHIP', 'RETURN', 'ADJUSTMENT']),
         ('AdjustmentReason', ['DAMAGED', 'LOST', 'FOUND', 'CORRECTION', 'COUNT_VARIANCE']),
         ('ReservationStatus', ['RESERVED', 'RELEASED', 'COMMITTED']), ('TrustGroup', ['LONG_CREDIT', 'QUICK_TURNAROUND', 'NEW_UNTESTED']),
         ('POStatus', ['DRAFT', 'SENT', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED']), ('CountStatus', ['OPEN', 'SUBMITTED', 'APPROVED']),
         ('ShippingMode', ['AIR', 'ROAD', 'SEA']), ('SpecKind', ['TEXT', 'NUMBER', 'BOOLEAN'])]
for n, v in ENUMS:
    C(n, 'Enumeration', v)
INV_REPOS = list(REPOS)

# ---------------- Orders (Module 1) ----------------
# Presentation: views (ECB boundaries)
C('CustomerViews', 'Controller', ['- customers: CustomerService'],
  ['+ register(request)', '+ me(request)', '+ addresses(request)', '+ preferences(request)', '+ walk_in(request)'])
C('ShopViews', 'Controller', ['- checkout: CheckoutService'],
  ['+ search(request)', '+ product_types(request)', '+ brands(request)', '+ basket(request)', '+ quote(request)',
   '+ place_order(request)', '+ place_in_store(request)'])
C('OrderViews', 'Controller', ['- orders: OrderService'],
  ['+ list(request)', '+ detail(request, order_no)', '+ cancel(request, order_no)', '+ cancel_line(request, order_no, line_no)'])
C('FulfilmentViews', 'Controller', ['- fulfilment: FulfilmentService'],
  ['+ pick_queue(request)', '+ create_pick_list(request)', '+ confirm_pick(request, line_id)', '+ report_short(request, line_id)', '+ pack(request, order_no)'])
C('ShippingViews', 'Controller', ['- shipping: ShippingService'],
  ['+ suggest(request, parcel_id)', '+ book(request, parcel_id)', '+ collected(request, parcel_id)', '+ tracking(request)'])
C('ReturnViews', 'Controller', ['- returns: ReturnsService'],
  ['+ request_return(request)', '+ receive(request, line_id)', '+ inspect(request, line_id)', '+ refund(request, line_id)',
   '+ approve_refund(request, refund_id)', '+ repackage(request, line_id)', '+ restock(request, line_id)'])
C('OrdersDashboardView', 'Controller', ['- reports: OrderReportService'], ['+ dashboard(request)', '+ report(request, name)', '+ export_csv(request, name)'])

# Inventory contracts (implemented by Module 2) and their DTOs
C('ProductCatalogue', 'Interface', [], ['+ get_sku(code: str) SkuDTO', '+ search(query: CatalogueQuery) list[SkuDTO]',
                                        '+ product_types() list[ProductTypeDTO]', '+ brands() list[str]'])
C('StockReservation', 'Interface', [], ['+ available(sku_code: str) int', '+ reserve(order_line_ref, sku_code, qty) ReservationResult',
                                        '+ release(order_line_ref: str) None', '+ commit(order_line_ref: str) None',
                                        '+ allocations(order_line_ref) list[AllocationDTO]  (new)'])
C('StockReturn', 'Interface', [], ['+ restock(unit_ref, location_code, qty) None', '+ write_off(unit_ref, reason, qty) None'])
C('StockEventListener', 'Interface', [], ['+ on_low_stock(sku_code: str) None', '+ on_out_of_stock(sku_code: str) None', '+ on_back_in_stock(sku_code: str) None'])
C('SkuDTO', 'DTO', ['+ code: str', '+ name: str', '+ unit_price: Decimal', '+ unit_weight_g: int', '+ category: str',
                    '+ brand: Optional[str]', '+ type_slug: str', '+ specs: dict', '+ warranty_months: int',
                    '+ variant: dict'])
C('CatalogueQuery', 'DTO', ['+ text: str', '+ type_slug: Optional[str]', '+ brand: Optional[str]', '+ specs: dict[str, list[str]]'])
C('ProductTypeDTO', 'DTO', ['+ slug: str', '+ name: str', '+ parent_slug: Optional[str]', '+ spec_fields: list[SpecFieldDTO]'])
C('SpecFieldDTO', 'DTO', ['+ key: str', '+ label: str', '+ kind: str', '+ unit: str', '+ filterable: bool'])
C('ReservationResult', 'DTO', ['+ ok: bool', '+ shortfall: int'])
C('AllocationDTO', 'DTO', ['+ unit_ref: str', '+ location_code: str', '+ serial_no: Optional[str]', '+ qty: int'])
C('InventoryModule', 'External', ['(Module 2: implements the contracts)'])

# Orders' own DTOs and observer
C('Quote', 'DTO', ['+ lines: list[QuoteLine]', '+ unobtainable: list[str]', '+ delivery_charge: Decimal', '+ gst: Decimal', '+ total: Decimal'])
C('OrderEvent', 'DTO', ['+ type: OrderEventType', '+ order_no: str', '+ customer_id: str', '+ detail: str', '+ at: datetime'])
C('OrderEventListener', 'Interface', [], ['+ on_order_event(event: OrderEvent) None'])
C('OrderEventPublisher', 'Control', ['- listeners: list[OrderEventListener]'], ['+ subscribe(listener) None', '+ publish(event: OrderEvent) None'])

# Control
C('CustomerService', 'Control', ['- customers: CustomerRepository'],
  ['+ register(name, email, phone, address) Customer', '+ create_walk_in(name, contact, staff) Customer', '+ add_address(customer_id, address) None',
   '+ set_preferences(customer_id, prefs) None', '+ find(text: str) list[Customer]', '+ close(customer_id) None'])
C('CheckoutService', 'Control', ['- catalogue: ProductCatalogue', '- stock: StockReservation', '- payments: PaymentGateway', '- baskets: BasketRepository',
                                 '- orders: OrderRepository', '- events: OrderEventPublisher'],
  ['+ search(query: CatalogueQuery, category) list[tuple[SkuDTO, int]]', '+ product_types() list[ProductTypeDTO]', '+ brands() list[str]',
   '+ add_to_basket(customer_id, sku_code, qty) None', '+ quote(customer_id, method) Quote',
   '+ place_order(customer_id, method, address_id) Order', '+ place_in_store(customer_id, staff, collect_now) Order',
   '- reserve_all(order) None', '- delivery_charge(weight_g, method) Decimal'])
C('OrderService', 'Control', ['- orders: OrderRepository', '- stock: StockReservation', '- payments: PaymentGateway', '- events: OrderEventPublisher'],
  ['+ get(order_no, user) Order', '+ for_customer(customer_id) list[Order]', '+ cancel(order_no, user) None', '+ cancel_line(order_no, line_no, user) None',
   '+ mark_unobtainable(order_line_ref) None', '+ on_back_in_stock(sku_code) None', '+ on_low_stock(sku_code) None', '+ on_out_of_stock(sku_code) None'])
C('FulfilmentService', 'Control', ['- orders: OrderRepository', '- stock: StockReservation', '- order_service: OrderService'],
  ['+ pick_queue() list[Order]', '+ create_pick_list(order_nos, user) PickList', '+ confirm_pick(pick_line_id, qty, serials) None',
   '+ report_short(pick_line_id, reason) None', '+ pack(order_no, lines, weight_g, size) Parcel', '- check_serial(pick_line, serial_no) None'])
C('ShippingService', 'Control', ['- orders: OrderRepository', '- couriers: list[CourierGateway]', '- select: CourierSelector  (cheapest)',
                                 '- stock: StockReservation', '- events: OrderEventPublisher'],
  ['+ suggest_courier(parcel_id) list[str]', '+ book(parcel_id, courier_code) Booking', '+ mark_collected(parcel_id) None',
   '+ apply_tracking(update: TrackingUpdate) None', '+ flag_late(today: date) list[Order]'])
C('ReturnsService', 'Control', ['- returns: ReturnRepository', '- orders: OrderRepository', '- payments: PaymentGateway', '- stock: StockReturn',
                                '- events: OrderEventPublisher'],
  ['+ request(customer_id, order_no, lines) ReturnRequest', '+ receive(line_id, serial_no, user) None', '+ inspect(line_id, grade, note, user) None',
   '+ decide_unfit(line_id, refund, outcome, user) None', '+ refund(line_id, user) Refund', '+ approve_refund(refund_id, manager) None',
   '+ repackage(line_id, user) None', '+ restock(line_id, location_code, user) None'])
C('NotificationService', 'Control', ['- customers: CustomerRepository', '- notifier: Notifier', '- log: NotificationLog'],
  ['+ on_order_event(event: OrderEvent) None', '+ send_digests() None', '- wants(customer, event) bool'])
C('OrderReportService', 'Control', ['- orders: OrderRepository', '- returns: ReturnRepository'],
  ['+ dashboard() OrdersDashboard', '+ courier_performance(start, end) list[CourierRow]', '+ returns_summary() ReturnsSummary', '+ export_csv(report: str) str'])

# Data: repositories and outward ports
C('CustomerRepository', 'Interface', [], ['+ get(customer_id) Customer', '+ find(text) list[Customer]', '+ email_taken(email) bool', '+ save(customer) None'])
C('BasketRepository', 'Interface', [], ['+ basket_for(customer_id) Basket', '+ save(basket) None', '+ clear(basket) None'])
C('OrderRepository', 'Interface', [], ['+ get(order_no) Order', '+ for_update(order_no) Order', '+ for_customer(customer_id) list[Order]',
                                       '+ pick_queue() list[Order]', '+ back_ordered(sku_code) list[OrderLine]', '+ get_parcel(parcel_id) Parcel',
                                       '+ rates_for(method) list[DeliveryRate]', '+ save(obj) None'])
C('ReturnRepository', 'Interface', [], ['+ get(return_no) ReturnRequest', '+ get_line(line_id) ReturnLine', '+ open_by_stage() dict', '+ save(obj) None'])
C('NotificationLog', 'Interface', [], ['+ append(record) None', '+ pending_digest(day: date) list[NotificationRecord]'])
C('PaymentGateway', 'Interface', [], ['+ charge(amount, idempotency_key) str', '+ refund(payment_ref, amount, idempotency_key) str'])
C('CourierGateway', 'Interface', [], ['+ offers(method: DeliveryMethod) bool', '+ accepts(weight_g, categories) bool', '+ quote(parcel) Decimal',
                                      '+ book(parcel, idempotency_key) Booking', '+ track(tracking_no) TrackingUpdate'])
C('Notifier', 'Interface', [], ['+ send(to, channel, subject, body) None'])
C('Booking', 'DTO', ['+ tracking_no: str', '+ label_url: str'])
C('TrackingUpdate', 'DTO', ['+ tracking_no: str', '+ status: ParcelStatus', '+ at: datetime'])
REPOS = ['CustomerRepository', 'BasketRepository', 'OrderRepository', 'ReturnRepository', 'NotificationLog']
IMPLS = {r: ['Django' + r] for r in REPOS}
IMPLS.update({'PaymentGateway': ['FakePaymentGateway'], 'CourierGateway': ['DhlAdapter', 'ParcelforceAdapter', 'LocalVanAdapter'],
              'Notifier': ['EmailNotifier', 'SmsNotifier']})
for r in REPOS:
    C('Django' + r, 'Boundary', [], list(B[r]['methods']))
C('FakePaymentGateway', 'Boundary', [], ['+ charge(amount, key) str', '+ refund(payment_ref, amount, key) str'])
for a in IMPLS['CourierGateway']:
    C(a, 'Boundary', [], ['+ offers(method) bool', '+ accepts(weight_g, categories) bool', '+ quote(parcel) Decimal', '+ book(parcel, key) Booking',
                          '+ track(tracking_no) TrackingUpdate'])
for a in IMPLS['Notifier']:
    C(a, 'Boundary', [], ['+ send(to, channel, subject, body) None'])

# Entities
C('Customer', 'Entity', ['+ customer_id: str', '+ user: User', '+ name: str', '+ email: str', '+ phone: str', '+ is_active: bool'],
  ['+ default_address() Address', '+ close() None'])
C('Address', 'Entity', ['+ line1: str', '+ line2: str', '+ postal_code: str', '+ is_default: bool'], [])
C('NotificationPreference', 'Entity', ['+ channels: set[Channel]', '+ events: set[OrderEventType]', '+ frequency: Frequency'], ['+ wants(event_type) bool'])
C('NotificationRecord', 'Entity', ['+ event: OrderEventType', '+ channel: Channel', '+ sent_at: datetime', '+ outcome: str', '+ attempts: int'], [])
C('Basket', 'Entity', ['+ updated_at: datetime'], ['+ add(sku_code, qty) None', '+ remove(sku_code) None'])
C('BasketLine', 'Entity', ['+ sku_code: str', '+ qty: int'], [])
C('DeliveryRate', 'Entity', ['+ method: DeliveryMethod', '+ max_weight_g: int', '+ charge: Decimal'], [])
C('Order', 'Entity', ['+ order_no: str', '+ channel: OrderChannel', '+ status: OrderStatus', '+ delivery_method: DeliveryMethod', '+ ship_to: str',
                      '+ delivery_charge: Decimal', '+ gst: Decimal', '+ placed_by: Optional[User]', '+ placed_at: datetime'],
  ['+ total() Decimal', '+ promised_date() date', '+ is_late(today: date) bool', '+ refresh_status() None'])
C('OrderLine', 'Entity', ['+ line_no: int', '+ sku_code: str', '+ sku_name: str', '+ category: str', '+ unit_price: Decimal', '+ qty: int', '+ status: LineStatus'],
  ['+ ref() str', '+ line_total() Decimal', '+ can_cancel() bool', '+ cancel() None'])
C('Payment', 'Entity', ['+ gateway_ref: str', '+ amount: Decimal', '+ paid_at: datetime'], ['+ refundable() Decimal'])
C('StatusChange', 'Entity', ['+ subject: str', '+ from_status: str', '+ to_status: str', '+ actor: User', '+ at: datetime'], ['(append-only: no update or delete)'])
C('PickList', 'Entity', ['+ created_by: User', '+ created_at: datetime', '+ is_done: bool'], ['+ in_walk_order() list[PickLine]'])
C('PickLine', 'Entity', ['+ unit_ref: str', '+ location_code: str', '+ serial_no: Optional[str]', '+ qty_to_pick: int', '+ qty_picked: int'],
  ['+ confirm(qty, serial_no) None'])
C('Parcel', 'Entity', ['+ weight_g: int', '+ size: str', '+ courier_code: str', '+ tracking_no: str', '+ status: ParcelStatus',
                       '+ despatched_at: Optional[datetime]', '+ delivered_at: Optional[datetime]'],
  ['+ handling_labels() list[str]', '+ close() None', '+ apply(update: TrackingUpdate) None'])
C('ParcelItem', 'Entity', ['+ qty: int'], [])
C('ReturnRequest', 'Entity', ['+ return_no: str', '+ requested_at: datetime'], ['+ within_window(delivered_on, today) bool', '+ is_closed() bool'])
C('ReturnLine', 'Entity', ['+ reason: ReturnReason', '+ stage: ReturnStage', '+ grade: Optional[Grade]', '+ outcome: Optional[UnfitOutcome]',
                           '+ unit_ref: Optional[str]', '+ serial_no: Optional[str]', '+ note: str'],
  ['+ advance(to: ReturnStage) None', '+ refund_amount() Decimal'])
C('Refund', 'Entity', ['+ amount: Decimal', '+ includes_delivery: bool', '+ status: RefundStatus', '+ gateway_ref: Optional[str]', '+ approved_by: Optional[User]'],
  ['+ needs_approval(limit: Decimal) bool', '+ approve(manager: User) None'])
ENUMS = [('OrderChannel', ['ONLINE', 'IN_STORE']),
         ('OrderStatus', ['PAID', 'PICKING', 'PACKED', 'PARTLY_DESPATCHED', 'DESPATCHED', 'DELIVERED', 'CANCELLED']),
         ('LineStatus', ['RESERVED', 'BACK_ORDERED', 'PICKED', 'PACKED', 'DESPATCHED', 'DELIVERED', 'CANCELLED', 'UNOBTAINABLE']),
         ('DeliveryMethod', ['NEXT_DAY', 'THREE_DAY', 'ONE_WEEK']),
         ('ParcelStatus', ['OPEN', 'PACKED', 'BOOKED', 'DESPATCHED', 'IN_TRANSIT', 'OUT_FOR_DELIVERY', 'DELIVERED', 'FAILED']),
         ('ReturnReason', ['FAULTY', 'DAMAGED_IN_TRANSIT', 'WRONG_ITEM', 'CHANGED_MIND']),
         ('ReturnStage', ['REQUESTED', 'RECEIVED', 'INSPECTION', 'REFUND', 'REPACKAGING', 'RETURNED_TO_STOCK', 'CLOSED']),
         ('Grade', ['RESELLABLE', 'NEEDS_REPACKAGING', 'UNFIT']), ('UnfitOutcome', ['DISCARD', 'REPRICE']),
         ('RefundStatus', ['PENDING_APPROVAL', 'ISSUED', 'FAILED']), ('Channel', ['EMAIL', 'SMS']), ('Frequency', ['INSTANT', 'DAILY_DIGEST']),
         ('OrderEventType', ['CONFIRMED', 'DESPATCHED', 'OUT_FOR_DELIVERY', 'DELIVERED', 'DELAYED', 'CANCELLED', 'BACK_ORDER_RESERVED', 'RETURN_UPDATE'])]
for n, v in ENUMS:
    C(n, 'Enumeration', v)
ORD_IMPLS = dict(IMPLS)

# ---------------- layout (all on the G grid) ----------------
def place(n, x, y): B[n]['x'], B[n]['y'] = int(round(x / G) * G), int(round(y / G) * G)
def cx(n): return B[n]['x'] + B[n]['w'] / 2
def right(n): return B[n]['x'] + B[n]['w']
def bottom(n): return B[n]['y'] + B[n]['h']
def row_h(ns): return max(B[n]['h'] for n in ns)


WIDE = {'SpecFieldDTO': 12 * G}  # room for the multiplicities on the composition before it


def align_row(pairs, y, gap=4 * G):
    last = -1e9
    for n, a in pairs:
        g = max(gap, WIDE.get(n, 0))
        anchor = cx(a) if isinstance(a, str) else a
        place(n, max(anchor - B[n]['w'] / 2, last + g), y)
        last = right(n)


def group(names, centre, gap=4 * G):
    """Anchors that centre a run of boxes on one x."""
    tot = sum(B[n]['w'] for n in names) + sum(max(gap, WIDE.get(n, 0)) for n in names[1:])
    sx, out = centre - tot / 2, []
    for i, n in enumerate(names):
        if i:
            sx += max(gap, WIDE.get(n, 0))
        out.append((n, sx + B[n]['w'] / 2))
        sx += B[n]['w']
    return out


INV_R3 = ['CatalogueService', 'StockService', 'ReceivingService', 'AdjustmentService', 'ReportService', 'SupplierService',
          'RestockService', 'ReservationService']
CON_R3 = ['StockEventListener', 'StockReturn', 'ProductCatalogue', 'StockReservation']
ORD_R3 = ['CustomerService', 'CheckoutService', 'OrderService', 'FulfilmentService', 'ShippingService', 'ReturnsService',
          'NotificationService', 'OrderEventListener', 'OrderReportService']
R3 = INV_R3 + CON_R3 + ORD_R3
x = 7 * G
for n in R3:
    if n in (CON_R3[0], ORD_R3[0]):
        x += 8 * G  # wider channels at the seams between the modules and the contracts
    if n == 'OrderEventListener':
        x += 6 * G  # room for the 'implements' label from NotificationService
    place(n, x, 0)
    x += B[n]['w'] + 5 * G
R1 = [('ProductViews', 'CatalogueService'), ('StockViews', 'StockService'), ('ReceivingViews', 'ReceivingService'),
      ('AdjustmentViews', 'AdjustmentService'), ('DashboardView', 'ReportService'), ('SupplierViews', 'SupplierService'),
      ('PurchaseOrderViews', 'RestockService'),
      ('CustomerViews', 'CustomerService'), ('ShopViews', 'CheckoutService'), ('OrderViews', 'OrderService'),
      ('FulfilmentViews', 'FulfilmentService'), ('ShippingViews', 'ShippingService'), ('ReturnViews', 'ReturnsService'),
      ('OrdersDashboardView', 'OrderReportService')]
R2 = ([('StockEventPublisher', 'StockEventListener')] +
      group(['SkuDTO', 'CatalogueQuery', 'ProductTypeDTO', 'SpecFieldDTO'], cx('ProductCatalogue')) +
      group(['ReservationResult', 'AllocationDTO'], cx('StockReservation')) +
      [('Quote', cx('CheckoutService') + 120), ('OrderEvent', cx('OrderEventListener') - 330), ('OrderEventPublisher', 'OrderEventListener')])
TOP = 8 * G
align_row(R1, TOP)
pres = (TOP - 5 * G, TOP + row_h([p[0] for p in R1]) + 4 * G)
y_r2 = pres[1] + 4 * G
align_row(R2, y_r2)
y_r3 = y_r2 + row_h([p[0] for p in R2]) + 16 * G
for n in R3:
    B[n]['y'] = y_r3

# entity clusters, one per module, under that module's services
INV_GRID = {
    -2: {'A': ['SpecKind', 'SpecField'], 'B': ['ProductType']},
    -1: {'A': ['ShippingMode'], 'B': ['ProductCategory', 'Brand'], 'C': ['TrustGroup'], 'D': ['POStatus']},
    0: {'A': ['HandlingRule'], 'B': ['Product'], 'C': ['Supplier'], 'D': ['PurchaseOrder']},
    1: {'A': ['StandardRule', 'FragileRule', 'BatteryRule'], 'B': ['Sku'], 'C': ['SupplierSku'], 'D': ['PurchaseOrderLine'], 'E': ['TrackingMethod']},
    2: {'A': ['CycleCount'], 'B': ['StockUnit'], 'C': ['Allocation'], 'D': ['Reservation'], 'E': ['ReservationStatus']},
    3: {'A': ['CountLine'], 'B': ['BatchStock', 'SerialisedStock'], 'C': ['StockMovement'], 'D': ['StockStatus'], 'E': ['MovementType']},
    4: {'A': ['CountStatus'], 'C': ['AdjustmentReason']},
}
ORD_GRID = {
    -1: {'A': ['OrderEventType'], 'B': ['DeliveryMethod'], 'C': ['OrderChannel'], 'D': ['ParcelStatus'], 'E': ['ReturnReason']},
    0: {'A': ['Customer'], 'B': ['Basket'], 'C': ['Order'], 'D': ['PickList'], 'E': ['ReturnRequest']},
    1: {'A': ['Address', 'NotificationPreference'], 'B': ['BasketLine'], 'C': ['OrderLine'], 'D': ['PickLine'], 'E': ['ReturnLine']},
    2: {'A': ['NotificationRecord'], 'B': ['DeliveryRate'], 'C': ['Payment', 'StatusChange'], 'D': ['Parcel'], 'E': ['Refund', 'RefundStatus']},
    3: {'A': ['Channel', 'Frequency'], 'C': ['OrderStatus', 'LineStatus'], 'D': ['ParcelItem'], 'E': ['ReturnStage', 'Grade', 'UnfitOutcome']},
}
y_ent = y_r3 + row_h(R3) + 16 * G


def lay_grid(grid, x_left, x_right, top, RG):
    IG = 5 * G
    cellw = lambda ns: sum(B[n]['w'] for n in ns) + IG * (len(ns) - 1)
    cols = sorted({c for cs in grid.values() for c in cs})
    colw = {c: max(cellw(cs[c]) for cs in grid.values() if c in cs) for c in cols}
    CG = max(12 * G, int((x_right - x_left - sum(colw.values())) / (len(cols) - 1) // G) * G)
    total = sum(colw.values()) + CG * (len(cols) - 1)
    colx, xx = {}, (x_left + x_right) / 2 - total / 2
    for c in cols:
        colx[c] = xx
        xx += colw[c] + CG
    yy, rowy = top, {}
    for r in sorted(grid):
        rowy[r] = yy
        yy += max(max(B[n]['h'] for n in ns) for ns in grid[r].values()) + RG
    for r, cs in grid.items():
        for c, ns in cs.items():
            sx = colx[c] + (colw[c] - cellw(ns)) / 2
            for n in ns:
                place(n, sx, rowy[r])
                sx += B[n]['w'] + IG
    return [n for cs in grid.values() for ns in cs.values() for n in ns]


ENT = lay_grid(INV_GRID, B[INV_R3[0]]['x'], right(INV_R3[-1]), y_ent, 12 * G)
ENT += lay_grid(ORD_GRID, B[ORD_R3[0]]['x'], right(ORD_R3[-1]), y_ent, 10 * G)
dom = (pres[1], max(bottom(n) for n in ENT) + 5 * G)

# data and integration band: interfaces, then their implementations underneath
y_r4 = dom[1] + 16 * G
R4 = sorted([('StockRepository', cx('StockUnit')), ('ProductRepository', cx('Product') + 260), ('MovementLog', cx('StockMovement')),
             ('SupplierRepository', cx('Supplier') + 300), ('PurchaseOrderRepository', cx('PurchaseOrder') + 200),
             ('NotificationLog', cx('NotificationRecord') - 150), ('CustomerRepository', cx('Customer') + 260), ('BasketRepository', cx('Basket')),
             ('OrderRepository', cx('Order')), ('PaymentGateway', cx('Payment') + 250), ('CourierGateway', cx('Parcel')),
             ('Booking', cx('Parcel') + 420), ('TrackingUpdate', cx('Parcel') + 620), ('ReturnRepository', cx('ReturnRequest')),
             ('Notifier', cx('ReturnRequest') + 500)], key=lambda p: p[1])
align_row(R4, y_r4, gap=6 * G)
y_r5 = y_r4 + row_h([p[0] for p in R4]) + 10 * G
IMPLS = {r: ['Django' + r] for r in INV_REPOS}
IMPLS.update(ORD_IMPLS)
R5 = []
for n, _ in R4:
    impl = IMPLS.get(n, [])
    tot = sum(B[i]['w'] for i in impl) + 4 * G * (len(impl) - 1)
    sx = cx(n) - tot / 2
    for i in impl:
        R5.append((i, sx + B[i]['w'] / 2))
        sx += B[i]['w'] + 4 * G
align_row(R5, y_r5, gap=4 * G)
LEG = dict(x=7 * G + 2 * G, y=y_r4, w=62 * G, h=17 * G)
if LEG['x'] + LEG['w'] + 6 * G > min(B[n]['x'] for n, _ in R4 + R5):  # no room beside the repositories: put it underneath
    LEG['y'] = y_r5 + row_h([p[0] for p in R5]) + 6 * G
dat = (dom[1], max(LEG['y'] + LEG['h'], max(bottom(n) for n, _ in R5)) + 5 * G)
W = up(max(max(right(n) for n in B), LEG['x'] + LEG['w']) + 7 * G)
H = up(dat[1] + 3 * G)
MODS = [('Inventory (Module 2)', B[INV_R3[0]]['x'], right(INV_R3[-1])),
        ('Contracts (contracts/): the only link between the modules', B[CON_R3[0]]['x'], right(CON_R3[-1])),
        ('Orders (Module 1)', B[ORD_R3[0]]['x'], right(ORD_R3[-1]))]

CAPS = []  # module captions along the top of the Presentation band: (text, x0, y0, x1, y1)
for text, a, b in MODS:
    tw = len(text) * 8.6
    CAPS.append((text, (a + b) / 2 - tw / 2, pres[0] + 6, (a + b) / 2 + tw / 2, pres[0] + 30))

placed = [n for n in B if B[n]['y'] or n in R3]
assert len(placed) == len(B), set(B) - set(placed)
for a in B:  # sanity: overlaps
    for b in B:
        if a < b:
            A_, B_ = B[a], B[b]
            if A_['x'] < B_['x'] + B_['w'] and B_['x'] < A_['x'] + A_['w'] and A_['y'] < B_['y'] + B_['h'] and B_['y'] < A_['y'] + A_['h']:
                print('OVERLAP', a, b)

# ---------------- edges ----------------
EDGES = []


def e(kind, s, d, label=None, m1=None, m2=None, ss=None, ds=None):
    assert s in B and d in B, (s, d)
    EDGES.append(dict(kind=kind, s=s, d=d, label=label, m1=m1, m2=m2, ss=ss, ds=ds))


LR = ['left', 'right']
for v, s in R1:
    e('uses', v, s, 'uses', ss=['bottom'], ds=['top'])

# contracts: who implements them (Inventory) and who calls them (Orders)
e('impl', 'CatalogueService', 'ProductCatalogue', 'implements')
e('impl', 'ReservationService', 'StockReservation', 'implements')
e('impl', 'ReservationService', 'StockReturn', 'implements')
e('impl', 'RestockService', 'StockEventListener', 'implements')
e('impl', 'OrderService', 'StockEventListener', 'implements')
e('aggr', 'StockEventPublisher', 'StockEventListener', 'notifies', m1='1', m2='0..*', ss=['bottom'], ds=['top'])
for s in ['ReceivingService', 'ReservationService']:
    e('uses', s, 'StockEventPublisher', 'uses', ss=['top'], ds=['bottom', 'left'])
for d in ['SkuDTO', 'CatalogueQuery', 'ProductTypeDTO']:
    e('uses', 'ProductCatalogue', d, 'uses', ss=['top'], ds=['bottom'])
e('comp', 'ProductTypeDTO', 'SpecFieldDTO', None, '1', '0..*', ss=LR, ds=LR)
for d in ['ReservationResult', 'AllocationDTO']:
    e('uses', 'StockReservation', d, 'uses', ss=['top'], ds=['bottom'])
e('uses', 'CheckoutService', 'ProductCatalogue', 'uses')
e('uses', 'CheckoutService', 'StockReservation', 'uses')
e('uses', 'OrderService', 'StockReservation', 'uses')
e('uses', 'FulfilmentService', 'StockReservation', 'uses')
e('uses', 'ShippingService', 'StockReservation', 'uses')
e('uses', 'ReturnsService', 'StockReturn', 'uses')

# ---- Inventory
for s, d in [('CatalogueService', 'ProductRepository'), ('StockService', 'StockRepository'), ('ReceivingService', 'PurchaseOrderRepository'),
             ('ReceivingService', 'StockRepository'), ('ReceivingService', 'MovementLog'), ('AdjustmentService', 'StockRepository'),
             ('AdjustmentService', 'MovementLog'), ('SupplierService', 'SupplierRepository'), ('RestockService', 'PurchaseOrderRepository'),
             ('RestockService', 'SupplierRepository'), ('ReservationService', 'StockRepository'), ('ReservationService', 'MovementLog'),
             ('ReportService', 'StockRepository'), ('ReportService', 'MovementLog'), ('ReportService', 'PurchaseOrderRepository')]:
    e('uses', s, d, 'uses', ss=['bottom'], ds=['top'])
for s, d in [('CatalogueService', 'Product'), ('CatalogueService', 'Sku'), ('CatalogueService', 'ProductType'), ('CatalogueService', 'Brand'),
             ('StockService', 'StockUnit'), ('ReceivingService', 'PurchaseOrder'), ('ReceivingService', 'StockUnit'),
             ('AdjustmentService', 'CycleCount'), ('AdjustmentService', 'StockMovement'), ('SupplierService', 'Supplier'),
             ('SupplierService', 'SupplierSku'), ('RestockService', 'PurchaseOrder'), ('RestockService', 'Sku'), ('RestockService', 'SupplierSku'),
             ('ReservationService', 'Reservation'), ('ReservationService', 'StockUnit'), ('ReportService', 'StockMovement'),
             ('ReportService', 'Sku'), ('ReportService', 'PurchaseOrder')]:
    e('uses', s, d, 'uses', ss=['bottom'])
for s, d in [('ProductRepository', 'Product'), ('ProductRepository', 'Sku'), ('ProductRepository', 'ProductType'), ('ProductRepository', 'Brand'),
             ('StockRepository', 'StockUnit'), ('StockRepository', 'Reservation'), ('StockRepository', 'CycleCount'),
             ('SupplierRepository', 'Supplier'), ('SupplierRepository', 'SupplierSku'), ('PurchaseOrderRepository', 'PurchaseOrder'),
             ('MovementLog', 'StockMovement')]:
    e('uses', s, d, 'uses', ss=['top'])
e('comp', 'Product', 'Sku', 'variants', '1', '1..*')
e('assoc', 'Product', 'ProductType', 'type', '0..*', '1')
e('assoc', 'Product', 'Brand', None, '0..*', '0..1')
e('comp', 'ProductType', 'SpecField', 'spec fields', '1', '0..*')
e('dep', 'Product', 'HandlingRule', 'category selects')
for r in ['StandardRule', 'FragileRule', 'BatteryRule']:
    e('inherit', r, 'HandlingRule', ss=['top'], ds=['bottom'])
e('assoc', 'Supplier', 'SupplierSku', None, '1', '0..*')
e('assoc', 'SupplierSku', 'Sku', None, '0..*', '1')
e('assoc', 'PurchaseOrder', 'Supplier', None, '0..*', '1')
e('comp', 'PurchaseOrder', 'PurchaseOrderLine', None, '1', '1..*')
e('assoc', 'PurchaseOrderLine', 'Sku', None, '0..*', '1')
e('assoc', 'Reservation', 'Sku', None, '0..*', '1')
e('assoc', 'Sku', 'StockUnit', 'stock', '1', '0..*')
e('comp', 'Reservation', 'Allocation', None, '1', '1..*')
e('assoc', 'Allocation', 'StockUnit', None, '0..*', '1')
for r in ['BatchStock', 'SerialisedStock']:
    e('inherit', r, 'StockUnit', ss=['top'], ds=['bottom'])
e('assoc', 'StockMovement', 'StockUnit', None, '0..*', '1')
e('comp', 'CycleCount', 'CountLine', None, '1', '1..*')
e('assoc', 'CountLine', 'Sku', None, '0..*', '1')
for s, d in [('Product', 'ProductCategory'), ('Sku', 'TrackingMethod'), ('StockUnit', 'StockStatus'), ('StockMovement', 'MovementType'),
             ('StockMovement', 'AdjustmentReason'), ('Reservation', 'ReservationStatus'), ('Supplier', 'TrustGroup'), ('PurchaseOrder', 'POStatus'),
             ('CycleCount', 'CountStatus'), ('HandlingRule', 'ShippingMode'), ('SpecField', 'SpecKind')]:
    e('dep', s, d)

# ---- Orders
e('uses', 'FulfilmentService', 'OrderService', 'uses', ss=['top', 'bottom'], ds=['top', 'bottom'])
e('uses', 'CheckoutService', 'Quote', 'uses', ss=['top'], ds=['bottom'])
e('impl', 'NotificationService', 'OrderEventListener', 'implements', ss=LR, ds=LR)
e('aggr', 'OrderEventPublisher', 'OrderEventListener', 'notifies', m1='1', m2='0..*', ss=['bottom'], ds=['top'])
e('uses', 'OrderEventListener', 'OrderEvent', 'uses', ss=['top'], ds=['bottom', 'right'])
for s in ['CheckoutService', 'OrderService', 'ShippingService', 'ReturnsService']:
    e('uses', s, 'OrderEventPublisher', 'uses', ss=['top'], ds=['bottom', 'left'])
for s, d in [('CustomerService', 'CustomerRepository'), ('CheckoutService', 'BasketRepository'), ('CheckoutService', 'OrderRepository'),
             ('CheckoutService', 'PaymentGateway'), ('OrderService', 'OrderRepository'), ('OrderService', 'PaymentGateway'),
             ('FulfilmentService', 'OrderRepository'), ('ShippingService', 'OrderRepository'), ('ShippingService', 'CourierGateway'),
             ('ReturnsService', 'ReturnRepository'), ('ReturnsService', 'OrderRepository'), ('ReturnsService', 'PaymentGateway'),
             ('NotificationService', 'CustomerRepository'), ('NotificationService', 'NotificationLog'), ('NotificationService', 'Notifier'),
             ('OrderReportService', 'OrderRepository'), ('OrderReportService', 'ReturnRepository')]:
    e('uses', s, d, 'uses', ss=['bottom'], ds=['top'])
for s, d in [('CustomerService', 'Customer'), ('CheckoutService', 'Basket'), ('CheckoutService', 'Order'), ('OrderService', 'Order'),
             ('FulfilmentService', 'PickList'), ('FulfilmentService', 'Parcel'), ('ShippingService', 'Parcel'), ('ReturnsService', 'ReturnRequest'),
             ('NotificationService', 'NotificationRecord'), ('OrderReportService', 'Order'), ('OrderReportService', 'ReturnRequest')]:
    e('uses', s, d, 'uses', ss=['bottom'])
for s, d in [('CustomerRepository', 'Customer'), ('BasketRepository', 'Basket'), ('OrderRepository', 'Order'), ('OrderRepository', 'PickList'),
             ('OrderRepository', 'Parcel'), ('OrderRepository', 'DeliveryRate'), ('ReturnRepository', 'ReturnRequest'),
             ('NotificationLog', 'NotificationRecord')]:
    e('uses', s, d, 'uses', ss=['top'])
for iface, impls in IMPLS.items():
    for i in impls:
        e('impl', i, iface, 'implements' if len(impls) == 1 else None, ss=['top'], ds=['bottom'])
e('uses', 'CourierGateway', 'Booking', 'uses', ss=LR, ds=LR)
e('uses', 'CourierGateway', 'TrackingUpdate', 'uses', ss=['bottom', 'right'], ds=['bottom', 'left'])
e('comp', 'Customer', 'Address', None, '1', '1..*')
e('comp', 'Customer', 'NotificationPreference', None, '1', '1')
e('assoc', 'NotificationRecord', 'Customer', None, '0..*', '1')
e('assoc', 'Basket', 'Customer', None, '0..1', '1')
e('comp', 'Basket', 'BasketLine', None, '1', '0..*')
e('assoc', 'Order', 'Customer', None, '0..*', '1')
e('comp', 'Order', 'OrderLine', None, '1', '1..*')
e('comp', 'Order', 'Payment', None, '1', '1')
e('assoc', 'StatusChange', 'Order', 'history', '0..*', '1')
e('comp', 'PickList', 'PickLine', None, '1', '1..*')
e('assoc', 'PickLine', 'OrderLine', None, '0..*', '1')
e('comp', 'Order', 'Parcel', 'parcels', '1', '0..*')
e('comp', 'Parcel', 'ParcelItem', None, '1', '1..*')
e('assoc', 'ParcelItem', 'OrderLine', None, '0..*', '1')
e('assoc', 'ReturnRequest', 'Order', None, '0..*', '1')
e('comp', 'ReturnRequest', 'ReturnLine', None, '1', '1..*')
e('assoc', 'ReturnLine', 'OrderLine', None, '0..*', '1')
e('assoc', 'ReturnLine', 'Refund', None, '1', '0..1')
e('assoc', 'Refund', 'Payment', None, '0..*', '1')
for s, d in [('Order', 'OrderChannel'), ('Order', 'OrderStatus'), ('Order', 'DeliveryMethod'), ('OrderLine', 'LineStatus'), ('Parcel', 'ParcelStatus'),
             ('ReturnLine', 'ReturnReason'), ('ReturnLine', 'ReturnStage'), ('ReturnLine', 'Grade'), ('ReturnLine', 'UnfitOutcome'),
             ('Refund', 'RefundStatus'), ('NotificationPreference', 'Channel'), ('NotificationPreference', 'Frequency'),
             ('NotificationPreference', 'OrderEventType'), ('DeliveryRate', 'DeliveryMethod')]:
    e('dep', s, d)

# ---------------- router ----------------
NX, NY = W // G + 1, H // G + 1
blocked = bytearray(NX * NY)
RECTS = {n: (b['x'] // G, b['y'] // G, (b['x'] + b['w']) // G, (b['y'] + b['h']) // G) for n, b in B.items()}
RECTS['__legend'] = (LEG['x'] // G, LEG['y'] // G, (LEG['x'] + LEG['w']) // G, (LEG['y'] + LEG['h']) // G)
for k, (t, x0c, y0c, x1c, y1c) in enumerate(CAPS):
    RECTS[f'__cap{k}'] = (int(x0c // G), int(y0c // G), int(x1c // G) + 1, int(y1c // G) + 1)
for (a0, b0, a1, b1) in RECTS.values():
    for j in range(b0, b1 + 1):
        for i in range(a0, a1 + 1):
            blocked[j * NX + i] = 1
halo = bytearray(NX * NY)  # the ring of cells hugging each box
for (a0, b0, a1, b1) in RECTS.values():
    for j in range(max(b0 - 1, 0), min(b1 + 2, NY)):
        for i in range(max(a0 - 1, 0), min(a1 + 2, NX)):
            if not blocked[j * NX + i]:
                halo[j * NX + i] = 1
DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]  # E S W N
OUTW = {'right': 0, 'bottom': 1, 'left': 2, 'top': 3}
segU = {}   # (idx, axis) -> set(eid)   axis 0 = to idx+1, 1 = to idx+NX
nodeU = {}  # idx -> [set horiz eids, set vert eids, set bend eids]
portU = {}  # idx -> eid


def ports(name, side):
    a0, b0, a1, b1 = RECTS[name]
    if side in ('top', 'bottom'):
        j = b0 if side == 'top' else b1
        mid = (a0 + a1) / 2
        return [(j * NX + i, abs(i - mid)) for i in range(a0 + 1, a1)]
    i = a0 if side == 'left' else a1
    mid = (b0 + b1) / 2
    return [(j * NX + i, abs(j - mid)) for j in range(b0 + 1, b1)]


def others(s, sib):
    return bool(s) and any(x not in sib for x in s)


def route(eid, ed, sib, shared_target):
    sides_s = ed['ss'] or ['top', 'bottom', 'left', 'right']
    sides_d = ed['ds'] or ['top', 'bottom', 'left', 'right']
    a0, b0, a1, b1 = RECTS[ed['d']]
    tgt = {}
    for sd in sides_d:
        for p, off in ports(ed['d'], sd):
            if shared_target is not None and p != shared_target:
                continue
            if p in portU and portU[p] not in sib:
                continue
            tgt[p] = ((OUTW[sd] + 2) % 4, off)
    heap, g, par = [], {}, {}
    for sd in sides_s:
        dv = OUTW[sd]
        for p, off in ports(ed['s'], sd):
            if p in portU:
                continue
            st = p + DIRS[dv][0] + DIRS[dv][1] * NX
            if blocked[st]:
                continue
            k = st * 4 + dv
            c = 1 + 0.35 * off
            if c < g.get(k, 1e18):
                g[k] = c
                par[k] = ('P', p)
                heapq.heappush(heap, (c, c, k))

    def h(idx):
        i, j = idx % NX, idx // NX
        return max(a0 - i, 0, i - a1) + max(b0 - j, 0, j - b1)
    best = None
    while heap:
        f, c, k = heapq.heappop(heap)
        if c > g.get(k, 1e18) or (best and f >= best[0]):
            continue
        idx, d = divmod(k, 4)
        if idx in tgt:
            best = (c, k)
            break
        i, j = idx % NX, idx // NX
        nu = nodeU.get(idx)
        for nd in range(4):
            if nd == (d + 2) % 4:
                continue
            ni, nj = i + DIRS[nd][0], j + DIRS[nd][1]
            if not (0 <= ni < NX and 0 <= nj < NY):
                continue
            nb = nj * NX + ni
            if nb in tgt:
                if nd != tgt[nb][0]:
                    continue
            elif blocked[nb]:
                continue
            cost = 1.0
            if nd != d:
                cost += 6
                if nu and (others(nu[0], sib) or others(nu[1], sib)):
                    cost += 40
            sk = (min(idx, nb), 0 if nd in (0, 2) else 1)
            if others(segU.get(sk), sib):
                cost += 400  # running along another line: almost never worth it
            if halo[nb]:
                cost += 4
            if nd in (0, 2):  # horizontal step: another horizontal line one cell above or below?
                for nn in (nb - NX, nb + NX):
                    q_ = nodeU.get(nn)
                    if q_ and others(q_[0], sib): cost += 2.5
            else:
                for nn in (nb - 1, nb + 1):
                    q_ = nodeU.get(nn)
                    if q_ and others(q_[1], sib): cost += 2.5
            nnu = nodeU.get(nb)
            if nnu:
                if nd in (0, 2) and others(nnu[1], sib): cost += 3
                if nd in (1, 3) and others(nnu[0], sib): cost += 3
                if others(nnu[2], sib): cost += 30
            if nb in tgt:
                cost += 0.35 * tgt[nb][1]
            nk = nb * 4 + nd
            nc = c + cost
            if nc < g.get(nk, 1e18):
                g[nk] = nc
                par[nk] = k
                heapq.heappush(heap, (nc + h(nb), nc, nk))
    if not best:
        print('NO ROUTE', ed['s'], ed['d'])
        return None
    k = best[1]
    path = []
    while True:
        path.append(k // 4)
        pk = par[k]
        if isinstance(pk, tuple):
            path.append(pk[1])
            break
        k = pk
    path.reverse()
    # mark usage
    portU[path[0]] = eid
    portU[path[-1]] = eid
    for a, b in zip(path, path[1:]):
        sk = (min(a, b), 0 if abs(a - b) == 1 else 1)
        segU.setdefault(sk, set()).add(eid)
    for t in range(1, len(path) - 1):
        a, m, b = path[t - 1], path[t], path[t + 1]
        nu = nodeU.setdefault(m, [set(), set(), set()])
        h1, h2 = abs(m - a) == 1, abs(b - m) == 1
        if h1 and h2: nu[0].add(eid)
        elif not h1 and not h2: nu[1].add(eid)
        else: nu[2].add(eid); nu[0].add(eid); nu[1].add(eid)
    pts = [((p % NX) * G, (p // NX) * G) for p in path]
    out = [pts[0]]
    for q in range(1, len(pts) - 1):
        a, m, b = out[-1], pts[q], pts[q + 1]
        if (a[0] == m[0] == b[0]) or (a[1] == m[1] == b[1]):
            continue
        out.append(m)
    out.append(pts[-1])
    return out


def trunk(ed):
    """Arrows that share one trunk and one arrowhead: subclasses, and the several adapters of one port."""
    return ed['kind'] == 'inherit' or (ed['kind'] == 'impl' and len(IMPLS.get(ed['d'], [])) > 1 and ed['s'] in IMPLS[ed['d']])


t0 = time.time()
order = sorted(range(len(EDGES)), key=lambda i: (abs(cx(EDGES[i]['s']) - cx(EDGES[i]['d'])) + abs(B[EDGES[i]['s']]['y'] - B[EDGES[i]['d']]['y'])))
inh_port = {}
for i in order:
    ed = EDGES[i]
    sib = {i}
    shared = None
    if trunk(ed):
        sib = {j for j, x in enumerate(EDGES) if trunk(x) and x['kind'] == ed['kind'] and x['d'] == ed['d']}
        shared = inh_port.get(ed['d'])
    ed['pts'] = route(i, ed, sib, shared)
    if trunk(ed) and ed['pts']:
        p = ed['pts'][-1]
        inh_port[ed['d']] = (p[1] // G) * NX + p[0] // G
print('routed', len(EDGES), 'edges in %.1fs' % (time.time() - t0), 'size', W, H)


# ---------------- checks: no two lines may run along the same grid segment ----------------
sib_of = {}
for i, ed in enumerate(EDGES):
    if trunk(ed):  # arrows to one parent share a trunk on purpose
        sib_of[i] = frozenset(j for j, x in enumerate(EDGES) if trunk(x) and x['kind'] == ed['kind'] and x['d'] == ed['d'])
    else:
        sib_of[i] = frozenset([i])
shared = set()
for sk, us in segU.items():
    us = list(us)
    for a_ in range(len(us)):
        for b_ in range(a_ + 1, len(us)):
            if us[b_] not in sib_of[us[a_]]:
                shared.add((min(us[a_], us[b_]), max(us[a_], us[b_])))
for a_, b_ in sorted(shared):
    print('SHARED SEGMENT', EDGES[a_]['s'], '->', EDGES[a_]['d'], '|', EDGES[b_]['s'], '->', EDGES[b_]['d'])

# ---------------- labels: on their own line, clear of boxes, other labels and other lines ----------------
LABELS = []
FS = 12
boxes_px = ([(b['x'], b['y'], b['x'] + b['w'], b['y'] + b['h']) for b in B.values()] +
            [(LEG['x'], LEG['y'], LEG['x'] + LEG['w'], LEG['y'] + LEG['h'])] + [c[1:] for c in CAPS])
SEGS = [(i, p, q) for i, ed in enumerate(EDGES) if ed['pts'] for p, q in zip(ed['pts'], ed['pts'][1:])]


def hits_rect(r, items):
    return any(r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3] for q in items)


def hits_line(r, own):
    for i, p, q in SEGS:
        if i == own:
            continue
        x0_, x1_ = min(p[0], q[0]), max(p[0], q[0])
        y0_, y1_ = min(p[1], q[1]), max(p[1], q[1])
        if x0_ <= r[2] and r[0] <= x1_ and y0_ <= r[3] and r[1] <= y1_:
            return True
    return False


def text_w(s, fs=FS): return len(s) * fs * 0.56 + 8


def mult_spots(i, ed):
    """Multiplicities: just off each end, beside the line, clear of other lines, boxes and each other."""
    out = []
    for m, (p, q) in (('m1', ed['pts'][:2]), ('m2', ed['pts'][::-1][:2])):
        if not ed[m]:
            continue
        tw = text_w(ed[m]) - 6
        dx, dy = q[0] - p[0], q[1] - p[1]
        cands = []
        for off in (18, 34, 50):
            if dx:
                sgn = 1 if dx > 0 else -1
                tx, anchor = p[0] + sgn * off, ('start' if sgn > 0 else 'end')
                cands += [(tx, p[1] - 5, anchor), (tx, p[1] + 15, anchor)]
            else:
                sgn = 1 if dy > 0 else -1
                ty = p[1] + sgn * (off + 2) + (4 if sgn > 0 else 0)
                cands += [(p[0] + 6, ty, 'start'), (p[0] - 6, ty, 'end')]
        pick = None
        for tx, ty, a_ in cands:
            x0r = tx if a_ == 'start' else tx - tw
            r = (x0r - 1, ty - 11, x0r + tw + 1, ty + 2)
            if not hits_line(r, i) and not hits_rect(r, boxes_px + MULT_RECTS):
                pick = (tx, ty, a_, r)
                break
        if pick is None:
            tx, ty, a_ = cands[0]
            x0r = tx if a_ == 'start' else tx - tw
            pick = (tx, ty, a_, (x0r, ty - 11, x0r + tw, ty + 2))
            print('MULTIPLICITY CROWDED', ed['s'], ed['d'], ed[m])
        MULT_RECTS.append(pick[3])
        out.append((ed[m], pick[0], pick[1], pick[2], p))
    return out


MULT_RECTS = []
MULTS = {i: mult_spots(i, ed) for i, ed in enumerate(EDGES) if ed['pts']}


for i, ed in enumerate(EDGES):
    if not ed['label'] or not ed['pts']:
        continue
    tw, th = text_w(ed['label']), FS + 4
    segs = sorted(zip(ed['pts'], ed['pts'][1:]), key=lambda s: -(abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1])))
    spot = fallback = None
    for strict in (True, False):
        for p, q in segs:
            for t in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88):
                lx, ly = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
                r = (lx - tw / 2, ly - th / 2, lx + tw / 2, ly + th / 2)
                ends = (ed['pts'][0], ed['pts'][-1])
                if any(abs(lx - ex) + abs(ly - ey) < tw / 2 + 26 for ex, ey in ends):
                    continue
                if hits_rect(r, boxes_px + MULT_RECTS + [l[2] for l in LABELS]):
                    continue
                if strict and hits_line(r, i):
                    continue
                spot = (lx, ly, r)
                break
            if spot:
                break
        if spot:
            break
    if not spot:
        p, q = segs[0]
        lx, ly = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        spot = (lx, ly, (lx - tw / 2, ly - th / 2, lx + tw / 2, ly + th / 2))
        print('LABEL ON A BOX', ed['s'], ed['d'])
    elif hits_line(spot[2], i):
        print('LABEL ON A LINE', ed['s'], '->', ed['d'], ed['label'])
    LABELS.append((ed, (spot[0], spot[1]), spot[2]))


# ---------------- SVG ----------------
BANDS = [(pres, 'Presentation Layer', '#fffdf3'), (dom, 'Domain Layer', '#f7faff'), (dat, 'Data Layer', '#f5fbf9')]
o = []
A = o.append
A(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
A('''<defs>
<marker id="open" viewBox="0 0 14 14" refX="13" refY="7" markerWidth="14" markerHeight="14" markerUnits="userSpaceOnUse" orient="auto"><path d="M1,1 L13,7 L1,13" fill="none" stroke="#000" stroke-width="1"/></marker>
<marker id="tri" viewBox="0 0 16 16" refX="15" refY="8" markerWidth="16" markerHeight="16" markerUnits="userSpaceOnUse" orient="auto"><path d="M1,1 L15,8 L1,15 z" fill="#fff" stroke="#000" stroke-width="1"/></marker>
<marker id="dfill" viewBox="0 0 20 12" refX="1" refY="6" markerWidth="20" markerHeight="12" markerUnits="userSpaceOnUse" orient="auto"><path d="M1,6 L10,1 L19,6 L10,11 z" fill="#000" stroke="#000"/></marker>
<marker id="dhollow" viewBox="0 0 20 12" refX="1" refY="6" markerWidth="20" markerHeight="12" markerUnits="userSpaceOnUse" orient="auto"><path d="M1,6 L10,1 L19,6 L10,11 z" fill="#fff" stroke="#000"/></marker>
</defs>''')
A(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
for (y0, y1), name, fill in BANDS:
    A(f'<rect x="{2 * G}" y="{y0}" width="{W - 4 * G}" height="{y1 - y0}" fill="{fill}" stroke="#b7bec7" stroke-width="1"/>')
    A(f'<text x="{3 * G}" y="{y0 + 24}" font-size="18" font-weight="bold" fill="#5b6570">{name}</text>')
for text, x0c, y0c, x1c, y1c in CAPS:
    A(f'<text x="{(x0c + x1c) / 2}" y="{y1c - 6}" text-anchor="middle" font-size="16" font-weight="bold" fill="#5b6570">{escape(text)}</text>')
SE = {'uses': ('3 3', 'open', None), 'dep': ('3 3', 'open', None), 'impl': ('3 3', 'tri', None), 'inherit': (None, 'tri', None),
      'assoc': (None, 'open', None), 'comp': (None, None, 'dfill'), 'aggr': (None, None, 'dhollow')}


def pattrs(kind):
    dash, end, start = SE[kind]
    a = 'fill="none" stroke="#000" stroke-width="1"'
    if dash: a += f' stroke-dasharray="{dash}"'
    if end: a += f' marker-end="url(#{end})"'
    if start: a += f' marker-start="url(#{start})"'
    return a


for ed in EDGES:
    if ed['pts']:
        A(f'<path d="M' + ' L'.join(f'{a},{b}' for a, b in ed['pts']) + f'" {pattrs(ed["kind"])}/>')
for ed, (lx, ly), r in LABELS:
    A(f'<rect x="{r[0]}" y="{r[1]}" width="{r[2] - r[0]}" height="{r[3] - r[1]}" fill="#ffffff"/>')
    A(f'<text x="{lx}" y="{ly + 4}" text-anchor="middle" font-size="{FS}" fill="#000">{escape(ed["label"])}</text>')
for i, ed in enumerate(EDGES):
    if ed['pts']:
        for t, tx, ty, anchor, _ in MULTS[i]:
            A(f'<text x="{tx}" y="{ty}" text-anchor="{anchor}" font-size="{FS}" fill="#000">{t}</text>')


def sections(b):
    return [b['attrs']] if b['st'] == 'Enumeration' else [b['attrs'], b['methods']]


def sec_h(sec): return PAD * 2 + len(sec) * LH if sec else 10


for n, b in B.items():
    fill, sk, fc = ST[b['st']]
    x0_, y0_, w, h = b['x'], b['y'], b['w'], b['h']
    A(f'<g><rect x="{x0_}" y="{y0_}" width="{w}" height="{h}" fill="{fill}" stroke="{sk}" stroke-width="1"/>')
    A(f'<text x="{x0_ + w / 2}" y="{y0_ + 15}" text-anchor="middle" font-size="10" font-style="italic" fill="{fc}">'
      f'&lt;&lt;{SHOWN.get(b["st"], b["st"])}&gt;&gt;</text>')
    it = ' font-style="italic"' if b['st'] in ('Abstract', 'Interface') else ''
    A(f'<text x="{x0_ + w / 2}" y="{y0_ + 31}" text-anchor="middle" font-size="12" font-weight="bold"{it} fill="{fc}">{escape(n)}</text>')
    yy = y0_ + HEAD
    for sec in sections(b):
        A(f'<line x1="{x0_}" y1="{yy}" x2="{x0_ + w}" y2="{yy}" stroke="{sk}" stroke-width="1"/>')
        for jj, line in enumerate(sec):
            A(f'<text x="{x0_ + 6}" y="{yy + PAD + 11 + jj * LH}" font-size="{FS}" fill="{fc}">{escape(line)}</text>')
        yy += sec_h(sec)
    A('</g>')

# legend
lx, ly = LEG['x'], LEG['y']
LEG_LINES = [('uses', 'Uses (dependency)'), ('impl', 'Implements (realisation)'), ('inherit', 'Inheritance'),
             ('assoc', 'Association (navigable)'), ('comp', 'Composition'), ('aggr', 'Aggregation')]
LEG_BOXES = [('Boundary', 'Boundary (views, Django repositories, adapters)'), ('Control', 'Control'), ('Interface', 'Interface'),
             ('Entity', 'Entity, DTO, Abstract (name in italics)'), ('Enumeration', 'Enumeration')]
A(f'<rect x="{lx}" y="{ly}" width="{LEG["w"]}" height="{LEG["h"]}" fill="#fff" stroke="#666"/>')
A(f'<text x="{lx + 16}" y="{ly + 26}" font-size="14" font-weight="bold" fill="#000">Legend</text>')
for i, (k, t) in enumerate(LEG_LINES):
    y = ly + 52 + i * 28
    A(f'<path d="M{lx + 16},{y} L{lx + 116},{y}" {pattrs(k)}/>')
    A(f'<text x="{lx + 130}" y="{y + 4}" font-size="12" fill="#000">{t}</text>')
for i, (st, t) in enumerate(LEG_BOXES):
    fill, sk, _ = ST[st]
    x2, y2 = lx + 340, ly + 40 + i * 34
    A(f'<rect x="{x2}" y="{y2}" width="34" height="20" fill="{fill}" stroke="{sk}"/>')
    A(f'<text x="{x2 + 44}" y="{y2 + 14}" font-size="12" fill="#000">{t}</text>')
A('</svg>')
open(os.path.join(OUT, NAME + '.svg'), 'w', encoding='utf-8').write('\n'.join(o))

# ---------------- draw.io: the reference diagram's own cell styles ----------------
ids = {n: f'c{i}' for i, n in enumerate(B)}
q = lambda s: escape(s, {'"': '&quot;'})
CLS = ('swimlane;swimlaneCorners=1;fontStyle=1;align=center;verticalAlign=top;childLayout=stackLayout;horizontal=1;startSize={h};'
       'horizontalStack=0;resizeParent=1;resizeParentMax=0;resizeLast=0;collapsible=1;marginBottom=0;whiteSpace=wrap;html=1;'
       'fillColor={f};strokeColor={s};{fc}')
TXT = ('text;strokeColor={s};fillColor={f};align=left;verticalAlign=top;spacingLeft=4;spacingRight=4;overflow=hidden;rotatable=0;'
       'points=[[0,0.5],[1,0.5]];portConstraint=eastwest;whiteSpace=wrap;html=1;{fc}')
EBASE = ('edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;fontSize=12;defaultLabelBackgroundColor=page;'
         'labelPadding=0 4;startSize=8;endSize=12;')
ESTY = {'uses': 'dashed=1;endArrow=open;endFill=0;', 'dep': 'dashed=1;endArrow=open;endFill=0;',
        'impl': 'dashed=1;endArrow=block;endFill=0;', 'inherit': 'endArrow=block;endFill=0;',
        'assoc': 'endArrow=open;endFill=0;', 'comp': 'startArrow=diamond;startFill=1;startSize=14;endArrow=none;',
        'aggr': 'startArrow=diamond;startFill=0;startSize=14;endArrow=none;'}
LBL = 'edgeLabel;html=1;align=center;verticalAlign=middle;resizable=0;points=[];fontSize=12;defaultLabelBackgroundColor=page;labelPadding=0 4;'
X = ['<mxfile host="app.diagrams.net"><diagram name="Class diagram" id="bitstock"><mxGraphModel grid="1" gridSize="14" guides="1" '
     f'tooltips="1" connect="1" arrows="1" fold="1" page="0" pageWidth="{W}" pageHeight="{H}" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>']
for i, ((y0, y1), name, fill) in enumerate(BANDS):
    X.append(f'<mxCell id="band{i}" value="{name}" style="rounded=0;whiteSpace=wrap;html=1;fillColor={fill};strokeColor=#b7bec7;verticalAlign=top;'
             f'align=left;spacingLeft=10;fontStyle=1;fontSize=18;fontColor=#5b6570;" vertex="1" parent="1"><mxGeometry x="{2 * G}" y="{y0}" '
             f'width="{W - 4 * G}" height="{y1 - y0}" as="geometry"/></mxCell>')
for k, (text, x0c, y0c, x1c, y1c) in enumerate(CAPS):
    X.append(f'<mxCell id="cap{k}" value="{q(text)}" style="text;html=1;align=center;verticalAlign=middle;fontStyle=1;fontSize=16;fontColor=#5b6570;" '
             f'vertex="1" parent="1"><mxGeometry x="{x0c}" y="{y0c}" width="{x1c - x0c}" height="{y1c - y0c}" as="geometry"/></mxCell>')
for n, b in B.items():
    fill, sk, fcol = ST[b['st']]
    fc = '' if fcol == '#000000' else f'fontColor={fcol};'
    cid = ids[n]
    nm = '<i>' + escape(n) + '</i>' if b['st'] in ('Abstract', 'Interface') else escape(n)
    val = (f'<div><span style="font-weight: normal;"><i><font style="font-size: 10px;">&lt;&lt;{SHOWN.get(b["st"], b["st"])}&gt;&gt;'
           f'</font></i></span></div>{nm}')
    X.append(f'<mxCell id="{cid}" value="{q(val)}" style="{CLS.format(h=HEAD, f=fill, s=sk, fc=fc)}" vertex="1" parent="1">'
             f'<mxGeometry x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" as="geometry"/></mxCell>')
    yy, secs = HEAD, sections(b)
    for k, sec in enumerate(secs):
        hh = sec_h(sec) if k < len(secs) - 1 else b['h'] - yy
        body = escape(sec[0]) + ''.join(f'<div>{escape(s)}</div>' for s in sec[1:]) if sec else ''
        X.append(f'<mxCell id="{cid}s{k}" value="{q(body)}" style="{TXT.format(s=sk, f=fill, fc=fc)}" vertex="1" parent="{cid}">'
                 f'<mxGeometry y="{yy}" width="{b["w"]}" height="{hh}" as="geometry"/></mxCell>')
        yy += hh


def along(pts, pt):
    """Position of pt along the polyline, as draw.io's relative label x (-1 at the source, 1 at the target)."""
    tot = sum(abs(a[0] - b2[0]) + abs(a[1] - b2[1]) for a, b2 in zip(pts, pts[1:]))
    run = 0
    for a, b2 in zip(pts, pts[1:]):
        seg = abs(a[0] - b2[0]) + abs(a[1] - b2[1])
        if min(a[0], b2[0]) - 0.5 <= pt[0] <= max(a[0], b2[0]) + 0.5 and min(a[1], b2[1]) - 0.5 <= pt[1] <= max(a[1], b2[1]) + 0.5:
            return 2 * (run + abs(pt[0] - a[0]) + abs(pt[1] - a[1])) / tot - 1
        run += seg
    return 0


label_at = {id(ed): pos for ed, pos, _ in LABELS}
for i, ed in enumerate(EDGES):
    if not ed['pts']:
        continue
    s, d = B[ed['s']], B[ed['d']]
    p0, p1 = ed['pts'][0], ed['pts'][-1]
    st = (EBASE + ESTY[ed['kind']] +
          f'exitX={(p0[0] - s["x"]) / s["w"]:.4f};exitY={(p0[1] - s["y"]) / s["h"]:.4f};exitDx=0;exitDy=0;exitPerimeter=0;'
          f'entryX={(p1[0] - d["x"]) / d["w"]:.4f};entryY={(p1[1] - d["y"]) / d["h"]:.4f};entryDx=0;entryDy=0;entryPerimeter=0;')
    wps = ''.join(f'<mxPoint x="{a}" y="{b2}"/>' for a, b2 in ed['pts'][1:-1])
    X.append(f'<mxCell id="e{i}" value="" style="{st}" edge="1" parent="1" source="{ids[ed["s"]]}" target="{ids[ed["d"]]}">'
             f'<mxGeometry relative="1" as="geometry"><Array as="points">{wps}</Array></mxGeometry></mxCell>')
    if ed['label']:
        rx = along(ed['pts'], label_at[id(ed)])
        X.append(f'<mxCell id="e{i}l" value="{q(ed["label"])}" style="{LBL}" connectable="0" vertex="1" parent="e{i}">'
                 f'<mxGeometry x="{rx:.4f}" relative="1" as="geometry"><mxPoint as="offset"/></mxGeometry></mxCell>')
    for k, (t, tx, ty, anchor, p) in enumerate(MULTS[i]):
        rx = -1 if p == p0 else 1
        w_ = text_w(t)
        ox = tx - p[0] + (w_ / 2 - 4 if anchor == 'start' else -w_ / 2 + 4)
        X.append(f'<mxCell id="e{i}m{k}" value="{t}" style="{LBL}labelBackgroundColor=none;" connectable="0" vertex="1" parent="e{i}">'
                 f'<mxGeometry x="{rx}" relative="1" as="geometry"><mxPoint x="{ox:.1f}" y="{ty - 4 - p[1]:.1f}" as="offset"/></mxGeometry></mxCell>')

# legend, drawn with real cells so it stays editable
X.append(f'<mxCell id="leg" value="Legend" style="rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#666666;verticalAlign=top;align=left;'
         f'spacingLeft=10;spacingTop=4;fontStyle=1;fontSize=14;" vertex="1" parent="1"><mxGeometry x="{lx}" y="{ly}" width="{LEG["w"]}" '
         f'height="{LEG["h"]}" as="geometry"/></mxCell>')
for i, (k, t) in enumerate(LEG_LINES):
    y = ly + 52 + i * 28
    X.append(f'<mxCell id="legl{i}" value="" style="{EBASE}{ESTY[k]}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
             f'<mxPoint x="{lx + 16}" y="{y}" as="sourcePoint"/><mxPoint x="{lx + 116}" y="{y}" as="targetPoint"/></mxGeometry></mxCell>')
    X.append(f'<mxCell id="legt{i}" value="{q(t)}" style="text;html=1;align=left;verticalAlign=middle;fontSize=12;" vertex="1" parent="1">'
             f'<mxGeometry x="{lx + 128}" y="{y - 10}" width="200" height="20" as="geometry"/></mxCell>')
for i, (st, t) in enumerate(LEG_BOXES):
    fill, sk, _ = ST[st]
    x2, y2 = lx + 340, ly + 40 + i * 34
    X.append(f'<mxCell id="legb{i}" value="" style="rounded=0;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={sk};" vertex="1" parent="1">'
             f'<mxGeometry x="{x2}" y="{y2}" width="34" height="20" as="geometry"/></mxCell>')
    X.append(f'<mxCell id="legbt{i}" value="{q(t)}" style="text;html=1;align=left;verticalAlign=middle;fontSize=12;" vertex="1" parent="1">'
             f'<mxGeometry x="{x2 + 42}" y="{y2}" width="420" height="20" as="geometry"/></mxCell>')
X.append('</root></mxGraphModel></diagram></mxfile>')
open(os.path.join(OUT, NAME + '.drawio'), 'w', encoding='utf-8').write(''.join(X))
print('classes', len(B), 'edges', len(EDGES), 'unrouted', sum(1 for x in EDGES if not x['pts']), 'shared segments', len(shared), 'size', W, H)
