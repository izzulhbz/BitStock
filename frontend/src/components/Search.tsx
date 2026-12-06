// Search panel: part numbers and keywords. Suggestions come from the catalogue search
// endpoint (debounced); the API has no separate autocomplete endpoint.
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { shop } from "../api/endpoints";
import type { CatalogueItem } from "../api/types";
import { money } from "../lib/format";
import { CloseIcon, SearchIcon } from "./Icons";
import { StockStatus } from "./Status";

export function SearchPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const listId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");
  const [results, setResults] = useState<CatalogueItem[]>();
  const [active, setActive] = useState(-1);
  const [failed, setFailed] = useState(false);

  useEffect(() => input.current?.focus(), []);

  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) {
      setResults(undefined);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      shop
        .catalogue(term, controller.signal)
        .then((data) => {
          setResults(data.slice(0, 6));
          setFailed(false);
          setActive(-1);
        })
        .catch(() => !controller.signal.aborted && setFailed(true));
    }, 200);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [q]);

  const go = (path: string) => {
    onClose();
    navigate(path);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (active >= 0 && results?.[active]) go(`/p/${encodeURIComponent(results[active].code)}`);
    else if (q.trim()) go(`/search?q=${encodeURIComponent(q.trim())}`);
  };

  const onKeyDown = (e: ReactKeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "ArrowDown" && results?.length) {
      e.preventDefault();
      setActive((a) => Math.min(results.length - 1, a + 1));
    } else if (e.key === "ArrowUp" && results?.length) {
      e.preventDefault();
      setActive((a) => Math.max(-1, a - 1));
    }
  };

  const expanded = !!results && results.length > 0;

  return (
    <div className="search-panel" role="search">
      <div className="wrap">
        <form onSubmit={submit} className="search-field">
          <SearchIcon />
          <label htmlFor="site-search" className="visually-hidden">Search by part number or keyword</label>
          <input
            ref={input}
            id="site-search"
            type="search"
            autoComplete="off"
            spellCheck={false}
            placeholder="Part number or keyword, e.g. GPU-4060TI-16G, ssd"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={onKeyDown}
            role="combobox"
            aria-expanded={expanded}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
          />
          <button type="button" className="icon-btn" aria-label="Close search" onClick={onClose}>
            <CloseIcon />
          </button>
        </form>
        <ul className="suggestions" id={listId} role="listbox" aria-label="Matching parts">
          {results?.map((item, i) => (
            <li key={item.code} role="presentation">
              <Link
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                to={`/p/${encodeURIComponent(item.code)}`}
                onClick={onClose}
                tabIndex={-1}
              >
                <span className="mono" style={{ fontWeight: 600 }}>{item.code}</span>
                <span className="small">
                  {item.name}
                  <br />
                  <StockStatus available={item.available} />
                </span>
                <span className="mono small">{money(item.unit_price)}</span>
              </Link>
            </li>
          ))}
        </ul>
        <div className="search-foot small muted" aria-live="polite">
          {failed ? "Suggestions are unavailable. Press Enter to search." : null}
          {results && results.length === 0 ? <>No parts match “{q.trim()}”. Check the part number or try a shorter keyword.</> : null}
          {results && results.length > 0 ? (
            <button type="button" className="text-link" onClick={() => go(`/search?q=${encodeURIComponent(q.trim())}`)}>
              See all results for “{q.trim()}”
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
