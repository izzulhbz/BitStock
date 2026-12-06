// The full public catalogue, the category tree and the brand list, fetched once and shared.
// Category pages, menus, home rows and alternatives filter this list; search still asks the API with ?q=.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { shop } from "../api/endpoints";
import type { CatalogueItem, ProductType } from "../api/types";
import { buildTaxonomy, variantText, type Taxonomy } from "../lib/catalogue";

interface CatalogueValue {
  items: CatalogueItem[] | undefined;
  taxonomy: Taxonomy;
  brands: string[];
  error: Error | undefined;
  loading: boolean;
  reload: () => void;
  byCode: (code: string) => CatalogueItem | undefined;
}

const CatalogueContext = createContext<CatalogueValue | null>(null);

export function CatalogueProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CatalogueItem[]>();
  const [types, setTypes] = useState<ProductType[]>([]);
  const [brands, setBrands] = useState<string[]>([]);
  const [error, setError] = useState<Error>();
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(undefined);
    Promise.all([shop.catalogue("", controller.signal), shop.productTypes(controller.signal), shop.brands(controller.signal)])
      .then(([data, typeList, brandList]) => {
        setItems(data);
        setTypes(typeList);
        setBrands(brandList);
        setLoading(false);
      })
      .catch((err: Error) => {
        if (controller.signal.aborted) return;
        setError(err);
        setLoading(false);
      });
    return () => controller.abort();
  }, [tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const index = useMemo(() => new Map((items ?? []).map((i) => [i.code, i])), [items]);
  const byCode = useCallback((code: string) => index.get(code.toUpperCase()), [index]);

  const taxonomy = useMemo(() => buildTaxonomy(types), [types]);

  const value = useMemo(
    () => ({ items, taxonomy, brands, error, loading, reload, byCode }),
    [items, taxonomy, brands, error, loading, reload, byCode],
  );
  return <CatalogueContext.Provider value={value}>{children}</CatalogueContext.Provider>;
}

export function useCatalogue(): CatalogueValue {
  const value = useContext(CatalogueContext);
  if (!value) throw new Error("useCatalogue needs CatalogueProvider");
  return value;
}

/** Looks up what sets a SKU apart (e.g. "16 GB"); "" for a SKU with no variant or one not in the catalogue. */
export function useVariantOf(): (code: string) => string {
  const { byCode, taxonomy } = useCatalogue();
  return useCallback(
    (code: string) => {
      const item = byCode(code);
      return item ? variantText(item, taxonomy.get(item.type_slug)?.spec_fields ?? []) : "";
    },
    [byCode, taxonomy],
  );
}
