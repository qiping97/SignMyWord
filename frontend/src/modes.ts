import type { Mode, Style } from "./api";

export const MODES: { id: Mode; emoji: string; name: string; short: string; about: string }[] = [
  {
    id: "visualize",
    emoji: "🎨",
    name: "Visualize My World",
    short: "Visualize",
    about: "Sign something and see it as a picture.",
  },
  {
    id: "learn",
    emoji: "🌱",
    name: "Learn Through My World",
    short: "Learn",
    about: "Tap the things in your picture to see their signs, then practice signing.",
  },
  {
    id: "cocreate",
    emoji: "📖",
    name: "Co-create and Explore",
    short: "Co-create",
    about: "Build a story one sentence and one picture at a time, on your own or with AI ideas.",
  },
];

export const STYLES: { id: Style; name: string }[] = [
  { id: "storybook", name: "Storybook" },
  { id: "cartoon", name: "Cartoon" },
  { id: "comic", name: "Comic book" },
  { id: "watercolor", name: "Watercolor" },
  { id: "clay", name: "3D clay" },
  { id: "photo", name: "Realistic" },
];
