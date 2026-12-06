// Loading, empty and error states shared by every data view.
import type { CSSProperties, ReactNode } from "react";
import { ApiError } from "../api/client";

export function errorText(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 0) return err.message;
    if (err.status >= 500) return "The server had a problem with that request. Try again in a moment.";
    return err.message;
  }
  return "Something went wrong loading this page.";
}

export function ErrorState({ error, onRetry, title = "Could not load this" }: { error: unknown; onRetry?: () => void; title?: string }) {
  return (
    <div className="state-block" role="alert">
      <h2>{title}</h2>
      <p className="muted">{errorText(error)}</p>
      {onRetry ? (
        <button type="button" className="btn btn-outline" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="state-block">
      <h2>{title}</h2>
      {children ? <p className="muted">{children}</p> : null}
      {action}
    </div>
  );
}

export function Notice({ tone, title, children }: { tone?: "warn" | "error" | "ok"; title?: string; children: ReactNode }) {
  return (
    <div className={`notice${tone ? ` notice-${tone}` : ""}`} role={tone === "error" ? "alert" : "status"}>
      {title ? <strong>{title}</strong> : null}
      {children}
    </div>
  );
}

export function Skeleton({ className = "", style }: { className?: string; style?: CSSProperties }) {
  return <span className={`sk ${className}`} style={style} aria-hidden="true" />;
}

export function CardSkeleton() {
  return (
    <div aria-hidden="true">
      <Skeleton style={{ aspectRatio: "1 / 1" }} />
      <Skeleton className="sk-line w-40" style={{ marginTop: 14 }} />
      <Skeleton className="sk-line w-80" />
      <Skeleton className="sk-line w-60" />
      <Skeleton className="sk-line w-40" style={{ height: 16 }} />
    </div>
  );
}

export function GridSkeleton({ count = 8 }: { count?: number }) {
  return (
    <>
      <span className="visually-hidden" role="status">Loading parts</span>
      {Array.from({ length: count }, (_, i) => (
        <CardSkeleton key={i} />
      ))}
    </>
  );
}

export function TableSkeleton({ rows = 6, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="table-wrap" aria-hidden="true">
      <span className="visually-hidden" role="status">Loading</span>
      <table className="table">
        <tbody>
          {Array.from({ length: rows }, (_, r) => (
            <tr key={r}>
              {Array.from({ length: cols }, (_, c) => (
                <td key={c}>
                  <Skeleton className="sk-line" style={{ marginTop: 0, width: c === 0 ? "70%" : "50%" }} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
