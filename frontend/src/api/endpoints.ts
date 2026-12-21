// Typed wrappers for the API endpoints the frontend uses.
import { query, request } from "./client";
import type {
  AdjustmentReason,
  Address,
  AssistantOverview,
  AssistantTurn,
  CancelResult,
  CatalogueItem,
  CourierOption,
  Customer,
  DeliveryMethod,
  InventoryMe,
  OrderDetail,
  OrderStatus,
  OrderSummary,
  Parcel,
  ParcelSize,
  PickLine,
  PickList,
  POStatus,
  ProductType,
  PurchaseOrder,
  Quote,
  SkuStock,
  StaffSku,
  StockUnit,
  Supplier,
  SupplierDetail,
  SupplierFields,
  SupplierLink,
  SupplierOption,
  TrackingStatus,
} from "./types";

type Signal = AbortSignal | undefined;

export const shop = {
  /** Public. Sellable SKUs; every word of q must match the code, name, brand or type. */
  catalogue: (q = "", signal?: Signal) => request<CatalogueItem[]>("GET", `/shop/catalogue/${query({ q })}`, undefined, signal),
  /** Public. The category tree, parents first, each with its spec fields. */
  productTypes: (signal?: Signal) => request<ProductType[]>("GET", "/shop/product-types/", undefined, signal),
  /** Public. Brand names, A to Z. */
  brands: (signal?: Signal) => request<string[]>("GET", "/shop/brands/", undefined, signal),
  basket: (method?: DeliveryMethod | null, signal?: Signal) =>
    request<Quote>("GET", `/shop/basket/${query({ delivery_method: method })}`, undefined, signal),
  addLine: (sku_code: string, qty: number) => request<Quote>("POST", "/shop/basket/lines/", { sku_code, qty }),
  setLine: (sku_code: string, qty: number) =>
    request<Quote>("PATCH", `/shop/basket/lines/${encodeURIComponent(sku_code)}/`, { qty }),
  removeLine: (sku_code: string) => request<Quote>("DELETE", `/shop/basket/lines/${encodeURIComponent(sku_code)}/`),
  checkout: (body: { delivery_method: DeliveryMethod; address_id: number; payment_token: string; accept_back_order?: boolean }) =>
    request<OrderDetail>("POST", "/shop/checkout/", body),
};

export interface Registration {
  name: string;
  email: string;
  phone: string;
  password: string;
  address: { line1: string; line2?: string; postal_code: string };
}

export const customers = {
  register: (body: Registration) => request<Customer>("POST", "/customers/register/", body),
  me: (signal?: Signal) => request<Customer>("GET", "/customers/me/", undefined, signal),
  addAddress: (body: { line1: string; line2?: string; postal_code: string; is_default?: boolean }) =>
    request<Address>("POST", "/customers/me/addresses/", body),
};

export const orders = {
  /** Customers get their own orders; staff get every order, filtered by status or order number. */
  list: (signal?: Signal, filter: { status?: OrderStatus; order_no?: string } = {}) =>
    request<OrderSummary[]>("GET", `/orders/${query(filter)}`, undefined, signal),
  get: (orderNo: string, signal?: Signal) =>
    request<OrderDetail>("GET", `/orders/${encodeURIComponent(orderNo)}/`, undefined, signal),
  cancel: (orderNo: string) => request<CancelResult>("POST", `/orders/${encodeURIComponent(orderNo)}/cancel/`, {}),
  cancelLine: (orderNo: string, lineNo: number) =>
    request<CancelResult>("POST", `/orders/${encodeURIComponent(orderNo)}/lines/${lineNo}/cancel/`, {}),
};

/** Warehouse work on an order: pick, pack, book a courier, hand over. Warehouse Staff or Operations Manager. */
export const fulfilment = {
  pickQueue: (signal?: Signal) => request<OrderSummary[]>("GET", "/pick-queue/", undefined, signal),
  createPickList: (order_nos: string[]) => request<PickList>("POST", "/pick-lists/", { order_nos }),
  confirmPick: (id: number, qty: number, serial_no?: string) =>
    request<PickLine>("POST", `/pick-lines/${id}/confirm/`, serial_no ? { qty, serial_no } : { qty }),
  reportShort: (id: number, reason: string) => request<unknown>("POST", `/pick-lines/${id}/short/`, { reason }),
  confirmPutBack: (id: number) => request<PickLine>("POST", `/pick-lines/${id}/put-back/`, {}),
  pack: (orderNo: string, line_nos: number[], weight_g: number, size: ParcelSize) =>
    request<Parcel>("POST", `/orders/${encodeURIComponent(orderNo)}/parcels/`, { line_nos, weight_g, size }),
  couriersFor: (parcelId: number, signal?: Signal) =>
    request<CourierOption[]>("GET", `/parcels/${parcelId}/couriers/`, undefined, signal),
  book: (parcelId: number, courier_code: string) => request<Parcel>("POST", `/parcels/${parcelId}/book/`, { courier_code }),
  collected: (parcelId: number) => request<Parcel>("POST", `/parcels/${parcelId}/collected/`, {}),
  /** Stands in for the courier's tracking feed. */
  tracking: (tracking_no: string, status: TrackingStatus) => request<Parcel>("POST", "/tracking/", { tracking_no, status }),
};

