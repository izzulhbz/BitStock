// The cart. Signed-in customers use the basket API; everyone else keeps a cart in
// localStorage, which moves into the basket when they sign in.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { shop } from "../api/endpoints";
import type { Money, Quote } from "../api/types";
import { useAuth } from "./auth";
import { useCatalogue } from "./catalogue";

const STORAGE_KEY = "bc.cart";

export interface CartLine {
  code: string;
  name: string;
  unit_price: Money;
  qty: number;
  available: number;
  line_total: Money;
}

interface LocalLine {
  code: string;
  qty: number;
}

interface CartValue {
  mode: "local" | "basket";
  lines: CartLine[] | undefined;
  /** Codes in the cart that can no longer be sold. */
  unobtainable: string[];
  count: number;
  subtotal: number;
  quote: Quote | undefined;
  loading: boolean;
  error: Error | undefined;
  reload: () => void;
  add: (code: string, qty: number) => Promise<void>;
  setQty: (code: string, qty: number) => Promise<void>;
  remove: (code: string) => Promise<void>;
  /** After checkout the basket is empty on the server; fetch it again. */
  cleared: () => void;
}

const CartContext = createContext<CartValue | null>(null);

function readLocal(): LocalLine[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const parsed = raw ? (JSON.parse(raw) as LocalLine[]) : [];
    return Array.isArray(parsed) ? parsed.filter((l) => l.code && l.qty > 0) : [];
  } catch {
    return [];
  }
}

function writeLocal(lines: LocalLine[]): void {
  if (lines.length) localStorage.setItem(STORAGE_KEY, JSON.stringify(lines));
  else localStorage.removeItem(STORAGE_KEY);
}

export function CartProvider({ children }: { children: ReactNode }) {
  const { session, ready } = useAuth();
  const catalogue = useCatalogue();
  const isCustomer = session.kind === "customer";

  const [local, setLocal] = useState<LocalLine[]>(readLocal);
  const [quote, setQuote] = useState<Quote>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error>();
  const [tick, setTick] = useState(0);
  const merging = useRef(false);

  // Keep the local cart in sync across tabs.
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === STORAGE_KEY) setLocal(readLocal());
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // Signed-in customer: move any local lines into the basket, then load the basket.
  useEffect(() => {
    if (!ready || !isCustomer) {
      setQuote(undefined);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(undefined);
    (async () => {
      const pending = readLocal();
      if (pending.length && !merging.current) {
        merging.current = true;
        for (const line of pending) {
          try {
            await shop.addLine(line.code, line.qty);
          } catch {
            // A part that is no longer sold is dropped; the rest still move across.
          }
        }
        writeLocal([]);
        setLocal([]);
        merging.current = false;
      }
      const result = await shop.basket();
      if (!cancelled) setQuote(result);
    })()
      .catch((err: Error) => {
        if (!cancelled) setError(err);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, isCustomer, tick]);

  const reload = useCallback(() => {
    setTick((t) => t + 1);
    if (!isCustomer) catalogue.reload();
  }, [isCustomer, catalogue]);

  const updateLocal = useCallback((fn: (lines: LocalLine[]) => LocalLine[]) => {
    setLocal((prev) => {
      const next = fn(prev).filter((l) => l.qty > 0);
      writeLocal(next);
      return next;
    });
  }, []);

  const add = useCallback(
    async (code: string, qty: number) => {
      if (isCustomer) {
        setQuote(await shop.addLine(code, qty));
        return;
      }
      updateLocal((lines) => {
        const found = lines.find((l) => l.code === code);
        return found ? lines.map((l) => (l.code === code ? { ...l, qty: l.qty + qty } : l)) : [...lines, { code, qty }];
      });
    },
    [isCustomer, updateLocal],
  );

  const setQty = useCallback(
    async (code: string, qty: number) => {
      if (isCustomer) {
        setQuote(await shop.setLine(code, qty));
        return;
      }
      updateLocal((lines) => lines.map((l) => (l.code === code ? { ...l, qty } : l)));
    },
    [isCustomer, updateLocal],
  );

  const remove = useCallback(
    async (code: string) => {
      if (isCustomer) {
        setQuote(await shop.removeLine(code));
        return;
      }
      updateLocal((lines) => lines.filter((l) => l.code !== code));
    },
    [isCustomer, updateLocal],
  );

  const cleared = useCallback(() => {
    setTick((t) => t + 1);
    catalogue.reload();
  }, [catalogue]);

  const value = useMemo<CartValue>(() => {
    if (isCustomer) {
      const lines = quote?.lines.map((l) => ({
        code: l.sku_code,
        name: l.name,
        unit_price: l.unit_price,
        qty: l.qty,
        available: l.available,
        line_total: l.line_total,
      }));
      return {
        mode: "basket",
        lines,
        unobtainable: quote?.unobtainable.filter((c) => !quote.lines.some((l) => l.sku_code === c)) ?? [],
        count: lines?.reduce((n, l) => n + l.qty, 0) ?? 0,
        subtotal: Number(quote?.subtotal ?? 0),
        quote,
        loading: loading && !quote,
        error,
        reload,
        add,
        setQty,
        remove,
        cleared,
      };
    }
    // Local cart: names, prices and stock come from the live catalogue.
    const lines: CartLine[] | undefined = catalogue.items
      ? local.flatMap((l) => {
          const item = catalogue.byCode(l.code);
          if (!item) return [];
          return [{
            code: item.code,
            name: item.name,
            unit_price: item.unit_price,
            qty: l.qty,
            available: item.available,
            line_total: (Number(item.unit_price) * l.qty).toFixed(2),
          }];
        })
      : undefined;
    return {
      mode: "local",
      lines,
      unobtainable: catalogue.items ? local.filter((l) => !catalogue.byCode(l.code)).map((l) => l.code) : [],
      count: local.reduce((n, l) => n + l.qty, 0),
      subtotal: lines?.reduce((sum, l) => sum + Number(l.line_total), 0) ?? 0,
      quote: undefined,
      loading: catalogue.loading && !catalogue.items,
      error: catalogue.error,
      reload,
      add,
      setQty,
      remove,
      cleared,
    };
  }, [isCustomer, quote, loading, error, local, catalogue, reload, add, setQty, remove, cleared]);

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartValue {
  const value = useContext(CartContext);
  if (!value) throw new Error("useCart needs CartProvider");
  return value;
}
