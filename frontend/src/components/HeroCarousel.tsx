// Home page hero: featured product ranges that take turns. Follows the WAI-ARIA carousel pattern:
// it pauses while the pointer or keyboard focus is inside, and never moves on its own when the
// visitor asks for reduced motion.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "./Icons";

/** How long each slide shows, in ms. The progress bar in the active dot runs for the same time. */
export const SLIDE_MS = 7000;

export interface HeroSlide {
  id: string;
  /** Short name for the dots and screen readers, e.g. "Graphics cards". */
  label: string;
  media: ReactNode;
  content: ReactNode;
}

function usePrefersReducedMotion(): boolean {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);
  useEffect(() => {
    const list = window.matchMedia(query);
    const onChange = () => setReduced(list.matches);
    list.addEventListener("change", onChange);
    return () => list.removeEventListener("change", onChange);
  }, []);
  return reduced;
}

export function HeroCarousel({ slides, label }: { slides: HeroSlide[]; label: string }) {
  const reducedMotion = usePrefersReducedMotion();
  const [index, setIndex] = useState(0);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const touchX = useRef<number | null>(null);

  const count = slides.length;
  const current = Math.min(index, Math.max(0, count - 1));
  const go = (next: number) => setIndex(((next % count) + count) % count);

  if (!count) return null;
  const running = !reducedMotion && !hovered && !focused && count > 1;

  return (
    <section
      className="hero hero-carousel"
      aria-roledescription="carousel"
      aria-label={label}
      data-static={reducedMotion ? "" : undefined}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setFocused(false);
      }}
      onTouchStart={(e) => {
        touchX.current = e.touches[0].clientX;
      }}
      onTouchEnd={(e) => {
        if (touchX.current === null) return;
        const dx = e.changedTouches[0].clientX - touchX.current;
        touchX.current = null;
        if (Math.abs(dx) > 50) go(current + (dx < 0 ? 1 : -1));
      }}
    >
      <div className="hero-slides" aria-live={running ? "off" : "polite"}>
        {slides.map((slide, i) => (
          <div
            key={slide.id}
            className={`hero-slide${i === current ? " is-active" : ""}`}
            role="group"
            aria-roledescription="slide"
            aria-label={`${i + 1} of ${count}: ${slide.label}`}
            aria-hidden={i !== current}
            inert={i !== current}
          >
            {slide.media}
            <div className="wrap hero-copy">{slide.content}</div>
          </div>
        ))}
      </div>

      {count > 1 ? (
        <div className="wrap hero-controls">
          <button type="button" className="hero-btn" aria-label="Previous slide" onClick={() => go(current - 1)}>
            <ChevronLeft size={18} />
          </button>
          <div className="hero-dots">
            {slides.map((slide, i) => (
              <button
                key={slide.id}
                type="button"
                className={`hero-dot${i === current ? " is-active" : ""}`}
                aria-label={`Show slide ${i + 1}: ${slide.label}`}
                aria-current={i === current ? "true" : undefined}
                onClick={() => go(i)}
              >
                <span className="hero-dot-bar">
                  {i === current && !reducedMotion ? (
                    <span
                      // a new key restarts the bar on every slide change
                      key={`${slide.id}-${current}`}
                      className="hero-dot-fill"
                      style={{ animationDuration: `${SLIDE_MS}ms`, animationPlayState: running ? "running" : "paused" }}
                      onAnimationEnd={() => go(current + 1)}
                    />
                  ) : null}
                </span>
              </button>
            ))}
          </div>
          <button type="button" className="hero-btn" aria-label="Next slide" onClick={() => go(current + 1)}>
            <ChevronRight size={18} />
          </button>
        </div>
      ) : null}
    </section>
  );
}
