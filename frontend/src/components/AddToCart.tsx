import { useEffect, useRef, useState } from "react";
import { useCart } from "../state/cart";
import { errorText } from "./Feedback";

/** "Add to cart" that turns into "Added" for a moment; errors show inline under it. */
export function AddToCartButton({ code, qty = 1, available, className = "", size, onAdded }: {
  code: string;
  qty?: number;
  available: number;
  className?: string;
  size?: "sm";
  onAdded?: () => void;
}) {
  const cart = useCart();
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState<string>();
  const timer = useRef<number>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const soldOut = available <= 0;

  const add = async () => {
    setState("busy");
    setError(undefined);
    try {
      await cart.add(code, qty);
      setState("done");
      onAdded?.();
      timer.current = window.setTimeout(() => setState("idle"), 1600);
    } catch (err) {
      setError(errorText(err));
      setState("idle");
    }
  };

  return (
    <div className="add-to-cart">
      <button
        type="button"
        className={`btn ${size === "sm" ? "btn-sm " : ""}${state === "done" ? "is-done " : ""}${className}`}
        onClick={add}
        disabled={soldOut || state === "busy"}
        aria-live="polite"
      >
        {soldOut ? "Out of stock" : state === "done" ? "Added" : state === "busy" ? "Adding" : "Add to cart"}
      </button>
      {error ? <p className="field-error" role="alert">{error}</p> : null}
    </div>
  );
}
