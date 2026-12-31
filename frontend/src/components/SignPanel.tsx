import { useEffect, useRef, useState } from "react";
import { signUrl, type LookupResult, type Step } from "../api";
import { useStore } from "../store";
import { AvatarVideo } from "./AvatarVideo";

/** The one place where signs play: things tapped in the picture, searches, and whole sentences. */
export function SignPanel({ step }: { step: Step }) {
  const { sign, showSign } = useStore();
  const [query, setQuery] = useState("");
  const panel = useRef<HTMLElement>(null);
  // On a phone the panel may be off the screen.
  useEffect(() => {
    if (sign) panel.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [sign]);

  return (
    <section ref={panel} className="card space-y-3" aria-label="Sign">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (query.trim()) void showSign(query.trim());
        }}
      >
        <input
          type="search"
          className="field min-w-0 flex-1 px-3 py-1.5"
          placeholder="How do I sign…?"
          aria-label="How do I sign…? Type a word or a sentence"
          maxLength={300}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button className="btn-main min-h-10 px-4" disabled={!query.trim()}>
          Show
        </button>
      </form>
      <div aria-live="polite">
        {sign ? (
          <Player result={sign} />
        ) : (
          <div className="grid min-h-36 place-content-center rounded-2xl bg-mist p-4 text-center">
            <p className="text-3xl">{step.finding ? "🔎" : "👆"}</p>
            <p className="mt-1 font-bold">
              {step.finding ? "Making your picture interactive…" : step.objects?.length ? "Tap something in the picture to see its sign" : "Signs will play here"}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}

function Player({ result }: { result: LookupResult }) {
  const [chosen, setChosen] = useState(0);
  useEffect(() => setChosen(0), [result]);
  const sign = result.signs[chosen] ?? result.signs[0];

  return (
    <div className="space-y-2">
      <h2 className={result.word.length > 24 ? "text-lg leading-snug font-bold" : "text-2xl font-bold"}>{result.word}</h2>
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
          <p className="text-sm text-soft">Signed by an AI avatar{result.word.includes(" ") ? "" : ", because this word isn't in the dictionary"}.</p>
        </>
      )}
    </div>
  );
}
