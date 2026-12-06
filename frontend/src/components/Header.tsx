import { useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import type { ProductType } from "../api/types";
import { ALL_PRODUCTS, CLEARANCE, MENU_FEATURE, inType } from "../lib/catalogue";
import { useAuth } from "../state/auth";
import { useCart } from "../state/cart";
import { useCatalogue } from "../state/catalogue";
import { CartIcon, ChevronLeft, ChevronRight, CloseIcon, MenuIcon, SearchIcon, UserIcon } from "./Icons";
import { ImagePlaceholder } from "./Media";
import { useFocusTrap } from "./Overlay";
import { SearchPanel } from "./Search";

export function Logo() {
  return (
    <Link to="/" className="logo" aria-label="BitStock home">
      <span className="logo-mark" aria-hidden="true">
        {/* four bits: three in the text colour, one in the brand orange */}
        <svg width="100%" height="100%" viewBox="0 0 24 24">
          <rect x="0" y="0" width="11" height="11" fill="currentColor" />
          <rect x="13" y="0" width="11" height="11" fill="#FF4F00" />
          <rect x="0" y="13" width="11" height="11" fill="currentColor" />
          <rect x="13" y="13" width="11" height="11" fill="currentColor" />
        </svg>
      </span>
      BitStock
    </Link>
  );
}

/** A header tab: a top-level product type with the types under it, or one of the fixed listing pages. */
interface NavTab {
  slug: string;
  label: string;
  groups: ProductType[];
}

export function useNavTabs(): NavTab[] {
  const { taxonomy } = useCatalogue();
  return [
    ...taxonomy.children(null).map((t) => ({ slug: t.slug, label: t.name, groups: taxonomy.children(t.slug) })),
    { ...ALL_PRODUCTS, groups: [] },
    { ...CLEARANCE, groups: [] },
  ];
}

export function Header() {
  const { session } = useAuth();
  const tabs = useNavTabs();
  const cart = useCart();
  const location = useLocation();
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const closeTimer = useRef<number>(undefined);
  const headerRef = useRef<HTMLElement>(null);

  // Close everything on navigation.
  useEffect(() => {
    setOpenMenu(null);
    setSearchOpen(false);
    setDrawerOpen(false);
  }, [location.pathname, location.search]);

  const scheduleClose = () => {
    window.clearTimeout(closeTimer.current);
    closeTimer.current = window.setTimeout(() => setOpenMenu(null), 150);
  };
  const openNow = (slug: string) => {
    window.clearTimeout(closeTimer.current);
    setSearchOpen(false);
    setOpenMenu(slug);
  };

  const accountHref = session.kind === "customer" ? "/account/orders" : session.kind === "staff" && session.inventory ? "/staff/inventory" : "/sign-in";
  const accountLabel = session.kind === "guest" ? "Sign in" : "Your account";

  return (
    <header
      className="site-header"
      ref={headerRef}
      onKeyDown={(e) => {
        if (e.key === "Escape" && openMenu) {
          const trigger = headerRef.current?.querySelector<HTMLElement>(`[data-tab="${openMenu}"]`);
          setOpenMenu(null);
          trigger?.focus();
        }
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setOpenMenu(null);
      }}
    >
      <div className="wrap header-row">
        <button type="button" className="icon-btn menu-btn" aria-label="Open menu" aria-expanded={drawerOpen} onClick={() => setDrawerOpen(true)}>
          <MenuIcon />
        </button>
        <Logo />
        <nav className="primary-nav" aria-label="Shop by category" onMouseLeave={scheduleClose}>
          <ul>
            {tabs.map((section) => (
              <li key={section.slug} onMouseEnter={() => (section.groups.length ? openNow(section.slug) : setOpenMenu(null))}>
                <NavLink
                  to={`/c/${section.slug}`}
                  data-tab={section.slug}
                  className={({ isActive }) => `nav-tab${isActive ? " is-current" : ""}${section.slug === "clearance" ? " is-clearance" : ""}`}
                  aria-expanded={section.groups.length ? openMenu === section.slug : undefined}
                  aria-controls={section.groups.length ? `mega-${section.slug}` : undefined}
                  onKeyDown={(e) => {
                    if (e.key === "ArrowDown" && section.groups.length) {
                      e.preventDefault();
                      openNow(section.slug);
                      requestAnimationFrame(() =>
                        document.querySelector<HTMLElement>(`#mega-${section.slug} a`)?.focus(),
                      );
                    }
                  }}
                >
                  {section.label}
                </NavLink>
              </li>
            ))}
          </ul>
          {tabs.filter((s) => s.groups.length).map((section) => (
            <MegaMenu
              key={section.slug}
              section={section}
              open={openMenu === section.slug}
              onEnter={() => openNow(section.slug)}
            />
          ))}
        </nav>
        <div className="header-actions">
          <button
            type="button"
            className="icon-btn"
            aria-label="Search"
            aria-expanded={searchOpen}
            onClick={() => {
              setOpenMenu(null);
              setSearchOpen((o) => !o);
            }}
          >
            <SearchIcon />
          </button>
          <Link to={accountHref} className="icon-btn account-link" aria-label={accountLabel} title={accountLabel}>
            <UserIcon />
          </Link>
          <Link to="/cart" className="icon-btn" aria-label={`Cart, ${cart.count} ${cart.count === 1 ? "item" : "items"}`}>
            <CartIcon />
            {cart.count > 0 ? <span className="cart-count" aria-hidden="true">{cart.count > 999 ? "999+" : cart.count}</span> : null}
          </Link>
        </div>
      </div>
      {searchOpen ? <SearchPanel onClose={() => setSearchOpen(false)} /> : null}
      <MobileDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} />
    </header>
  );
}

