// Response shapes of the BitStock API, as the Django serializers produce them.
// Decimal amounts arrive as strings ("3.50"); dates as ISO strings.

export type Money = string;
export type HandlingCategory = "STANDARD" | "FRAGILE" | "BATTERY";

export type SpecValue = string | number | boolean;

/** GET /api/shop/catalogue/ — one sellable SKU (SkuDTO plus available quantity). */
export interface CatalogueItem {
  code: string;
  name: string;
  unit_price: Money;
  unit_weight_g: number;
  category: HandlingCategory;
  brand: string | null;
  type_slug: string;
  /** The product's specs with the SKU's variant on top, e.g. {"vram_gb": 16}. */
  specs: Record<string, SpecValue>;
  warranty_months: number;
  available: number;
  /** What sets this SKU apart from the product's other SKUs, e.g. {"vram_gb": 16}; {} when it has none. */
  variant: Record<string, SpecValue>;
}

export type SpecKind = "TEXT" | "NUMBER" | "BOOLEAN";

export interface SpecField {
  key: string;
  label: string;
  kind: SpecKind;
  unit: string;
  filterable: boolean;
}

/** GET /api/shop/product-types/ — parents come before their children. */
export interface ProductType {
  slug: string;
  name: string;
  parent_slug: string | null;
  /** Including the fields inherited from parent types. */
  spec_fields: SpecField[];
}

export type DeliveryMethod = "NEXT_DAY" | "THREE_DAY" | "ONE_WEEK";

export interface QuoteLine {
  sku_code: string;
  name: string;
  unit_price: Money;
  qty: number;
  available: number;
  supply: "FULL" | "PART" | "NONE";
  line_total: Money;
}

export interface DeliveryOption {
  method: DeliveryMethod;
  label: string;
  charge: Money | null; // null: too heavy for this method
}

/** GET /api/shop/basket/ and the basket line endpoints. */
export interface Quote {
  lines: QuoteLine[];
  unobtainable: string[];
  weight_g: number;
  delivery_options: DeliveryOption[];
  delivery_method: DeliveryMethod | null;
  subtotal: Money;
  delivery_charge: Money;
  gst: Money;
  total: Money;
}

export interface Address {
  id: number;
  line1: string;
  line2: string;
  postal_code: string;
  is_default: boolean;
}

export interface Customer {
  customer_id: string;
  name: string;
  email: string | null;
  phone: string;
  is_active: boolean;
  has_login: boolean;
  created_at: string;
  addresses?: Address[];
}

export type OrderStatus =
  | "PENDING_PAYMENT"
  | "PAID"
  | "PICKING"
  | "PACKED"
  | "PARTLY_DESPATCHED"
  | "DESPATCHED"
  | "DELIVERED"
  | "CANCELLED";

export type LineStatus =
  | "RESERVED"
  | "BACK_ORDERED"
  | "PICKED"
  | "PACKED"
  | "DESPATCHED"
  | "DELIVERED"
  | "CANCELLED"
  | "UNOBTAINABLE";

export interface OrderLine {
  line_no: number;
  ref: string;
  sku_code: string;
  sku_name: string;
  category: HandlingCategory;
  unit_price: Money;
  unit_weight_g: number;
  qty: number;
  line_total: Money;
  status: LineStatus;
  parcel_id: number | null;
  courier: string | null;
  tracking_no: string | null;
  delivered_at: string | null;
}

export interface Refund {
  id: number;
  amount: Money;
  status: "PENDING" | "PENDING_APPROVAL" | "ISSUED" | "FAILED";
  reason: string;
  includes_delivery: boolean;
  gateway_ref: string | null;
  error: string | null;
  approved_by: string | null;
  issued_at: string | null;
}

export type ParcelStatus =
  | "PACKED"
  | "BOOKED"
  | "DESPATCHED"
  | "IN_TRANSIT"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "FAILED";

/** The statuses a courier's tracking feed can report (POST /api/tracking/). */
export type TrackingStatus = "IN_TRANSIT" | "OUT_FOR_DELIVERY" | "DELIVERED" | "FAILED";

export type ParcelSize = "S" | "M" | "L";

export interface Parcel {
  id: number;
  status: ParcelStatus;
  weight_g: number;
  size: ParcelSize;
  lines: number[];
  handling_labels: string[];
  courier: string | null;
  tracking_no: string | null;
  label_url: string | null;
  booking_error: string | null;
  despatched_at: string | null;
  delivered_at: string | null;
}

export interface HistoryEntry {
  subject: string;
  from: string;
  to: string;
  at: string;
  by: string | null;
  note: string;
}

/** GET /api/orders/ (list) */
export interface OrderSummary {
  order_no: string;
  customer_id: string;
  customer_name: string;
  channel: "ONLINE" | "IN_STORE";
  status: OrderStatus;
  delivery_method: DeliveryMethod | null;
  ship_to: string;
  placed_at: string;
  paid_at: string | null;
  promised_date: string | null;
  is_late: boolean;
  subtotal: Money;
  delivery_charge: Money;
  gst: Money;
  total: Money;
  lines: OrderLine[];
}

