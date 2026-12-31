import { useEffect, useRef, useState } from "react";
import { api, type Step, type Story } from "../api";
import { useStore } from "../store";
import { AslInput } from "./AslInput";
import { SeeItSigned } from "./AvatarVideo";
import type { Signed } from "./Practice";

interface Props {
  story: Story;
  practiced: Signed | null; // a sentence from practice or the helper, to edit and use
  add: (text: string, source: Step["source"], video: Blob | null) => Promise<boolean>;
}

/** The next sentence: signed, or suggested by AI. Either can be edited before it joins the story. */
export function Continue({ story, practiced, add }: Props) {
  const attempt = useStore((s) => s.attempt);
  const [source, setSource] = useState<"sign" | "ai" | "practice" | null>(null);
  const [video, setVideo] = useState<Blob | null>(null);
  const section = useRef<HTMLElement>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!practiced) return;
    setSource(practiced.idea ? "ai" : "practice");
    setDraft(practiced.text);
    setVideo(practiced.video);
    section.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [practiced]);

  const suggest = async () => {
    const rejected = (source === "ai" && draft) || "";
    setSource("ai");
    setVideo(null);
    setBusy(true);
    await attempt(async () => setDraft((await api.suggest(story.id, rejected)).text));
    setBusy(false);
  };
  const submit = async () => {
    setBusy(true);
    if (!(await add(draft!.trim(), source === "ai" ? "ai" : "sign", video))) setBusy(false);
  };
  const option = (chosen: boolean) => `btn min-h-14 text-lg ${chosen ? "bg-ink text-white" : "bg-mist ring-1 ring-line ring-inset hover:bg-sky"}`;

  return (
    <section ref={section} className="card mx-auto max-w-2xl space-y-4 p-6" aria-label="Continue the story">
      <h2 className="text-center text-2xl font-bold">What happens next?</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <button
          className={option(source === "sign")}
          aria-pressed={source === "sign"}
          disabled={busy}
          onClick={() => {
            if (source === "sign") return;
            setSource("sign");
            setDraft(null);
          }}
        >
          🤟 I'll sign it
        </button>
        <button className={option(source === "ai")} aria-pressed={source === "ai"} disabled={busy} onClick={suggest}>
          ✨ {source === "ai" && draft !== null ? "Another AI idea" : "Get an AI idea"}
        </button>
      </div>
      {source === "sign" && <AslInput onStart={() => setDraft(null)} onText={(text, signed) => (setDraft(text), setVideo(signed))} />}
      {source === "ai" && busy && draft === null && (
        <p role="status" className="text-center text-soft">
          Thinking of an idea…
        </p>
      )}
      {draft !== null && (
        <div className="space-y-3">
          <label className="block">
            <span className="font-bold">Next sentence</span> <span className="text-soft">(you can change it)</span>
            <textarea className="field mt-1 block resize-none text-lg" rows={2} maxLength={4000} value={draft} disabled={busy} onChange={(e) => setDraft(e.target.value)} />
          </label>
          <SeeItSigned text={draft} />
          <button className="btn-main min-h-12 w-full text-lg" onClick={submit} disabled={busy || !draft.trim()}>
            Add to the story
          </button>
        </div>
      )}
    </section>
  );
}
