import type { Mode } from "./api";
import type { ArtName } from "./components/Pixel";

export const MODES: { id: Mode; art: ArtName; card: string; name: string; short: string; about: string }[] = [
  {
    id: "visualize",
    art: "wand",
    card: "bg-haze",
    name: "Visualize My World",
    short: "Visualize",
    about: "Sign your ideas and watch them come to life in a picture!",
  },
  {
    id: "learn",
    art: "book",
    card: "bg-meadow",
    name: "Learn Through My World",
    short: "Learn",
    about: "Tap objects in your own photos or created scenes to discover and practice ASL signs!",
  },
  {
    id: "cocreate",
    art: "globe",
    card: "bg-honey",
    name: "Co-create and Explore",
    short: "Co-create",
    about: "Let your imagination lead the way, or get a little inspiration from AI to grow your story!",
  },
];