/** One unit (or batch quantity) to fetch from a shelf for an order line. */
export interface PickLine {
  id: number;
  order_no: string;
  line_no: number;
  sku_code: string;
  sku_name: string;
  location_code: string;
  unit_ref: string;
  /** Set for serialised stock: the serial allocated to this line, to be scanned when picked. */
  serial_no: string | null;
  qty_to_pick: number;
  qty_picked: number;
  short_reason: string | null;
  put_back: "PENDING" | "DONE" | null;
}

export interface PickList {
  id: number;
  created_by: string;
  created_at: string;
  is_done: boolean;
  lines: PickLine[];
}

/** GET /api/parcels/<id>/couriers/: couriers that can take the parcel, cheapest first. */
export interface CourierOption {
  code: string;
  name: string;
  charge: Money;
  is_default: boolean;
}

/** GET /api/orders/<order_no>/ and checkout responses */
export interface OrderDetail extends OrderSummary {
  payment: { gateway_ref: string; amount: Money; refunded: Money; refunds: Refund[] } | null;
  parcels: Parcel[];
  returns: string[];
  placed_by: string | null;
  history: HistoryEntry[];
  /** Staff only. */
  pick_lines?: PickLine[];
}

export interface CancelResult {
  order: OrderDetail;
  put_back: unknown[];
}

/** Inventory: GET /api/me/ */
export interface InventoryMe {
  username: string;
  roles: string[];
}

/** Inventory: GET /api/products/ (one SKU with its product and stock) */
export interface StaffSku {
  code: string;
  variant: Record<string, string | number | boolean | null>;
  unit_weight_g: number;
  unit_price: Money;
  tracking: "BATCH" | "SERIAL";
  reorder_point: number;
  reorder_qty: number;
  is_active: boolean;
  is_sellable: boolean;
  product: { id: number; name: string; category: HandlingCategory };
  available: number;
}

export interface StockUnit {
  unit_ref: string;
  sku_code: string;
  kind: "BATCH" | "SERIAL" | "UNKNOWN";
  location_code: string;
  received_on: string;
  status: "AVAILABLE" | "RESERVED" | "QUARANTINED" | "SHIPPED" | "WRITTEN_OFF";
  on_hand: number;
  reserved: number;
  available: number;
  batch_no?: string;
  serial_no?: string;
}

/** Inventory: GET /api/skus/<code>/stock/ */
export interface SkuStock {
  summary: {
    sku_code: string;
    on_hand: number;
    reserved: number;
    available: number;
    quarantined: number;
    reorder_point: number;
    locations: { location_code: string; on_hand: number }[];
  };
  units: StockUnit[];
}

export type AdjustmentReason = "DAMAGED" | "LOST" | "FOUND" | "CORRECTION";

/** Every error response: {"error": ..., plus details} */
export interface ApiErrorBody {
  error: string;
  field?: string;
  fields?: Record<string, string[]>;
  shortfalls?: { sku_code: string; requested: number; shortfall: number }[];
  [key: string]: unknown;
}

/** Inventory: supplier trust groups (BR-02: New untested needs manager approval) */
export type TrustGroup = "LONG_CREDIT" | "QUICK_TURNAROUND" | "NEW_UNTESTED";

export interface Supplier {
  id: number;
  name: string;
  contact_email: string;
  lead_time_days: number;
  trust_group: TrustGroup;
  is_active: boolean;
}

/** Inventory: GET /api/skus/<code>/suppliers/ */
export interface SupplierOption {
  supplier: Supplier;
  sku_code: string;
  unit_cost: Money;
  is_preferred: boolean;
  recommended: boolean;
}

export type POStatus = "DRAFT" | "SENT" | "PARTIALLY_RECEIVED" | "RECEIVED" | "CANCELLED";

export interface PurchaseOrderLine {
  line_id: number;
  sku_code: string;
  product: string;
  tracking: "BATCH" | "SERIAL";
  qty_ordered: number;
  qty_received: number;
  outstanding: number;
}

/** Inventory: GET /api/purchase-orders/ */
export interface PurchaseOrder {
  id: number;
  supplier: { id: number; name: string; trust_group: TrustGroup; lead_time_days: number };
  status: POStatus;
  needs_approval: boolean;
  created_by: string;
  approved_by: string | null;
  created_at: string;
  sent_at: string | null;
  received_at: string | null;
  lines: PurchaseOrderLine[];
}

/** Staff assistant: one tool call it made */
export interface AssistantStep {
  tool: string;
  arguments: Record<string, unknown>;
  error: string | null;
  purchase_order_id: number | null;
}

/** Staff assistant: one question and its answer. GET /api/assistant/turns/<id>/ */
export interface AssistantTurn {
  id: number;
  conversation_id: number;
  status: "RUNNING" | "DONE" | "FAILED";
  question: string;
  answer: string;
  error: string | null;
  steps: AssistantStep[];
  purchase_order_ids: number[];
}

/** Staff assistant: GET /api/assistant/ */
export interface AssistantOverview {
  is_set_up: boolean;
  turns: AssistantTurn[];
}

/** Inventory: one SKU a supplier sells, at its cost to us */
export interface SupplierLink {
  supplier_id: number;
  sku_code: string;
  product: string;
  unit_cost: Money;
  is_preferred: boolean;
}

/** Inventory: GET /api/suppliers/<id>/ */
export interface SupplierDetail extends Supplier {
  skus: SupplierLink[];
}

export interface SupplierFields {
  name: string;
  contact_email: string;
  lead_time_days: number;
  trust_group: TrustGroup;
}
