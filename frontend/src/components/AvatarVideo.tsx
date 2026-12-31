import { useEffect, useState } from "react";
import { api, avatarUrl } from "../api";

const SPEED = 0.5; // the avatar signs fast, so its videos play slower
const LONGEST = 300; // characters the server accepts

/** A button that shows a sentence in ASL. Editing the sentence brings the button back. */
export function SeeItSigned({ text }: { text: string }) {
  const [shown, setShown] = useState<string | null>(null);
  const sentence = text.trim();
  if (!sentence || sentence.length > LONGEST) return null;
  if (shown !== sentence) {
    return (
      <button type="button" className="btn-quiet min-h-9 px-4 text-sm" onClick={() => setShown(sentence)}>
        🤟 See it signed
      </button>
    );
  }
  return (
<div className="order-last basis-full"> {/* its own row, below the buttons */}
    <figure className="mx-auto w-full max-w-md space-y-1 text-center">
      <AvatarVideo text={sentence} />
      <figcaption className="text-sm text-soft">
        Signed by an AI avatar.{" "}
        <button type="button" className="underline" onClick={() => setShown(null)}>
          Hide
        </button>
      </figcaption>
    </figure></div>
  );
}

/** The Sign-Speak avatar signing some text. */
export function AvatarVideo({ text }: { text: string }) {
  const [state, setState] = useState<{ id?: string; problem?: string }>({});

  useEffect(() => {
    let current = true;
    setState({});
    const load = async () => {
      let { id, ready } = await api.avatar(text);
      while (!ready) {
        await new Promise((r) => setTimeout(r, 1200));
        if (!current) return;
        const status = await api.avatarStatus(id);
        if (status.problem) throw new Error(status.problem);
        ready = status.ready;
      }
      if (current) setState({ id });
    };
    load().catch((error: Error) => current && setState({ problem: error.message }));
    return () => void (current = false);
  }, [text]);

  if (state.problem) return <p className="text-coral">{state.problem}</p>;
  if (!state.id) return <p role="status" className="grid aspect-video place-content-center rounded-2xl bg-mist text-soft">Getting the sign…</p>;
  const slow = (video: HTMLVideoElement | null) => {
    if (video) video.defaultPlaybackRate = video.playbackRate = SPEED;
  };
  return <video ref={slow} src={avatarUrl(state.id)} aria-label={`AI avatar signing ${text}`} autoPlay loop muted playsInline controls className="w-full rounded-2xl bg-ink" />;
}
