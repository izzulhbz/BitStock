import { PartOutline } from "./Icons";

// Photos live in src/assets/images/ under the names the placeholders give, e.g.
// src/assets/images/product/GPU-4060TI-16G-1.jpg or hero/gpu-bench.webp (any of jpg, jpeg, png, webp).
// Vite bundles whatever is there; a spot with no file keeps its placeholder.
const FILES = import.meta.glob("../assets/images/**/*.{jpg,jpeg,png,webp}", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>;

const BY_NAME = new Map(
  Object.entries(FILES).map(([path, url]) => [path.replace(/^.*assets\/images\//, "").replace(/\.\w+$/, ""), url]),
);

/** The bundled photo for a placeholder name, if there is one. A product's main photo answers to CODE and CODE-1. */
export function imageUrl(name: string): string | undefined {
  const base = name.replace(/\.\w+$/, "");
  const direct = BY_NAME.get(base);
  if (direct) return direct;
  if (!base.startsWith("product/")) return undefined;
  // Codes can end in digits (RAM-VEN-32), so a bare name always tries its "-1" photo; a missing extra
  // angle (CODE-2) just looks for CODE-2-1, which never exists.
  return base.endsWith("-1") ? BY_NAME.get(base.slice(0, -2)) : BY_NAME.get(`${base}-1`);
}

/**
 * A photo, or a stand-in when its file is not there yet. `name` says which photo belongs here,
 * so the placeholders double as the shot list. Product photos are shown whole on the grey
 * background; other photos fill their frame.
 */
export function ImagePlaceholder({ alt, name, className = "", ratio, showLabel = false, eager = false }: {
  alt: string;
  name: string;
  className?: string;
  ratio?: string;
  showLabel?: boolean;
  /** Load at once rather than when scrolled near (for banners that swap in without scrolling). */
  eager?: boolean;
}) {
  const url = imageUrl(name);
  const style = ratio ? { aspectRatio: ratio } : undefined;
  if (url) {
    const fit = name.startsWith("product/") ? " img-product" : "";
    return (
      <div className={`img-ph has-img${fit} ${className}`} data-image={name} style={style}>
        <img src={url} alt={alt} loading={eager ? "eager" : "lazy"} decoding="async" draggable={false} />
      </div>
    );
  }
  return (
    <div className={`img-ph ${className}`} role="img" aria-label={alt} data-image={name} style={style}>
      <PartOutline />
      {showLabel ? <span className="img-ph-label">{name}</span> : null}
    </div>
  );
}
