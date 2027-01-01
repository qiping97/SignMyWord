import { useEffect, useState } from "react";
import { api, mediaUrl, type Mode, type StorySummary } from "../api";
import { MODES } from "../modes";
import { go, useStore } from "../store";
import { Art, Brand, Icon } from "./Pixel";

/** Everything the user saved. Work that isn't saved is listed too, so starting afresh never loses it. */
export function Memories() {
  const attempt = useStore((s) => s.attempt);
  const [stories, setStories] = useState<StorySummary[] | null>(null);
  const load = () => attempt(async () => setStories(await api.stories()));
  useEffect(() => void load(), []);

  const save = async (story: StorySummary) => {
    if (await attempt(async () => void (await api.change(story.id, { saved: true })))) await load();
  };
  const remove = async (story: StorySummary) => {
    if (!confirm(`Delete “${story.title}” and its pictures? This can't be undone.`)) return;
    if (await attempt(() => api.remove(story.id))) await load();
  };

  const saved = stories?.filter((s) => s.saved) ?? [];
  const recent = stories?.filter((s) => !s.saved) ?? [];
  const show = (list: StorySummary[]) => (
    <ul className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {list.map((s) => (
        <li key={s.id} className="card space-y-3 bg-honey">
          <button className="block w-full space-y-3 text-left" onClick={() => go({ name: "story", id: s.id })}>
            <span className="frame grid aspect-[3/2] place-content-center overflow-hidden bg-white">
              {s.steps[0] ? <img src={mediaUrl(s.steps[0].media_id!)} alt="" className="size-full object-cover" /> : <Art name="book" size={64} />}
            </span>
            <span className="block text-lg leading-tight font-bold">{s.title}</span>
          </button>
          <p className="text-sm text-soft">
            {MODES.find((m) => m.id === s.mode)!.short} · {s.steps.length} {s.steps.length === 1 ? "picture" : "pictures"} ·{" "}
            {new Date(s.updated_at * 1000).toLocaleDateString()}
          </p>
          <div className="flex gap-4 pt-1">
            {!s.saved && (
              <button className="btn-quiet min-h-9 px-3 text-sm" onClick={() => save(s)}>
                <Icon name="save" className="size-5" /> Save
              </button>
            )}
            <button className="btn-quiet min-h-9 px-3 text-sm" onClick={() => remove(s)} aria-label={`Delete ${s.title}`}>
              <Icon name="trash" className="size-5" /> Delete
            </button>
          </div>
        </li>
      ))}
    </ul>
  );

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-5 py-8">
      <header className="flex items-center justify-between">
        <button onClick={() => go({ name: "home" })} aria-label="SignMyWorld home">
          <Brand />
        </button>
        <button className="btn-main" onClick={() => go({ name: "home" })}>
          <Icon name="home" /> Home
        </button>
      </header>
      <h1 className="flex items-center gap-3 text-4xl font-semibold">
        <Art name="chest" size={48} /> Memories
      </h1>
      <p className="text-soft">You can start any mode from a saved picture. Memories belong to this browser: clearing its cookies means losing them.</p>
      {stories && !saved.length && <p className="card p-8 text-center text-soft">Nothing saved yet. Press “Save to memories” on something you made.</p>}
      {show(saved)}
      {recent.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-2xl font-semibold">Recent, not saved</h2>
          {show(recent)}
        </section>
      )}
    </main>
  );
}

/** Lets a mode start from a picture that was saved in any mode. The original stays as it is. */
export function FromMemory({ mode }: { mode: Mode }) {
  const { attempt, begin } = useStore();
  const [stories, setStories] = useState<StorySummary[]>([]);
  useEffect(() => void attempt(async () => setStories((await api.stories()).filter((s) => s.saved))), []);

  const pictures = stories.flatMap((story) => story.steps.map((step) => ({ story, step })));
  if (!pictures.length) return null;
  return (
    <div className="space-y-2 border-t-2 border-ink/30 pt-4">
      <h2 className="text-center font-sans font-bold">Or start from a memory</h2>
      <ul className="flex gap-5 overflow-x-auto p-2">
        {pictures.map(({ story, step }) => (
          <li key={step.id} className="shrink-0">
            <button className="frame block w-36 bg-white p-2 text-left hover:bg-meadow" onClick={() => begin(mode, { story_id: story.id, step_id: step.id })}>
              <img src={mediaUrl(step.media_id!)} alt="" className="h-20 w-full object-cover" />
              <span className="mt-1 line-clamp-2 text-sm">{step.text}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
