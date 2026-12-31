import { useEffect, useRef, useState } from "react";
import { api, mediaUrl, signUrl, type LookupResult, type Step, type Story } from "../api";
import { useStore } from "../store";
import { AvatarVideo, SeeItSigned } from "./AvatarVideo";
import { SigningVideo } from "./SigningVideo";
import { StylePicker } from "./StylePicker";

/** A step's picture and sentence. When interactive, tapping a thing in the picture shows its sign. */
export function Picture({ story, step, interactive }: { story: Story; step: Step; interactive: boolean }) {
  const attempt = useStore((s) => s.attempt);
  const [chosen, setChosen] = useState<string | null>(null); // the id of the tapped object
  const [sign, setSign] = useState<LookupResult | null>(null);

  // Small things go on top, so a big one never covers them.
  const objects = interactive ? [...(step.objects ?? [])].sort((a, b) => b.w * b.h - a.w * a.h) : [];
  useEffect(() => {
    setChosen(null);
    setSign(null);
  }, [step.media_id]);

  const tap = (id: string, word: string) => {
    setChosen(id);
    void attempt(async () => setSign(await api.lookup(word)));
  };

  return (
    <section className={`card grid items-start gap-5 ${interactive ? "lg:grid-cols-[minmax(0,1fr)_20rem]" : ""}`} aria-label="Picture">
      <div className="space-y-3">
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
              aria-pressed={o.id === chosen}
              onClick={() => tap(o.id, o.word)}
              style={{ left: `${o.x * 100}%`, top: `${o.y * 100}%`, width: `${o.w * 100}%`, height: `${o.h * 100}%` }}
              className={`absolute rounded-2xl border-3 transition-colors hover:border-sun hover:bg-white/15 focus-visible:border-sun ${
                o.id === chosen ? "border-sun" : "border-white/70"
              }`}
            >
              <span className={`absolute top-1 left-1 rounded-full px-2.5 py-0.5 text-sm font-bold whitespace-nowrap ${o.id === chosen ? "bg-sun text-ink" : "bg-ink text-white"}`}>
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
      </div>

      {interactive && step.media_id && (
        <aside aria-label="Sign" aria-live="polite">
          {sign ? (
            <SignVideo result={sign} />
          ) : (
            <div className="grid min-h-40 place-content-center rounded-2xl bg-mist p-6 text-center">
              <p className="text-4xl">{step.finding ? "🔎" : "👆"}</p>
              <p className="mt-2 text-lg font-bold">
                {step.finding ? "Making your picture interactive…" : objects.length ? "Tap something in the picture to see its sign" : "Nothing to tap was found in this picture"}
              </p>
            </div>
          )}
        </aside>
      )}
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
              <StylePicker style={story.style} choose={(style) => attempt(() => api.changeStep(story.id, step.id, step.text, style))} />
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
        if (await attempt(() => api.changeStep(story.id, step.id, draft.trim(), story.style))) setDraft(null);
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

function SignVideo({ result }: { result: LookupResult }) {
  const [chosen, setChosen] = useState(0);
  const panel = useRef<HTMLDivElement>(null);
  // On a phone the picture may fill the screen, so bring the sign into view.
  useEffect(() => {
    setChosen(0);
    panel.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [result]);
  const sign = result.signs[chosen] ?? result.signs[0];

  return (
    <div ref={panel} className="space-y-3">
      <h2 className="text-3xl font-bold">{result.word}</h2>
      {sign ? (
        <>
          <img key={sign.id} src={signUrl(sign.id)} alt={`A person signing ${result.word}`} className="aspect-video w-full rounded-2xl bg-ink object-cover" />
          {result.signs.length > 1 && (
            <div className="flex flex-wrap gap-2" aria-label="Ways to sign it">
              {result.signs.map((s, i) => (
                <button key={s.id} aria-pressed={i === chosen} onClick={() => setChosen(i)} className={`btn min-h-9 px-4 text-sm ${i === chosen ? "bg-ink text-white" : "bg-mist"}`}>
                  Way {i + 1}
                </button>
              ))}
            </div>
          )}
          <p className="text-xs text-soft">
            <a className="underline" href="https://aslsignbank.haskins.yale.edu/" target="_blank" rel="noreferrer">
              ASL Signbank
            </a>
            , CC BY-NC-SA 4.0
          </p>
        </>
      ) : (
        <>
          <AvatarVideo text={result.word} />
          <p className="text-sm text-soft">This word isn't in the dictionary, so an AI avatar signs it.</p>
        </>
      )}
    </div>
  );
}