function MegaMenu({ section, open, onEnter }: { section: NavTab; open: boolean; onEnter: () => void }) {
  const catalogue = useCatalogue();
  const inSection = catalogue.items ? inType(catalogue.items, catalogue.taxonomy, section.slug) : [];
  // "Popular": the best-stocked products in this range, from live data; each product once, at its best-stocked SKU.
  const popular = inSection
    .filter((i) => i.available > 0)
    .sort((a, b) => b.available - a.available)
    .filter((item, index, list) => list.findIndex((other) => other.name === item.name) === index)
    .slice(0, 5);
  const brands = [...new Set(inSection.map((i) => i.brand).filter((b): b is string => !!b))].sort();
  const feature = MENU_FEATURE[section.slug];

  return (
    <div className={`mega${open ? " is-open" : ""}`} id={`mega-${section.slug}`} onMouseEnter={onEnter} aria-hidden={!open}>
      <div className="wrap mega-inner">
        <div>
          <h3>{section.label}</h3>
          <ul>
            {section.groups.map((g) => (
              <li key={g.slug}>
                <Link to={`/c/${g.slug}`} tabIndex={open ? 0 : -1}>{g.name}</Link>
              </li>
            ))}
            <li>
              <Link to={`/c/${section.slug}`} tabIndex={open ? 0 : -1} style={{ fontWeight: 600 }}>
                All {section.label.toLowerCase()}
              </Link>
            </li>
          </ul>
        </div>
        <div>
          <h3>Popular</h3>
          {popular.length ? (
            <ul>
              {popular.map((item) => (
                <li key={item.code}>
                  <Link to={`/p/${encodeURIComponent(item.code)}`} tabIndex={open ? 0 : -1}>
                    {item.name}
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="small muted">Nothing in stock in this range yet.</p>
          )}
        </div>
        <div>
          <h3>Brands</h3>
          {brands.length ? (
            <ul>
              {brands.map((brand) => (
                <li key={brand}>
                  <Link to={`/c/${section.slug}?brand=${encodeURIComponent(brand)}`} tabIndex={open ? 0 : -1}>{brand}</Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="small muted">No brands listed yet.</p>
          )}
        </div>
        {feature ? (
          <Link to={`/c/${feature.slug}`} className="mega-feature" tabIndex={open ? 0 : -1}>
            <ImagePlaceholder alt="" name={`menu/${feature.slug}.jpg`} />
            <span className="mega-feature-text">
              <strong>{feature.title}</strong>
              <span className="small muted">{feature.caption}</span>
            </span>
          </Link>
        ) : null}
      </div>
    </div>
  );
}

function MobileDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { session } = useAuth();
  const tabs = useNavTabs();
  const [sub, setSub] = useState<NavTab | null>(null);
  const close = useCallback(() => {
    onClose();
    setSub(null);
  }, [onClose]);
  const ref = useFocusTrap(open, close);

  return (
    <>
      <div className={`drawer-backdrop${open ? " is-open" : ""}`} hidden={!open} onClick={close} />
      <div
        className={`drawer${open ? " is-open" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label="Menu"
        ref={ref}
        tabIndex={-1}
        aria-hidden={!open}
        style={open ? undefined : { visibility: "hidden", transition: "transform 200ms, visibility 0s 200ms" }}
      >
        <div className="drawer-head">
          {sub ? (
            <button type="button" className="text-link" onClick={() => setSub(null)} style={{ display: "flex", alignItems: "center", gap: 4, textDecoration: "none" }}>
              <ChevronLeft size={18} /> All categories
            </button>
          ) : (
            <Logo />
          )}
          <button type="button" className="icon-btn" aria-label="Close menu" onClick={close}>
            <CloseIcon />
          </button>
        </div>
        <div className="drawer-body">
          {sub ? (
            <>
              <h2 style={{ padding: "24px var(--page-pad) 8px" }}>{sub.label}</h2>
              <ul className="drawer-list is-sub">
                {sub.groups.map((g) => (
                  <li key={g.slug}>
                    <Link to={`/c/${g.slug}`}>{g.name}<ChevronRight size={18} /></Link>
                  </li>
                ))}
                <li><Link to={`/c/${sub.slug}`}>All {sub.label.toLowerCase()}<ChevronRight size={18} /></Link></li>
              </ul>
            </>
          ) : (
            <ul className="drawer-list">
              {tabs.map((section) => (
                <li key={section.slug}>
                  {section.groups.length ? (
                    <button type="button" onClick={() => setSub(section)}>
                      {section.label}
                      <ChevronRight size={20} />
                    </button>
                  ) : (
                    <Link to={`/c/${section.slug}`}>{section.label}<ChevronRight size={20} /></Link>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="drawer-foot">
          <Link to={session.kind === "guest" ? "/sign-in" : "/account/orders"}>{session.kind === "guest" ? "Sign in or create an account" : "Your orders"}</Link>
          <Link to="/track">Order status</Link>
          <Link to="/returns">Returns</Link>
          <Link to="/help">Help</Link>
        </div>
      </div>
    </>
  );
}
