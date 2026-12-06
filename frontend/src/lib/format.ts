// Number, money and date formatting. Prices are SGD.
const sgd = new Intl.NumberFormat("en-SG", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const whole = new Intl.NumberFormat("en-SG");

export function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return `S$${sgd.format(Number(value))}`;
}

export function num(value: number): string {
  return whole.format(value);
}

export function date(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("en-SG", { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-SG", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function grams(value: number): string {
  return value >= 1000 ? `${(value / 1000).toLocaleString("en-SG", { maximumFractionDigits: 2 })} kg` : `${num(value)} g`;
}
