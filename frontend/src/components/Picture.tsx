import { useState } from "react";
import { api, mediaUrl, type Step, type Story } from "../api";
import { useStore } from "../store";
import { SeeItSigned } from "./AvatarVideo";
import { SigningVideo } from "./SigningVideo";
import { StylePicker } from "./StylePicker";

/** A step's picture and sentence. When interactive, tapping a thing in the picture plays its sign in the sign panel. */
export function Picture({ story, step, interactive }: { story: Story; step: Step; interactive: boolean }) {
  const { attempt, showSign, sign } = useStore();
  // Small things go on top, so a big one never covers them.
  const objects = interactive ? [...(step.objects ?? [])].sort((a, b) => b.w * b.h - a.w * a.h) : [];

  return (
    <section className="card space-y-3" aria-label="Picture">
        <div className="relative mx-auto w-fit max-w-full overflow-hidden rounded-2xl bg-sky">
          {step.media_id ? (
            <img src={mediaUrl(step.media_id)} alt={step.description} className="block max-h-[60vh] max-w-full" />
          ) : (
            <div className="grid aspect-[19/13] w-[44rem] max-w-full place-content-center gap-3 p-6 text-center">
              {step.status === "drawing" ? (
                <>
                  <p className="animate-bounce text-5xl">🖌️</p>
                  <p role="status" className="text-lg font-bold">
                    Drawing your picture…
                  </p>
                </>
              ) : (
                <p>This picture couldn't be drawn.</p>
              )}
            </div>
          )}
          {objects.map((o) => (
            <button
              key={o.id}
              aria-label={`See the sign for ${o.word}`}
              aria-pressed={o.id === sign?.objectId}
              onClick={() => showSign(o.word, o.id)}
              style={{ left: `${o.x * 100}%`, top: `${o.y * 100}%`, width: `${o.w * 100}%`, height: `${o.h * 100}%` }}
              className={`absolute rounded-2xl border-3 transition-colors hover:border-sun hover:bg-white/15 focus-visible:border-sun ${
                o.id === sign?.objectId ? "border-sun" : "border-white/70"
              }`}
            >
              <span className={`absolute top-1 left-1 rounded-full px-2.5 py-0.5 text-sm font-bold whitespace-nowrap ${o.id === sign?.objectId ? "bg-sun text-ink" : "bg-ink text-white"}`}>
                {o.word}
              </span>
            </button>
          ))}
        </div>
        {step.note && (
          <div className="flex flex-wrap items-center justify-center gap-3 text-coral">
            <p>{step.note}</p>
            {(!step.media_id || interactive) && (
              <button className="btn-quiet min-h-9 px-4" onClick={() => attempt(() => api.retryStep(story.id, step.id))}>
                Try again
              </button>
            )}
          </div>
        )}
        <Caption story={story} step={step} />
    </section>
  );
}

/** The sentence we understood. Recognition can be wrong, so it can be corrected. */
function Caption({ story, step }: { story: Story; step: Step }) {
  const video = useStore((s) => s.videos[step.id]);
  const attempt = useStore((s) => s.attempt);
  const [draft, setDraft] = useState<string | null>(null);

  if (draft === null) {
    return (
      <div className="space-y-3 text-center">
        <p className="text-xl font-bold">{step.text}</p>
        <div className="flex flex-wrap items-center justify-center gap-3">
          {story.mode !== "visualize" && <SeeItSigned text={step.text} />}
          <SigningVideo story={story} clipId={step.clip_id} video={video} about={{ step_id: step.id }} />
          {step.status !== "drawing" && !step.finding && (
            <>
              <button className="btn-quiet min-h-9 px-4 text-sm" onClick={() => setDraft(step.text)}>
                Fix the words
              </button>
              {step.previous && (
                <button className="btn-quiet min-h-9 px-4 text-sm" onClick={() => attempt(() => api.undo(story.id, step.id))}>
                  ↶ Undo redraw
                </button>
              )}
              <StylePicker story={story} choose={(style) => attempt(() => api.changeStep(story.id, step.id, step.text, style))} />
            </>
          )}
        </div>
      </div>
    );
  }
  return (
    <form
      className="space-y-2"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await attempt(() => api.changeStep(story.id, step.id, draft.trim()))) setDraft(null);
      }}
    >
      <textarea autoFocus className="field block resize-none" rows={2} maxLength={4000} aria-label="Fix the words" value={draft} onChange={(e) => setDraft(e.target.value)} />
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-quiet" onClick={() => setDraft(null)}>
          Cancel
        </button>
        <button className="btn-main" disabled={!draft.trim() || draft.trim() === step.text}>
          Draw it again
        </button>
      </div>
    </form>
  );
}
