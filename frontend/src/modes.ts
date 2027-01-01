import type { Mode } from "./api";
import type { ArtName } from "./components/Pixel";

export const MODES: { id: Mode; art: ArtName; card: string; name: string; short: string; about: string }[] = [
  {
    id: "visualize",
    art: "wand",
    card: "bg-haze",
    name: "Visualize My World",
    short: "Visualize",
    about: "Sign something and see it as a picture.",
  },
  {
    id: "learn",
    art: "book",
    card: "bg-meadow",
    name: "Learn Through My World",
    short: "Learn",
    about: "Tap the things in your picture to see their signs, then practice signing.",
  },
  {
    id: "cocreate",
    art: "globe",
    card: "bg-honey",
    name: "Co-create and Explore",
    short: "Co-create",
    about: "Build a story one sentence and one picture at a time, on your own or with AI ideas.",
  },
];
