import mark from "../assets/mark.png";

/** The name of a colorful picture in assets/art. */
export type ArtName =
  | "wand" | "book" | "globe" | "heart" | "star" | "sparkle" | "cloud" | "leaf" | "flower" | "hand"
  | "chest" | "tree" | "tree_gold" | "bush" | "sprout" | "mushroom" | "signpost";

/** The name of a one-color control icon in assets/ui. */
export type IconName =
  | "arrow-left" | "book-open" | "camera" | "check" | "chevron-down" | "close" | "home" | "images" | "message" | "pencil"
  | "play" | "plus" | "refresh" | "save" | "search" | "trash" | "undo" | "upload";

const ART = import.meta.glob<string>("../assets/art/*.svg", { eager: true, query: "?url", import: "default" });
const ICONS = import.meta.glob<string>("../assets/ui/*.svg", { eager: true, query: "?raw", import: "default" });

/** A colorful pixel picture. It never carries meaning on its own, so screen readers skip it. Sizes in steps of 16 stay sharp. */
export function Art({ name, size = 32, className = "" }: { name: ArtName; size?: number; className?: string }) {
  return <img src={ART[`../assets/art/${name}.svg`]} alt="" width={size} height={size} draggable={false} className={`shrink-0 ${className}`} />;
}

/** A control icon in the color of the text around it. */
export function Icon({ name, className = "size-6" }: { name: IconName; className?: string }) {
  return <span aria-hidden className={`inline-block shrink-0 [&>svg]:size-full ${className}`} dangerouslySetInnerHTML={{ __html: ICONS[`../assets/ui/${name}.svg`] }} />;
}

/** The globe from the logo with the app's name. */
export function Brand() {
  return (
    <span className="inline-flex items-center gap-2 font-display text-xl font-semibold">
      <img src={mark} alt="" width={46} height={40} />
      SignMyWorld
    </span>
  );
}

const SPOTS = ["-top-3 -left-2", "-top-4 left-1/3", "-top-3 right-1/4", "top-1/4 -right-3", "bottom-1/4 -left-3", "-bottom-3 right-6"];

/** A short burst around the edge of its parent, which must be `relative`. Invisible when motion is reduced. */
export function Sparkles() {
  return (
    <span aria-hidden className="pointer-events-none absolute inset-0 z-10">
      {SPOTS.map((spot, i) => (
        <span key={spot} className={`sparkle absolute ${spot}`} style={{ animationDelay: `${i * 90}ms` }}>
          <Art name={i % 3 === 2 ? "star" : "sparkle"} size={i % 2 ? 24 : 32} />
        </span>
      ))}
    </span>
  );
}
