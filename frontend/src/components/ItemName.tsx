// How a part is named to shoppers: the product name, with what sets this SKU apart from its
// siblings under it (e.g. "16 GB"). The SKU code stays out; quick view and the product page show it.
import { Link } from "react-router-dom";
import { useVariantOf } from "../state/catalogue";

export function ItemName({ code, name, href }: { code: string; name: string; href?: string }) {
  const variant = useVariantOf()(code);
  return (
    <span className="item-name">
      {href ? (
        <Link to={href}>
          {name}
          {variant ? <span className="visually-hidden">, {variant}</span> : null}
        </Link>
      ) : (
        <span>{name}</span>
      )}
      {variant ? <span className="item-variant" aria-hidden={href ? true : undefined}>{variant}</span> : null}
    </span>
  );
}

/** The same as one line of text, e.g. "MSI GeForce RTX 4060 Ti Ventus 2X (16 GB)", for messages. */
export function useItemLabel(): (code: string, name: string) => string {
  const variantOf = useVariantOf();
  return (code, name) => {
    const variant = variantOf(code);
    return variant ? `${name} (${variant})` : name;
  };
}
