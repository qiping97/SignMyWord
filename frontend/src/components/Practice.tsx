import { useState } from "react";
import type { Story } from "../api";
import { addNewest, useStore } from "../store";
import { AslInput } from "./AslInput";
import { Icon } from "./Pixel";
import { SigningVideo } from "./SigningVideo";

export interface Signed {
  text: string;
  video: Blob | null;
  idea?: boolean; // the sentence came from the helper, not from signing
}

interface Props {
  story: Story;
  closed?: boolean; // starts closed, where practice isn't the main thing to do
  use?: (signed: Signed) => Promise<boolean>; // makes it the next sentence of the story
  edit?: (signed: Signed) => void; // the same, but to change it first
}

/** Sign anything and see what it was understood as. */
export function Practice({ story, closed = false, use, edit }: Props) {
  const watched = useStore((s) => s.sign?.word);
  const [open, setOpen] = useState(!closed);
  const [signed, setSigned] = useState<Signed | null>(null);
  const [saved, setSaved] = useState(0); // how many were saved before this one was signed
  const [busy, setBusy] = useState(false);
  // The newest saved video is this one if the list has grown since.
  const mine = story.practice.length > saved ? story.practice.at(-1)!.clip_id : null;

  return (
    <section className="card space-y-4 bg-meadow" aria-label="Practice">
      <div className="flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <h2 className="text-2xl font-semibold">Practice your signing</h2>
          <p className="text-soft">Sign a word or a sentence, and see if we understand it.</p>
        </div>
        {closed && (
          <button
            className="btn-quiet"
            aria-expanded={open}
            onClick={() => {
              setOpen(!open);
              setSigned(null);
            }}
          >
            {open ? "Close" : "Practice"}
          </button>
        )}
      </div>
      {open && (
        <div className="grid items-start gap-5 md:grid-cols-2">
          <AslInput
            upload={false}
            onStart={() => setSigned(null)}
            onText={(text, video) => {
              setSaved(story.practice.length);
              setSigned({ text, video });
              useStore.setState((s) => ({ understood: addNewest(s.understood, text) }));
            }}
          />
          <div className="space-y-4">
            <div role="status" className="frame grid min-h-40 place-content-center bg-white p-6 text-center">
              {signed ? (
                <>
                  <p className="text-soft">We understood</p>
                  <p className="text-2xl font-bold">“{signed.text}”</p>
                  {watched && <p className="mt-2">The sign you watched: “{watched}”</p>}
                  <p className="mt-3 text-sm text-soft">Not what you meant? The computer can be wrong too. Try once more.</p>
                </>
              ) : (
                <p className="text-soft">What we understood will show here.</p>
              )}
            </div>
            {signed && use && edit && (
              <div className="grid gap-4 sm:grid-cols-2">
                <button
                  className="btn-main"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    if (!(await use(signed))) setBusy(false);
                  }}
                >
                  Use as next sentence
                </button>
                <button className="btn-quiet" disabled={busy} onClick={() => edit(signed)}>
                  <Icon name="pencil" className="size-5" /> Edit it first
                </button>
              </div>
            )}
            {signed && !mine && (
              <div className="text-center">
                <SigningVideo story={story} clipId={null} video={signed.video} about={{ text: signed.text }} />
              </div>
            )}
            {story.practice.length > 0 && (
              <div className="space-y-3">
                <h3 className="font-bold">Saved practice</h3>
                <ul className="space-y-3">
                  {[...story.practice].reverse().map((p) => (
                    <li key={p.clip_id} className="flex flex-wrap items-center gap-2 frame bg-white p-3">
                      <span className="mr-auto">{p.text}</span>
                      <SigningVideo story={story} clipId={p.clip_id} video={null} about={{ text: p.text }} />
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
