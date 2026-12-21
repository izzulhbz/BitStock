// The staff frame: dark bar with the sections a role can open, and the sign-in gate.
// Inventory roles (Inventory Manager, Warehouse Staff) see Stock, Restock, Suppliers and Orders;
// Orders-only roles (sales, service, operations) see Orders.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useOutletContext } from "react-router-dom";
import { useAuth } from "../state/auth";
import { Skeleton, TableSkeleton } from "./Feedback";
import { Logo } from "./Header";
import { StaffAssistant } from "./StaffAssistant";

export const INVENTORY_MANAGER = "Inventory Manager";

export default function StaffLayout() {
  const { session, ready, signOut } = useAuth();
  const location = useLocation();
  const [drafts, setDrafts] = useState(0); // how many times the assistant has drafted purchase orders
  const onDrafted = useCallback(() => setDrafts((n) => n + 1), []);
  if (!ready) {
    return (
      <>
        <header className="staff-bar"><div className="wrap"><Logo /></div></header>
        <main id="main" className="wrap staff" aria-busy="true">
          <Skeleton style={{ height: 56, width: "30%", margin: "40px 0 32px" }} />
          <TableSkeleton rows={6} cols={6} />
        </main>
      </>
    );
  }
  if (session.kind === "guest") return <Navigate to={`/sign-in?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  if (session.kind !== "staff") {
    return (
      <main id="main" className="wrap narrow" style={{ paddingTop: 64 }}>
        <h1>Staff only</h1>
        <p className="muted" style={{ margin: "16px 0 32px" }}>
          These pages are for BitStock staff. You are signed in as a customer.
        </p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Link to="/account/orders" className="btn">Your orders</Link>
          <Link to="/" className="btn btn-outline">Back to the store</Link>
        </div>
      </main>
    );
  }

  const roles = session.roles.length ? session.roles.join(", ") : "Orders staff";
  return (
    <>
      <header className="staff-bar">
        <div className="wrap">
          <Logo />
          <nav className="staff-nav" aria-label="Staff">
            {session.inventory ? (
              <>
                <NavLink to="/staff/inventory">Stock</NavLink>
                <NavLink to="/staff/restock">Restock</NavLink>
                <NavLink to="/staff/suppliers">Suppliers</NavLink>
              </>
            ) : null}
            <NavLink to="/staff/orders">Orders</NavLink>
          </nav>
          <span className="spacer" />
          <span className="small staff-who">{session.username} · {roles}</span>
          <Link to="/" className="small">Storefront</Link>
          <button type="button" className="text-link small" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main id="main" className="wrap staff">
        <Outlet context={drafts} />
      </main>
      <StaffAssistant session={session} onDrafted={onDrafted} />
    </>
  );
}

/** Runs `reload` when the assistant has drafted purchase orders, so the page underneath shows them. */
export function useNewDrafts(reload: () => void): void {
  const drafts = useOutletContext<number>();
  const seen = useRef(drafts);
  useEffect(() => {
    if (drafts === seen.current) return;
    seen.current = drafts;
    reload();
  });
}

/** /staff on its own: the first section this role can open. */
export function StaffHome() {
  const { session } = useAuth();
  return <Navigate to={session.kind === "staff" && session.inventory ? "/staff/inventory" : "/staff/orders"} replace />;
}

/** Stock and restock need an Inventory role; other staff are told so instead of seeing errors. */
export function RequireInventory({ children, title }: { children: ReactNode; title: string }) {
  const { session } = useAuth();
  if (session.kind === "staff" && session.inventory) return <>{children}</>;
  return (
    <div className="narrow" style={{ paddingTop: 48 }}>
      <h1>{title}</h1>
      <p className="muted" style={{ margin: "16px 0 32px" }}>
        This page needs an Inventory Manager or Warehouse Staff account.
      </p>
      <Link to="/staff/orders" className="btn">Go to orders</Link>
    </div>
  );
}

export function isManager(roles: string[]): boolean {
  return roles.includes(INVENTORY_MANAGER);
}
