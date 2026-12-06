import { useEffect, useId, useState } from "react";
import { MinusIcon, PlusIcon } from "./Icons";

/** Quantity input with − / + buttons. Calls onChange with whole numbers ≥ min. */
export function QtyStepper({ value, onChange, min = 1, max, step = 1, size, label = "Quantity", disabled }: {
  value: number;
  onChange: (qty: number) => void;
  min?: number;
  max?: number;
  step?: number;
  size?: "sm";
  label?: string;
  disabled?: boolean;
}) {
  const id = useId();
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);

  const clamp = (n: number) => {
    let next = Math.max(min, Math.round(n / step) * step || min);
    if (max !== undefined) next = Math.min(max, next);
    return next;
  };

  const commit = () => {
    const parsed = parseInt(text, 10);
    const next = Number.isFinite(parsed) ? clamp(parsed) : value;
    setText(String(next));
    if (next !== value) onChange(next);
  };

  return (
    <div className={`stepper${size === "sm" ? " stepper-sm" : ""}`}>
      <label htmlFor={id} className="visually-hidden">{label}</label>
      <button type="button" aria-label="Decrease quantity" disabled={disabled || value <= min} onClick={() => onChange(clamp(value - step))}>
        <MinusIcon size={16} />
      </button>
      <input
        id={id}
        type="number"
        inputMode="numeric"
        min={min}
        max={max}
        step={step}
        value={text}
        disabled={disabled}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") commit();
        }}
      />
      <button type="button" aria-label="Increase quantity" disabled={disabled || (max !== undefined && value >= max)} onClick={() => onChange(clamp(value + step))}>
        <PlusIcon size={16} />
      </button>
    </div>
  );
}