export const inventory = {
  me: (signal?: Signal) => request<InventoryMe>("GET", "/me/", undefined, signal),
  skus: (params: { q?: string; category?: string; active?: boolean }, signal?: Signal) =>
    request<StaffSku[]>("GET", `/products/${query(params)}`, undefined, signal),
  stock: (code: string, signal?: Signal) =>
    request<SkuStock>("GET", `/skus/${encodeURIComponent(code)}/stock/`, undefined, signal),
  adjust: (unitRef: string, qty_change: number, reason: AdjustmentReason) =>
    request<StockUnit>("POST", `/stock-units/${encodeURIComponent(unitRef)}/adjust/`, { qty_change, reason }),
};

/** Only line_id and qty are needed: the API receives into the warehouse and numbers the batch or serials. */
export interface ReceiveLine {
  line_id: number;
  qty: number;
  location_code?: string;
  batch_no?: string;
  serials?: string[];
}

/** Restocking: low stock, choosing a supplier, and the purchase order from draft to received. */
export const restock = {
  suppliersFor: (code: string, signal?: Signal) =>
    request<SupplierOption[]>("GET", `/skus/${encodeURIComponent(code)}/suppliers/`, undefined, signal),
  orders: (status?: POStatus, signal?: Signal) =>
    request<PurchaseOrder[]>("GET", `/purchase-orders/${query({ status })}`, undefined, signal),
  create: (supplier_id: number, lines: { sku_code: string; qty: number }[]) =>
    request<PurchaseOrder>("POST", "/purchase-orders/", { supplier_id, lines }),
  approve: (id: number) => request<PurchaseOrder>("POST", `/purchase-orders/${id}/approve/`, {}),
  send: (id: number) => request<PurchaseOrder>("POST", `/purchase-orders/${id}/send/`, {}),
  cancel: (id: number) => request<PurchaseOrder>("POST", `/purchase-orders/${id}/cancel/`, {}),
  receive: (id: number, body: ReceiveLine) => request<StockUnit[]>("POST", `/purchase-orders/${id}/receive/`, body),
};

/** The AI staff assistant. Asking answers at once with a running turn; fetch it again until it is done. */
export const assistant = {
  overview: (signal?: Signal) => request<AssistantOverview>("GET", "/assistant/", undefined, signal),
  ask: (question: string, conversation_id?: number) => request<AssistantTurn>("POST", "/assistant/turns/", { question, conversation_id }),
  turn: (id: number, signal?: Signal) => request<AssistantTurn>("GET", `/assistant/turns/${id}/`, undefined, signal),
};

/** Suppliers and which SKUs each sells. Changes need the Inventory Manager role. */
export const suppliers = {
  list: (signal?: Signal) => request<Supplier[]>("GET", "/suppliers/", undefined, signal),
  get: (id: number, signal?: Signal) => request<SupplierDetail>("GET", `/suppliers/${id}/`, undefined, signal),
  create: (body: SupplierFields) => request<Supplier>("POST", "/suppliers/", body),
  edit: (id: number, body: Partial<SupplierFields>) => request<Supplier>("PATCH", `/suppliers/${id}/`, body),
  deactivate: (id: number) => request<Supplier>("POST", `/suppliers/${id}/deactivate/`, {}),
  reactivate: (id: number) => request<Supplier>("POST", `/suppliers/${id}/reactivate/`, {}),
  remove: (id: number) => request<{ deleted: number }>("DELETE", `/suppliers/${id}/`),
  /** Add a SKU to the supplier, or change its cost if it is already there. */
  link: (id: number, sku_code: string, unit_cost: string) =>
    request<SupplierLink>("POST", `/suppliers/${id}/skus/`, { sku_code, unit_cost }),
  unlink: (id: number, code: string) => request<unknown>("DELETE", `/suppliers/${id}/skus/${encodeURIComponent(code)}/`),
  setPreferred: (id: number, code: string) =>
    request<SupplierLink>("POST", `/suppliers/${id}/skus/${encodeURIComponent(code)}/preferred/`, {}),
};
