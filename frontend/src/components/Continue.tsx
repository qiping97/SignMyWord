import { useEffect, useRef, useState } from "react";
import { api, type Step, type Story } from "../api";
import { useStore } from "../store";
import { AslInput } from "./AslInput";
import { SeeItSigned } from "./AvatarVideo";
import { Draft } from "./Draft";
import { PhotoPicker } from "./PhotoPicker";
import { Art } from "./Pixel";
import type { Signed } from "./Practice";

interface Props {
  story: Story;
  practiced: Signed | null; // a sentence from practice or the helper, to edit and use
  add: (text: string, source: Step["source"], video: Blob | null, photo: string | null) => Promise<boolean>;
}

/** The next sentence: signed, or suggested by AI. Either can be edited before it joins the story. */
export function Continue({ story, practiced, add }: Props) {
  const attempt = useStore((s) => s.attempt);
  const [source, setSource] = useState<"sign" | "ai" | "practice" | null>(null);
  const [video, setVideo] = useState<Blob | null>(null);
  const [photo, setPhoto] = useState<string | null>(null);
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
    if (!(await add(draft!.trim(), source === "ai" ? "ai" : "sign", video, photo))) setBusy(false);
  };
  const option = (chosen: boolean, color: string) => `btn min-h-14 text-lg ${chosen ? "bg-forest text-white" : color}`;

  return (
    <section ref={section} className="card space-y-5 bg-honey" aria-label="Continue the story">
      <h2 className="text-center text-2xl font-semibold">What happens next?</h2>
      <div className="grid gap-5 sm:grid-cols-2">
        <button
          className={option(source === "sign", "bg-sky")}
          aria-pressed={source === "sign"}
          disabled={busy}
          onClick={() => {
            if (source === "sign") return;
            setSource("sign");
            setDraft(null);
          }}
        >
          <Art name="hand" size={32} /> I'll sign it
        </button>
        <button className={option(source === "ai", "bg-gold")} aria-pressed={source === "ai"} disabled={busy} onClick={suggest}>
          <Art name="sparkle" size={32} /> {source === "ai" && draft !== null ? "Another AI idea" : "Get an AI idea"}
        </button>
      </div>
      {source === "sign" && (
        <div className="mx-auto max-w-xl">
          <AslInput onStart={() => setDraft(null)} onText={(text, signed) => (setDraft(text), setVideo(signed))} />
        </div>
      )}
      {source === "ai" && busy && draft === null && (
        <p role="status" className="text-center text-soft">
          Thinking of an idea…
        </p>
      )}
      {draft !== null && (
        <Draft label="Next sentence" button="Add to the story" text={draft} change={setDraft} submit={submit} busy={busy}>
          <SeeItSigned text={draft} />
          <PhotoPicker photo={photo} change={setPhoto} disabled={busy} />
        </Draft>
      )}
    </section>
  );
}
