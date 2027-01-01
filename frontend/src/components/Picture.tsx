import { useEffect, useRef, useState } from "react";
import { api, mediaUrl, type Step, type Story } from "../api";
import { useStore } from "../store";
import { SeeItSigned } from "./AvatarVideo";
import { Art, Icon, Sparkles } from "./Pixel";
import { SigningVideo } from "./SigningVideo";

/** A step's picture and sentence. When interactive, tapping a thing in the picture plays its sign in the sign panel. */
export function Picture({ story, step, interactive }: { story: Story; step: Step; interactive: boolean }) {
  const { attempt, showSign, sign } = useStore();
  // Sparkles greet a picture that was just drawn, not one that is opened again.
  const drawing = useRef(false);
  const [fresh, setFresh] = useState(false);
  useEffect(() => {
    setFresh(drawing.current && step.status === "ready" && !step.note);
    drawing.current = step.status === "drawing";
  }, [step.status]);
  // Small things go on top, so a big one never covers them.
  const objects = interactive ? [...(step.objects ?? [])].sort((a, b) => b.w * b.h - a.w * a.h) : [];

  return (
    <section className="card space-y-4" aria-label="Picture">
        <div className="frame relative mx-auto w-fit max-w-full bg-white">
          {fresh && <Sparkles />}
          {step.media_id ? (
            <img src={mediaUrl(step.media_id)} alt={step.description} className="block max-h-[60vh] max-w-full" />
          ) : (
            <div className="grid aspect-[19/13] w-[44rem] max-w-full place-content-center gap-3 p-6 text-center">
              {step.status === "drawing" ? (
                <>
                  <Art name="wand" size={64} className="mx-auto animate-bounce" />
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
              className={`absolute border-3 transition-colors hover:border-gold hover:bg-white/15 focus-visible:border-gold ${
                o.id === sign?.objectId ? "border-gold" : "border-white/70"
              }`}
            >
              <span className={`absolute top-1 left-1 px-2.5 py-0.5 text-sm font-bold whitespace-nowrap ${o.id === sign?.objectId ? "bg-gold text-ink" : "bg-ink text-white"}`}>
                {o.word}
              </span>
            </button>
          ))}
        </div>
        {step.note && (
          <div className="flex flex-wrap items-center justify-center gap-3 text-berry">
            <p>{step.note}</p>
            {(!step.media_id || interactive) && (
              <button className="btn-quiet min-h-9 px-4" onClick={() => attempt(() => api.retryStep(story.id, step.id))}>
                <Icon name="refresh" className="size-5" /> Try again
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
                <Icon name="pencil" className="size-5" /> Fix the words
              </button>
              {step.previous && (
                <button className="btn-quiet min-h-9 px-4 text-sm" onClick={() => attempt(() => api.undo(story.id, step.id))}>
                  <Icon name="undo" className="size-5" /> Undo redraw
                </button>
              )}
            </>
          )}
        </div>
      </div>
    );
  }
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await attempt(() => api.changeStep(story.id, step.id, draft.trim()))) setDraft(null);
      }}
    >
      <textarea autoFocus className="field block resize-none" rows={2} maxLength={4000} aria-label="Fix the words" value={draft} onChange={(e) => setDraft(e.target.value)} />
      <div className="flex justify-end gap-4">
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
