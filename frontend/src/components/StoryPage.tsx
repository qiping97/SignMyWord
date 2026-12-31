import { useEffect, useState } from "react";
import { api, mediaUrl, type Step, type Story } from "../api";
import { MODES } from "../modes";
import { go, useStore } from "../store";
import { AslInput } from "./AslInput";
import { Continue } from "./Continue";
import { Helper } from "./Helper";
import { FromMemory } from "./Memories";
import { MockNotice } from "./MockNotice";
import { Picture } from "./Picture";
import { Practice, type Signed } from "./Practice";
import { SignPanel } from "./SignPanel";
import { StylePicker } from "./StylePicker";

export function StoryPage({ id }: { id: string }) {
  const { story, open, poll, attempt } = useStore();
  const [viewed, setViewed] = useState<string | null>(null); // null follows the newest step
  const [practiced, setPracticed] = useState<Signed | null>(null); // a sentence from practice or the helper to continue the story with
  useEffect(() => void open(id), [id]);

  const busy = !!story?.steps.some((s) => s.status === "drawing" || s.finding);
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(poll, 900);
    return () => clearInterval(timer);
  }, [busy]);

  if (!story) return <p className="p-8 text-soft">Opening…</p>;

  const latest = story.steps.at(-1);
  const step = story.steps.find((s) => s.id === viewed) ?? latest;
  const add = async (text: string, source: Step["source"], video: Blob | null) => {
    const added = await attempt(async () => {
      const changed = await api.addStep(story.id, text, source);
      if (video) useStore.setState((s) => ({ videos: { ...s.videos, [changed.steps.at(-1)!.id]: video } }));
      return changed;
    });
    if (added) {
      setPracticed(null);
      setViewed(null);
      scrollTo({ top: 0, behavior: "smooth" });
    }
    return added;
  };

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 pb-12">
      <Header story={story} />
      <MockNotice />
      {!step ? (
        <section className="card mx-auto max-w-2xl space-y-4 p-6">
          <div className="text-center">
            <h1 className="text-3xl font-bold">{story.mode === "cocreate" ? "Sign how your story begins" : "Sign something"}</h1>
            <p className="text-soft">We'll turn it into a picture.</p>
          </div>
          <AslInput onText={(text, video) => add(text, "sign", video)} />
          <div className="text-center">
            <StylePicker story={story} choose={(style) => attempt(() => api.change(story.id, { style }))} />
          </div>
          <FromMemory mode={story.mode} />
        </section>
      ) : (
        <>
          {story.steps.length > 1 && <History steps={story.steps} current={step.id} view={(s) => setViewed(s === latest ? null : s.id)} />}
          {/* The right column stays in view, so a sign can be watched while practicing it. */}
          <div className={story.mode === "visualize" ? "mx-auto max-w-4xl space-y-4" : "grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1fr)_21rem] lg:grid-rows-[auto_1fr]"}>
            <Picture key={`picture-${step.id}`} story={story} step={step} interactive={story.mode !== "visualize"} />
            <aside className="lg:col-start-2 lg:row-span-2 lg:row-start-1">
              <div className="space-y-4 lg:sticky lg:top-4 lg:max-h-[calc(100dvh-2rem)] lg:overflow-y-auto">
                {story.mode !== "visualize" && <SignPanel step={step} />}
                <Helper
                  key={story.id}
                  story={story}
                  step={step}
                  useIdea={(text) => {
                    setViewed(null);
                    setPracticed({ text, video: null, idea: true });
                  }}
                />
              </div>
            </aside>
            <div className="min-w-0 space-y-4">
          {story.mode !== "visualize" && step.status === "ready" && (
            <Practice
              key={`practice-${step.id}`}
              story={story}
              closed={story.mode === "cocreate"}
              {...(story.mode === "cocreate" && step === latest && { use: (signed: Signed) => add(signed.text, "sign", signed.video), edit: setPracticed })}
            />
          )}
          {story.mode === "cocreate" &&
            (step !== latest ? (
              <div className="text-center">
                <button className="btn-main" onClick={() => setViewed(null)}>
                  Back to the newest picture
                </button>
              </div>
            ) : (
              step.status !== "drawing" && <Continue key={`next-${step.id}`} story={story} practiced={practiced} add={add} />
            ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Header({ story }: { story: Story }) {
  const { attempt, begin, enter } = useStore();
  return (
    <header className="flex flex-wrap items-center gap-3">
      <button className="font-display text-xl font-bold" onClick={() => go({ name: "home" })} aria-label="SignMyWorld home">
        🤟 SignMyWorld
      </button>
      <div role="radiogroup" aria-label="Mode" className="flex rounded-full bg-white p-1 sm:mx-auto">
        {MODES.map((m) => (
          <button
            key={m.id}
            role="radio"
            aria-checked={story.mode === m.id}
            title={m.about}
            onClick={() => m.id !== story.mode && enter(m.id)}
            className={`btn min-h-10 px-4 ${story.mode === m.id ? "bg-lake text-white" : "text-soft hover:text-ink"}`}
          >
            {m.emoji} <span className="max-sm:sr-only">{m.short}</span>
          </button>
        ))}
      </div>
      {story.steps.length > 0 && (
        <button className="btn-quiet px-4" disabled={story.saved} onClick={() => attempt(() => api.change(story.id, { saved: true }))}>
          {story.saved ? "Saved ✓" : "Save to memories"}
        </button>
      )}
      <button className="btn-quiet px-4" onClick={() => go({ name: "memories" })}>
        Memories
      </button>
      {story.steps.length > 0 && (
        <button className="btn-main px-4" onClick={() => begin(story.mode)}>
          {story.mode === "cocreate" ? "New story" : "Sign something new"}
        </button>
      )}
    </header>
  );
}

/** Every step so far. Tap one to see it again. */
function History({ steps, current, view }: { steps: Step[]; current: string; view: (step: Step) => void }) {
  return (
    <ol className="flex gap-3 overflow-x-auto p-1" aria-label="Story so far">
      {steps.map((s, i) => (
        <li key={s.id} className="shrink-0">
          <button
            onClick={() => view(s)}
            aria-current={s.id === current ? "step" : undefined}
            className={`block w-40 rounded-2xl bg-white p-2 text-left ring-3 ${s.id === current ? "ring-lake" : "ring-transparent hover:ring-line"}`}
          >
            <span className="block h-20 overflow-hidden rounded-xl bg-sky">
              {s.media_id && <img src={mediaUrl(s.media_id)} alt="" className="size-full object-cover" />}
            </span>
            <span className="mt-1 line-clamp-2 text-sm">
              <b>{i + 1}.</b> {s.text}
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}
