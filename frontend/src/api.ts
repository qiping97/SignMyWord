// The server's JSON API. The types mirror backend/app/models.py.

export type Mode = "visualize" | "learn" | "cocreate";

export type Style = "watercolor" | "pixel" | "storybook" | "cartoon" | "comic" | "clay" | "photo";

export interface SceneObject {
  id: string;
  label: string;
  word: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** One sentence of the story and its picture. */
export interface Step {
  id: string;
  text: string;
  source: "sign" | "ai";
  description: string;
  status: "drawing" | "ready" | "failed";
  media_id: string | null;
  finding: boolean;
  objects: SceneObject[] | null; // null until they have been looked for
  note: string | null;
  previous: object | null; // the picture before the last redraw, which undo brings back
  clip_id: string | null; // the signing video, if it was saved
}

export interface Story {
  id: string;
  title: string;
  mode: Mode;
  style: Style;
  look: string; // a style asked for in words, used instead of `style`
  saved: boolean;
  steps: Step[];
  practice: { clip_id: string; text: string }[];
}

export interface StorySummary {
  id: string;
  title: string;
  mode: Mode;
  saved: boolean;
  updated_at: number;
  steps: Step[]; // only those with a picture
}

export interface ChatLine {
  role: "user" | "helper";
  text: string;
}

export interface Config {
  entered: boolean;
  mocks: { recognition: boolean; avatar: boolean; pictures: boolean; storyteller: boolean };
}

export interface Sign {
  id: string;
  gloss: string;
}

export interface LookupResult {
  word: string;
  signs: Sign[];
}

export interface LiveSecret {
  mock?: boolean;
  secret: string;
  ice_servers: RTCIceServer[];
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && !form ? { "Content-Type": "application/json" } : undefined,
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Can't reach SignMyWorld. Check your connection.");
  }
  if (!response.ok) {
    const detail = await response.json().then((b) => b.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : "Something went wrong. Please try again.");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

function videoForm(name: string, video: Blob, fields: Record<string, string> = {}): FormData {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) form.append(key, value);
  form.append(name, video, name);
  return form;
}

const story = (id: string) => `/stories/${id}`;

export const api = {
  config: () => call<Config>("GET", "/config"),
  enter: (code: string) => call("POST", "/enter", { code }),
  stories: () => call<StorySummary[]>("GET", "/stories"),
  create: (mode: Mode, start_from?: { story_id: string; step_id: string }) => call<Story>("POST", "/stories", { mode, start_from }),
  story: (id: string) => call<Story>("GET", story(id)),
  change: (id: string, change: { saved?: boolean }) => call<Story>("PATCH", story(id), change),
  remove: (id: string) => call<void>("DELETE", story(id)),
  /** `photo` is an optional JPEG data URL that shows what the sentence is about. */
  addStep: (id: string, text: string, source: Step["source"], photo: string | null) =>
    call<Story>("POST", `${story(id)}/steps`, { text, source, photo: photo?.split(",")[1] ?? "" }),
  changeStep: (id: string, stepId: string, text: string) =>
    call<Story>("PUT", `${story(id)}/steps/${stepId}`, { text }),
  undo: (id: string, stepId: string) => call<Story>("POST", `${story(id)}/steps/${stepId}/undo`),
  retryStep: (id: string, stepId: string) => call<Story>("POST", `${story(id)}/steps/${stepId}/retry`),
  /** Saves a signing video with a step, or as practice. */
  saveClip: (id: string, clip: Blob, about: { step_id: string } | { text: string }) =>
    call<Story>("POST", `${story(id)}/clips`, videoForm("clip", clip, about)),
  removeClip: (id: string, clipId: string) => call<Story>("DELETE", `${story(id)}/clips/${clipId}`),
  chat: (id: string, body: { step_id: string; message: string; history: ChatLine[]; understood: string; watched: string }) =>
    call<{ text: string; sign: string; ideas: string[]; story: Story }>("POST", `${story(id)}/chat`, body),
  suggest: (id: string, rejected: string) => call<{ text: string }>("POST", `${story(id)}/suggestion`, { rejected }),
  /** Unless `exact`, "red kite" may find the sign for "kite". */
  lookup: (word: string, exact: boolean) => call<LookupResult>("GET", `/dictionary?q=${encodeURIComponent(word)}&exact=${exact}`),
  avatar: (text: string) => call<{ id: string; ready: boolean }>("POST", "/avatar", { text }),
  avatarStatus: (id: string) => call<{ ready: boolean; problem: string | null }>("GET", `/avatar/${id}`),
  readVideo: (video: Blob) => call<{ id: string }>("POST", "/videos", videoForm("video", video)),
  reading: (id: string) => call<{ ready: boolean; text: string; seconds: number; problem: string | null }>("GET", `/videos/${id}`),
  live: () => call<LiveSecret>("POST", "/live"),
};

export const mediaUrl = (id: string) => `/api/media/${id}`;
export const signUrl = (id: string) => `/api/dictionary/${encodeURIComponent(id)}`;
export const avatarUrl = (id: string) => `/api/avatar/${id}/video`;
