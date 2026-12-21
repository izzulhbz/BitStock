// Thin-line functional icons (1.5px stroke, black). Decorative use is not allowed.
import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

function Svg({ size = 22, children, ...rest }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5}
      strokeLinecap="square" aria-hidden="true" focusable="false" {...rest}>
      {children}
    </svg>
  );
}

export const SearchIcon = (p: IconProps) => <Svg {...p}><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 5 5" /></Svg>;
export const UserIcon = (p: IconProps) => <Svg {...p}><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" /></Svg>;
export const CartIcon = (p: IconProps) => <Svg {...p}><path d="M3 4h2.5l2.2 11h11l2-8H6.5" /><circle cx="9" cy="19.5" r="1.2" /><circle cx="17" cy="19.5" r="1.2" /></Svg>;
export const MenuIcon = (p: IconProps) => <Svg {...p}><path d="M3 6h18M3 12h18M3 18h18" /></Svg>;
export const CloseIcon = (p: IconProps) => <Svg {...p}><path d="m5 5 14 14M19 5 5 19" /></Svg>;
export const ChevronRight = (p: IconProps) => <Svg {...p}><path d="m9 5 7 7-7 7" /></Svg>;
export const ChevronLeft = (p: IconProps) => <Svg {...p}><path d="m15 5-7 7 7 7" /></Svg>;
export const ChevronDown = (p: IconProps) => <Svg {...p}><path d="m5 9 7 7 7-7" /></Svg>;
export const PlusIcon = (p: IconProps) => <Svg {...p}><path d="M12 5v14M5 12h14" /></Svg>;
export const MinusIcon = (p: IconProps) => <Svg {...p}><path d="M5 12h14" /></Svg>;
export const FilterIcon = (p: IconProps) => <Svg {...p}><path d="M4 6h16M7 12h10M10 18h4" /></Svg>;
export const GridIcon = (p: IconProps) => <Svg {...p}><path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" /></Svg>;
export const ListIcon = (p: IconProps) => <Svg {...p}><path d="M4 6h16M4 12h16M4 18h16" /></Svg>;
export const SortIcon = ({ dir, ...p }: IconProps & { dir?: "asc" | "desc" | null }) => (
  <Svg size={12} {...p}>
    {dir === "asc" ? <path d="m6 15 6-6 6 6" /> : dir === "desc" ? <path d="m6 9 6 6 6-6" /> : <path d="m7 10 5-5 5 5M7 14l5 5 5-5" />}
  </Svg>
);
export const ChatIcon = (p: IconProps) => <Svg {...p}><path d="M4 4h16v12h-9l-4 4v-4H4z" /><path d="M8 10h.01M12 10h.01M16 10h.01" strokeWidth={2} /></Svg>;
export const TrashIcon = (p: IconProps) => <Svg {...p}><path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13" /></Svg>;

// Social marks, drawn as simple outlines.
// export const InstagramIcon = (p: IconProps) => <Svg {...p}><rect x="4" y="4" width="16" height="16" rx="4" /><circle cx="12" cy="12" r="3.5" /><path d="M17 7h.01" /></Svg>;
// export const YoutubeIcon = (p: IconProps) => <Svg {...p}><rect x="3" y="6" width="18" height="12" rx="3" /><path d="m10 9.5 4.5 2.5-4.5 2.5z" /></Svg>;
// export const LinkedinIcon = (p: IconProps) => <Svg {...p}><rect x="4" y="4" width="16" height="16" /><path d="M8 10v6M8 7.5v.01M12 16v-6M12 12.5c0-1.5 1-2.5 2.2-2.5S16 11 16 12.5V16" /></Svg>;

/** Placeholder line drawing of a part, shown until real product photography arrives. */
export const PartOutline = (p: IconProps) => (
  <svg viewBox="0 0 120 80" fill="none" stroke="currentColor" strokeWidth={1.25} aria-hidden="true" {...p}>
    <rect x="30" y="18" width="60" height="44" />
    {[24, 34, 44, 54].map((y) => (
      <g key={y}>
        <path d={`M18 ${y + 2}h12M90 ${y + 2}h12`} />
      </g>
    ))}
    <circle cx="38" cy="26" r="2.5" />
  </svg>
);
