import { create } from "zustand";
import { api, type Config, type LookupResult, type Mode, type Story } from "./api";

export type Page = { name: "home" } | { name: "story"; id: string } | { name: "memories" };

export function readPage(): Page {
  const [, name, id] = location.hash.split("/");
  if (name === "story" && id) return { name, id };
  return name === "memories" ? { name } : { name: "home" };
}

export function go(page: Page): void {
  location.hash = page.name === "home" ? "/" : "id" in page ? `/${page.name}/${page.id}` : `/${page.name}`;
}

// Each mode has its own work: the story last open in it, remembered by this browser.
const workKey = (mode: Mode) => `current-${mode}`;

interface State {
  config: Config | null;
  story: Story | null;
  error: string | null;
  sign: (LookupResult & { objectId?: string }) | null; // what the sign panel plays. No `signs` means the avatar.
  understood: string[]; // what practice was understood as since the story was opened, for the helper
  watched: string[]; // the signs looked at since then
  videos: Record<string, Blob>; // signing videos by step id. They stay in this page unless the user saves them.

  /** Runs an action, shows its error if it fails, and says whether it worked. */
  attempt: (action: () => Promise<Story | void>) => Promise<boolean>;
  /** Goes to the work of that mode, or starts some. */
  enter: (mode: Mode) => Promise<boolean>;
  /** Starts afresh in a mode, or from an earlier picture. */
  begin: (mode: Mode, from?: { story_id: string; step_id: string }) => Promise<boolean>;
  open: (id: string) => Promise<void>;
  poll: () => Promise<void>;
  /** Plays a word or sentence in the sign panel, from the dictionary if it is there. */
  showSign: (text: string, objectId?: string) => Promise<boolean>;
}

/** Puts an entry last, once, and keeps the newest 20. */
export const addNewest = (list: string[], entry: string) => [...list.filter((e) => e !== entry), entry].slice(-20);

export const useStore = create<State>((set, get) => ({
  config: null,
  story: null,
  error: null,
  sign: null,
  understood: [],
  watched: [],
  videos: {},

  attempt: async (action) => {
    set({ error: null });
    try {
      const story = await action();
      // The user may have moved to another story while this was on its way.
      if (story && story.id === get().story?.id) set({ story });
      return true;
    } catch (error) {
      set({ error: (error as Error).message });
      return false;
    }
  },

  enter: async (mode) => {
    const id = localStorage.getItem(workKey(mode));
    const known = id && (await api.story(id).catch(() => null)); // it may have been deleted
    if (!known || !known.steps.length) return get().begin(mode);
    go({ name: "story", id: known.id });
    return true;
  },

  begin: (mode, from) =>
    get().attempt(async () => {
      const story = await api.create(mode, from);
      go({ name: "story", id: story.id });
    }),

  open: async (id) => {
    set({ story: null, error: null, sign: null, understood: [], watched: [] });
    try {
      const story = await api.story(id);
      localStorage.setItem(workKey(story.mode), id);
      set({ story });
    } catch (error) {
      set({ error: (error as Error).message });
      go({ name: "home" });
    }
  },

  showSign: (text, objectId) =>
    get().attempt(async () => {
      const found = await api.lookup(text);
      set((s) => ({ sign: { ...found, objectId }, watched: addNewest(s.watched, text) }));
    }),

  poll: async () => {
    const before = get().story;
    if (!before) return;
    try {
      const story = await api.story(before.id);
      // Skip the answer if an action changed the story in the meantime.
      if (get().story === before) set({ story });
    } catch {
      // The next poll tries again.
    }
  },
}));
