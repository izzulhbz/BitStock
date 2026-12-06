// Suppliers (Inventory roles). Two views of the same data:
//  - By product: pick a SKU, see who sells it, add or remove suppliers, set costs and the preferred one.
//  - All suppliers: add, edit, deactivate or delete a supplier, and manage the products it sells.
// Warehouse Staff can look; changes need an Inventory Manager (the API enforces this too).
import { Fragment, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { inventory, restock, suppliers } from "../../api/endpoints";
import type { StaffSku, Supplier, SupplierFields, TrustGroup } from "../../api/types";
import { EmptyState, ErrorState, Notice, Skeleton, TableSkeleton, errorText } from "../../components/Feedback";
import { ChevronDown, ChevronRight } from "../../components/Icons";
import { RequireInventory, isManager } from "../../components/StaffLayout";
import { money, num } from "../../lib/format";
import { useApi, type ApiState } from "../../lib/useApi";
import { emailProblem } from "../../lib/validate";
import { useAuth } from "../../state/auth";
import { TRUST_LABEL } from "./Restock";

type View = "products" | "suppliers";
type Message = { ok: boolean; text: string } | undefined;

export default function Suppliers() {
  return (
    <RequireInventory title="Suppliers">
      <SuppliersPage />
    </RequireInventory>
  );
}

function useManager(): boolean {
  const { session } = useAuth();
  return session.kind === "staff" && isManager(session.roles);
}

function SuppliersPage() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get("view") === "suppliers" ? "suppliers" : "products";
  const manager = useManager();
  const directory = useApi((signal) => suppliers.list(signal), []);

  const show = (next: View) => setParams(next === "products" ? {} : { view: next }, { replace: true });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Suppliers</h1>
          <p className="small muted" style={{ marginTop: 8 }}>
            {directory.data ? (
              <><span className="mono">{num(directory.data.filter((s) => s.is_active).length)}</span> active · <span className="mono">{num(directory.data.filter((s) => !s.is_active).length)}</span> inactive</>
            ) : " "}
          </p>
        </div>
      </div>
      {!manager ? (
        <Notice tone="warn">You can view suppliers. Adding, changing or removing them needs an Inventory Manager.</Notice>
      ) : null}

      <div className="tabs" role="tablist" aria-label="Supplier views" style={{ marginBottom: 32 }}>
        {([["products", "By product"], ["suppliers", "All suppliers"]] as const).map(([key, label]) => (
          <button key={key} type="button" role="tab" id={`tab-${key}`} aria-controls={`panel-${key}`} aria-selected={view === key} className="tab" onClick={() => show(key)}>
            {label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${view}`} aria-labelledby={`tab-${view}`}>
        {view === "products" ? <ByProduct directory={directory.data ?? []} /> : <Directory state={directory} />}
      </div>
    </>
  );
}

// ---------------------------------------------------------------- by product
function ByProduct({ directory }: { directory: Supplier[] }) {
  const [params, setParams] = useSearchParams();
  const code = params.get("sku") ?? "";
  const [filter, setFilter] = useState("");
  const skus = useApi((signal) => inventory.skus({ active: true }, signal), []);

  const shown = useMemo(() => {
    const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
    return skus.data?.filter((s) => words.every((w) => `${s.code} ${s.product.name}`.toLowerCase().includes(w)));
  }, [skus.data, filter]);
  const sku = skus.data?.find((s) => s.code === code);

  return (
    <div className="restock-grid">
      <section aria-labelledby="sku-title">
        <h2 id="sku-title" className="h-small">Products</h2>
        <div className="field" style={{ marginBottom: 12 }}>
          <label htmlFor="sp-filter" className="visually-hidden">Filter products</label>
          <input id="sp-filter" className="input" placeholder="Filter by SKU or name" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
        {skus.error ? (
          <ErrorState error={skus.error} onRetry={skus.reload} title="Products did not load" />
        ) : !shown ? (
          <TableSkeleton rows={6} cols={1} />
        ) : shown.length === 0 ? (
          <p className="small muted">No products match.</p>
        ) : (
          <ul className="low-list pick-list">
            {shown.map((s) => (
              <li key={s.code}>
                <button type="button" className={`low-item${s.code === code ? " is-current" : ""}`} aria-pressed={s.code === code}
                  onClick={() => setParams({ sku: s.code }, { replace: true })}>
                  <span className="mono small" style={{ fontWeight: 600 }}>{s.code}</span>
                  <span className="small muted low-name">{s.product.name}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="who-title" className="restock-panel">
        {sku ? (
          <ProductSuppliers key={sku.code} sku={sku} directory={directory} />
        ) : (
          <>
            <h2 id="who-title" className="h-small">Who sells it</h2>
            <p className="small muted">Choose a product to see its suppliers and add or remove them.</p>
          </>
        )}
      </section>
    </div>
  );
}

function ProductSuppliers({ sku, directory }: { sku: StaffSku; directory: Supplier[] }) {
  const manager = useManager();
  const links = useApi((signal) => restock.suppliersFor(sku.code, signal), [sku.code]);
  const [busy, setBusy] = useState<string>();
  const [message, setMessage] = useState<Message>();
  const [confirm, setConfirm] = useState<number>();

  const run = async (key: string, action: () => Promise<unknown>, done: string) => {
    setBusy(key);
    setMessage(undefined);
    try {
      await action();
      setMessage({ ok: true, text: done });
      setConfirm(undefined);
      links.reload();
    } catch (err) {
      setMessage({ ok: false, text: errorText(err) });
    } finally {
      setBusy(undefined);
    }
  };

  const linked = new Set(links.data?.map((o) => o.supplier.id));
  const addable = directory.filter((s) => s.is_active && !linked.has(s.id));

  return (
    <>
      <div>
        <h2 id="who-title" className="h-small" style={{ marginBottom: 4 }}>Who sells <span className="mono" style={{ textTransform: "none" }}>{sku.code}</span></h2>
        <p className="small muted">{sku.product.name}</p>
      </div>
      {links.error ? (
        <ErrorState error={links.error} onRetry={links.reload} title="Suppliers did not load" />
      ) : !links.data ? (
        <Skeleton style={{ height: 140 }} />
      ) : links.data.length === 0 ? (
        <Notice tone="warn" title="No supplier">Nobody is set up to sell {sku.code}, so it cannot be restocked. {manager ? "Add a supplier below." : ""}</Notice>
      ) : (
        <div className="table-wrap">
          <table className="table staff-table">
            <caption className="visually-hidden">Active suppliers of {sku.code}, fastest first</caption>
            <thead>
              <tr>
                <th scope="col">Supplier</th>
                <th scope="col">Terms</th>
                <th scope="col" className="num">Lead time</th>
                <th scope="col" className="num">Unit cost</th>
                {manager ? <th scope="col">Actions</th> : null}
              </tr>
            </thead>
            <tbody>
              {links.data.map((o) => {
                const id = o.supplier.id;
                return (
                  <tr key={id}>
                    <td>
                      {o.supplier.name}
                      {o.is_preferred ? <span className="badge badge-accent" style={{ marginLeft: 8 }}>Preferred</span> : null}
                    </td>
                    <td className="small">{TRUST_LABEL[o.supplier.trust_group]}</td>
                    <td className="num">{num(o.supplier.lead_time_days)} days</td>
                    <td className="num">
                      {manager ? (
                        <CostEditor value={o.unit_cost} label={`Unit cost from ${o.supplier.name}`} busy={busy === `cost-${id}`}
                          onSave={(cost) => run(`cost-${id}`, () => suppliers.link(id, sku.code, cost), `Cost from ${o.supplier.name} saved.`)} />
                      ) : money(o.unit_cost)}
                    </td>
                    {manager ? (
                      <td>
                        <div className="po-actions">
                          {!o.is_preferred && confirm !== id ? (
                            <button type="button" className="btn btn-sm btn-outline" disabled={!!busy}
                              onClick={() => run(`pref-${id}`, () => suppliers.setPreferred(id, sku.code), `${o.supplier.name} is now preferred.`)}>Make preferred</button>
                          ) : null}
                          {confirm === id ? (
                            <>
                              <button type="button" className="btn btn-sm btn-danger" disabled={!!busy}
                                onClick={() => run(`del-${id}`, () => suppliers.unlink(id, sku.code), `${o.supplier.name} no longer supplies ${sku.code}.`)}>Remove</button>
                              <button type="button" className="text-link small" onClick={() => setConfirm(undefined)}>Keep</button>
                            </>
                          ) : (
                            <button type="button" className="text-link small" onClick={() => setConfirm(id)} aria-label={`Remove ${o.supplier.name} from ${sku.code}`}>Remove</button>
                          )}
                        </div>
                      </td>
                    ) : null}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {message ? <p className={`small ${message.ok ? "stock-in" : "field-error"}`} role={message.ok ? "status" : "alert"}>{message.text}</p> : null}
      {manager && links.data ? (
        <AddSupplierToSku sku={sku} options={addable} onAdded={(name) => { setMessage({ ok: true, text: `${name} now supplies ${sku.code}.` }); links.reload(); }} />
      ) : null}
    </>
  );
}

function AddSupplierToSku({ sku, options, onAdded }: { sku: StaffSku; options: Supplier[]; onAdded: (name: string) => void }) {
  const [supplierId, setSupplierId] = useState("");
  const [cost, setCost] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const supplier = options.find((s) => String(s.id) === supplierId);
    if (!supplier) return setError("Choose a supplier.");
    const problem = costProblem(cost);
    if (problem) return setError(problem);
    setBusy(true);
    setError(undefined);
    try {
      await suppliers.link(supplier.id, sku.code, cost.trim());
      setSupplierId("");
      setCost("");
      onAdded(supplier.name);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (options.length === 0) return <p className="small muted">Every active supplier already sells {sku.code}. Add a new supplier under All suppliers.</p>;
  return (
    <form className="inline-form" onSubmit={submit} noValidate>
      <h3 className="h-small" style={{ fontSize: 15, width: "100%", margin: 0 }}>Add a supplier</h3>
      <div className="field" style={{ flex: "2 1 200px" }}>
        <label htmlFor="as-sup">Supplier</label>
        <select id="as-sup" className="select" value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
          <option value="">Choose</option>
          {options.map((s) => <option key={s.id} value={s.id}>{s.name} · {s.lead_time_days} days · {TRUST_LABEL[s.trust_group]}</option>)}
        </select>
      </div>
      <div className="field" style={{ flex: "1 1 110px" }}>
        <label htmlFor="as-cost">Unit cost (S$)</label>
        <input id="as-cost" className="input mono" inputMode="decimal" placeholder="0.00" value={cost} onChange={(e) => setCost(e.target.value)} />
      </div>
      <button type="submit" className="btn" disabled={busy} style={{ alignSelf: "end" }}>{busy ? "Adding" : "Add"}</button>
      {error ? <p className="field-error" role="alert" style={{ width: "100%" }}>{error}</p> : null}
    </form>
  );
}

function CostEditor({ value, label, busy, onSave }: { value: string; label: string; busy: boolean; onSave: (cost: string) => void }) {
  const [draft, setDraft] = useState<string>();
  const [error, setError] = useState<string>();
  if (draft === undefined) {
    return (
      <button type="button" className="cost-btn" onClick={() => setDraft(Number(value).toFixed(2))} aria-label={`${label}: ${money(value)}. Change`}>
        {money(value)}
      </button>
    );
  }
  const save = (e: FormEvent) => {
    e.preventDefault();
    const problem = costProblem(draft);
    if (problem) return setError(problem);
    onSave(draft.trim());
    setDraft(undefined);
    setError(undefined);
  };
  return (
    <form className="adjust" onSubmit={save} style={{ justifyContent: "flex-end" }}>
      <label className="visually-hidden" htmlFor={`c-${label}`}>{label}</label>
      <input id={`c-${label}`} className="input mono" inputMode="decimal" value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus />
      <button type="submit" className="btn btn-sm" disabled={busy}>Save</button>
      <button type="button" className="text-link small" onClick={() => { setDraft(undefined); setError(undefined); }}>Cancel</button>
      {error ? <span className="field-error" role="alert">{error}</span> : null}
    </form>
  );
}

function costProblem(value: string): string | undefined {
  const v = value.trim();
  if (!v) return "Enter the unit cost.";
  if (!/^\d+(\.\d{1,4})?$/.test(v)) return "Enter a cost like 12.50.";
  return undefined;
}

// ---------------------------------------------------------------- all suppliers
function Directory({ state }: { state: ApiState<Supplier[]> }) {
  const manager = useManager();
  const [show, setShow] = useState<"active" | "inactive" | "">("active");
  const [open, setOpen] = useState<number | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [confirm, setConfirm] = useState<number>();
  const [busy, setBusy] = useState<number>();
  const [message, setMessage] = useState<{ id: number; ok: boolean; text: string }>();
  const [adding, setAdding] = useState(false);

  const rows = state.data?.filter((s) => (show === "active" ? s.is_active : show === "inactive" ? !s.is_active : true));

  const act = async (s: Supplier, action: () => Promise<unknown>, done: string) => {
    setBusy(s.id);
    setMessage(undefined);
    try {
      await action();
      setMessage({ id: s.id, ok: true, text: done });
      setConfirm(undefined);
      state.reload();
    } catch (err) {
      setMessage({ id: s.id, ok: false, text: errorText(err) });
    } finally {
      setBusy(undefined);
    }
  };

  return (
    <>
      <div className="po-head">
        <div className="field">
          <label htmlFor="dir-show" className="visually-hidden">Show</label>
          <select id="dir-show" className="select" value={show} onChange={(e) => setShow(e.target.value as typeof show)}>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="">All</option>
          </select>
        </div>
        {manager && !adding ? <button type="button" className="btn" onClick={() => setAdding(true)}>Add supplier</button> : null}
      </div>

      {adding ? (
        <section className="supplier-form-box" aria-labelledby="add-sup-title">
          <h2 id="add-sup-title" className="h-small">New supplier</h2>
          <SupplierForm
            submitLabel="Add supplier"
            onCancel={() => setAdding(false)}
            onSubmit={async (fields) => {
              const created = await suppliers.create(fields);
              setAdding(false);
              setShow("active");
              setOpen(created.id);
              setMessage({ id: created.id, ok: true, text: `${created.name} added. Add the products it sells below.` });
              state.reload();
            }}
          />
        </section>
      ) : null}

      {state.error ? (
        <ErrorState error={state.error} onRetry={state.reload} title="Suppliers did not load" />
      ) : !rows ? (
        <TableSkeleton rows={4} cols={6} />
      ) : rows.length === 0 ? (
        <EmptyState title="No suppliers">None match this filter.</EmptyState>
      ) : (
        <div className="table-wrap">
          <table className="table staff-table">
            <caption className="visually-hidden">Suppliers, A to Z</caption>
            <thead>
              <tr>
                <th scope="col"><span className="visually-hidden">Expand</span></th>
                <th scope="col">Supplier</th>
                <th scope="col">Contact</th>
                <th scope="col">Terms</th>
                <th scope="col" className="num">Lead time</th>
                <th scope="col">Status</th>
                {manager ? <th scope="col">Actions</th> : null}
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => {
                const expanded = open === s.id;
                const cols = manager ? 7 : 6;
                return (
                  <Fragment key={s.id}>
                    <tr className={s.is_active ? undefined : "is-inactive"}>
                      <td>
                        <button type="button" className="icon-btn" style={{ width: 32, height: 32 }} aria-expanded={expanded} aria-label={`${expanded ? "Hide" : "Show"} products from ${s.name}`} onClick={() => setOpen(expanded ? null : s.id)}>
                          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                        </button>
                      </td>
                      <td style={{ fontWeight: 600 }}>{s.name}</td>
                      <td className="small"><a href={`mailto:${s.contact_email}`} className="muted-link">{s.contact_email}</a></td>
                      <td className="small">{TRUST_LABEL[s.trust_group]}</td>
                      <td className="num">{num(s.lead_time_days)} days</td>
                      <td>{s.is_active ? <span className="dot-line status-delivered small">Active</span> : <span className="dot-line status-cancelled small">Inactive</span>}</td>
                      {manager ? (
                        <td>
                          <div className="po-actions">
                            <button type="button" className="btn btn-sm btn-outline" onClick={() => setEditing(editing === s.id ? null : s.id)}>Edit</button>
                            {s.is_active ? (
                              <button type="button" className="text-link small" disabled={busy === s.id} onClick={() => act(s, () => suppliers.deactivate(s.id), `${s.name} deactivated. It is no longer offered for restocking.`)}>Deactivate</button>
                            ) : (
                              <button type="button" className="text-link small" disabled={busy === s.id} onClick={() => act(s, () => suppliers.reactivate(s.id), `${s.name} is active again.`)}>Reactivate</button>
                            )}
                            {confirm === s.id ? (
                              <>
                                <button type="button" className="btn btn-sm btn-danger" disabled={busy === s.id} onClick={() => act(s, () => suppliers.remove(s.id), `${s.name} deleted.`)}>Delete</button>
                                <button type="button" className="text-link small" onClick={() => setConfirm(undefined)}>Keep</button>
                              </>
                            ) : (
                              <button type="button" className="text-link small danger-link" onClick={() => setConfirm(s.id)} aria-label={`Delete ${s.name}`}>Delete</button>
                            )}
                          </div>
                          {confirm === s.id ? <span className="small muted" style={{ display: "block", marginTop: 4 }}>Deletes the supplier and its product list. Only possible if nothing was ever ordered from it.</span> : null}
                          {message?.id === s.id ? <span className={`small ${message.ok ? "stock-in" : "field-error"}`} role={message.ok ? "status" : "alert"} style={{ display: "block", marginTop: 4 }}>{message.text}</span> : null}
                        </td>
                      ) : null}
                    </tr>
                    {editing === s.id ? (
                      <tr className="units-row">
                        <td colSpan={cols}>
                          <SupplierForm
                            initial={s}
                            submitLabel="Save changes"
                            onCancel={() => setEditing(null)}
                            onSubmit={async (fields) => {
                              const changed = Object.fromEntries(Object.entries(fields).filter(([k, v]) => s[k as keyof SupplierFields] !== v));
                              if (Object.keys(changed).length) await suppliers.edit(s.id, changed);
                              setEditing(null);
                              setMessage({ id: s.id, ok: true, text: "Saved." });
                              state.reload();
                            }}
                          />
                        </td>
                      </tr>
                    ) : null}
                    {expanded ? (
                      <tr className="units-row">
                        <td colSpan={cols}>
                          <SupplierProducts supplier={s} />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function SupplierForm({ initial, submitLabel, onSubmit, onCancel }: {
  initial?: Supplier;
  submitLabel: string;
  onSubmit: (fields: SupplierFields) => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [email, setEmail] = useState(initial?.contact_email ?? "");
  const [lead, setLead] = useState(initial ? String(initial.lead_time_days) : "");
  const [trust, setTrust] = useState<TrustGroup>(initial?.trust_group ?? "NEW_UNTESTED");
  const [errors, setErrors] = useState<Partial<Record<"name" | "email" | "lead" | "form", string>>>({});
  const [busy, setBusy] = useState(false);
  const prefix = initial ? `ed-${initial.id}` : "new-sup";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const found = {
      name: name.trim() ? undefined : "Enter the supplier's name.",
      email: emailProblem(email),
      lead: /^\d{1,3}$/.test(lead.trim()) ? undefined : "Enter the lead time in whole days.",
    };
    setErrors(found);
    if (Object.values(found).some(Boolean)) return;
    setBusy(true);
    try {
      await onSubmit({ name: name.trim(), contact_email: email.trim().toLowerCase(), lead_time_days: Number(lead.trim()), trust_group: trust });
    } catch (err) {
      const field = (err as { body?: { field?: string } }).body?.field;
      setErrors(field === "name" ? { name: errorText(err) } : field === "contact_email" ? { email: errorText(err) } : { form: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const fieldErr = (k: keyof typeof errors) => (errors[k] ? <span className="field-error">{errors[k]}</span> : null);
  return (
    <form className="inline-form" onSubmit={submit} noValidate>
      <div className="field" style={{ flex: "2 1 200px" }}>
        <label htmlFor={`${prefix}-name`}>Name</label>
        <input id={`${prefix}-name`} className="input" value={name} onChange={(e) => setName(e.target.value)} aria-invalid={!!errors.name} />
        {fieldErr("name")}
      </div>
      <div className="field" style={{ flex: "2 1 220px" }}>
        <label htmlFor={`${prefix}-email`}>Order email</label>
        <input id={`${prefix}-email`} className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={!!errors.email} />
        {fieldErr("email")}
      </div>
      <div className="field" style={{ flex: "1 1 100px" }}>
        <label htmlFor={`${prefix}-lead`}>Lead time (days)</label>
        <input id={`${prefix}-lead`} className="input mono" inputMode="numeric" value={lead} onChange={(e) => setLead(e.target.value)} aria-invalid={!!errors.lead} />
        {fieldErr("lead")}
      </div>
      <div className="field" style={{ flex: "1 1 170px" }}>
        <label htmlFor={`${prefix}-trust`}>Terms</label>
        <select id={`${prefix}-trust`} className="select" value={trust} onChange={(e) => setTrust(e.target.value as TrustGroup)}>
          {(Object.keys(TRUST_LABEL) as TrustGroup[]).map((t) => <option key={t} value={t}>{TRUST_LABEL[t]}</option>)}
        </select>
      </div>
      <div className="form-actions">
        <button type="submit" className="btn" disabled={busy}>{busy ? "Saving" : submitLabel}</button>
        <button type="button" className="btn btn-outline" onClick={onCancel}>Cancel</button>
      </div>
      {trust === "NEW_UNTESTED" ? <p className="small muted" style={{ width: "100%" }}>Orders to a new, untested supplier need Inventory Manager approval before they are sent.</p> : null}
      {errors.form ? <p className="field-error" role="alert" style={{ width: "100%" }}>{errors.form}</p> : null}
    </form>
  );
}

function SupplierProducts({ supplier }: { supplier: Supplier }) {
  const manager = useManager();
  const detail = useApi((signal) => suppliers.get(supplier.id, signal), [supplier.id]);
  const skus = useApi((signal) => (manager ? inventory.skus({ active: true }, signal) : Promise.resolve([] as StaffSku[])), [manager]);
  const [code, setCode] = useState("");
  const [cost, setCost] = useState("");
  const [confirm, setConfirm] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>();

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setMessage(undefined);
    try {
      await action();
      setMessage({ ok: true, text: done });
      setConfirm(undefined);
      detail.reload();
      return true;
    } catch (err) {
      setMessage({ ok: false, text: errorText(err) });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (!code) return setMessage({ ok: false, text: "Choose a product." });
    const problem = costProblem(cost);
    if (problem) return setMessage({ ok: false, text: problem });
    if (await run(() => suppliers.link(supplier.id, code, cost.trim()), `${supplier.name} now supplies ${code}.`)) {
      setCode("");
      setCost("");
    }
  };

  if (detail.error) return <ErrorState error={detail.error} onRetry={detail.reload} title="Products did not load" />;
  if (!detail.data) return <TableSkeleton rows={2} cols={4} />;
  const sold = new Set(detail.data.skus.map((l) => l.sku_code));
  const addable = skus.data?.filter((s) => !sold.has(s.code)) ?? [];

  return (
    <div className="units">
      {detail.data.skus.length === 0 ? (
        <p className="small muted" style={{ marginBottom: 12 }}>{supplier.name} has no products yet.</p>
      ) : (
        <table className="table units-table">
          <caption className="visually-hidden">Products {supplier.name} sells</caption>
          <thead>
            <tr>
              <th scope="col">SKU</th>
              <th scope="col">Product</th>
              <th scope="col" className="num">Unit cost</th>
              <th scope="col">Preferred</th>
              {manager ? <th scope="col"><span className="visually-hidden">Remove</span></th> : null}
            </tr>
          </thead>
          <tbody>
            {detail.data.skus.map((l) => (
              <tr key={l.sku_code}>
                <td className="mono small">{l.sku_code}</td>
                <td className="small">{l.product}</td>
                <td className="num">
                  {manager ? (
                    <CostEditor value={l.unit_cost} label={`Unit cost of ${l.sku_code}`} busy={busy}
                      onSave={(c) => run(() => suppliers.link(supplier.id, l.sku_code, c), `Cost of ${l.sku_code} saved.`)} />
                  ) : money(l.unit_cost)}
                </td>
                <td className="small">{l.is_preferred ? "Yes" : manager ? (
                  <button type="button" className="text-link small" disabled={busy} onClick={() => run(() => suppliers.setPreferred(supplier.id, l.sku_code), `${supplier.name} is now preferred for ${l.sku_code}.`)}>Make preferred</button>
                ) : "—"}</td>
                {manager ? (
                  <td>
                    {confirm === l.sku_code ? (
                      <span className="po-actions">
                        <button type="button" className="btn btn-sm btn-danger" disabled={busy} onClick={() => run(() => suppliers.unlink(supplier.id, l.sku_code), `${l.sku_code} removed from ${supplier.name}.`)}>Remove</button>
                        <button type="button" className="text-link small" onClick={() => setConfirm(undefined)}>Keep</button>
                      </span>
                    ) : (
                      <button type="button" className="text-link small" onClick={() => setConfirm(l.sku_code)} aria-label={`Remove ${l.sku_code} from ${supplier.name}`}>Remove</button>
                    )}
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {manager ? (
        <form className="adjust" onSubmit={add} style={{ marginTop: 12 }} noValidate>
          <label className="visually-hidden" htmlFor={`ap-${supplier.id}`}>Product to add</label>
          <select id={`ap-${supplier.id}`} className="select" value={code} onChange={(e) => setCode(e.target.value)} style={{ maxWidth: 320 }}>
            <option value="">Add a product…</option>
            {addable.map((s) => <option key={s.code} value={s.code}>{s.code} · {s.product.name}</option>)}
          </select>
          <label className="visually-hidden" htmlFor={`ac-${supplier.id}`}>Unit cost</label>
          <input id={`ac-${supplier.id}`} className="input mono" inputMode="decimal" placeholder="Cost" value={cost} onChange={(e) => setCost(e.target.value)} />
          <button type="submit" className="btn btn-sm" disabled={busy}>Add</button>
        </form>
      ) : null}
      {message ? <p className={`small ${message.ok ? "stock-in" : "field-error"}`} role={message.ok ? "status" : "alert"} style={{ marginTop: 8 }}>{message.text}</p> : null}
    </div>
  );
}
