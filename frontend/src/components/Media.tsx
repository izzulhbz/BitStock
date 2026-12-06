import { PartOutline } from "./Icons";

/**
 * Stand-in for product and editorial photography. `name` says which photo belongs here,
 * so the placeholders double as the shot list.
 */
export function ImagePlaceholder({ alt, name, className = "", ratio, showLabel = false }: {
  alt: string;
  name: string;
  className?: string;
  ratio?: string;
  showLabel?: boolean;
}) {
  return (
    <div className={`img-ph ${className}`} role="img" aria-label={alt} data-image={name} style={ratio ? { aspectRatio: ratio } : undefined}>
      <PartOutline />
      {showLabel ? <span className="img-ph-label">{name}</span> : null}
    </div>
  );
}
