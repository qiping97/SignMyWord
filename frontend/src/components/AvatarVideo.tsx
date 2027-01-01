import { useEffect, useState } from "react";
import { api, avatarUrl } from "../api";
import { useStore } from "../store";
import { Art } from "./Pixel";

const SPEED = 0.5; // the avatar signs fast, so its videos play slower
const LONGEST = 300; // characters the server accepts

/** A button that plays a sentence in ASL in the sign panel. */
export function SeeItSigned({ text }: { text: string }) {
  const showSign = useStore((s) => s.showSign);
  const sentence = text.trim();
  if (!sentence || sentence.length > LONGEST) return null;
  return (
    <button type="button" className="btn-quiet min-h-9 px-4 text-sm" onClick={() => showSign(sentence)}>
      <Art name="hand" size={24} /> See it signed
    </button>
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

  if (state.problem) return <p className="text-berry">{state.problem}</p>;
  if (!state.id) return <p role="status" className="frame grid aspect-video place-content-center bg-white text-soft">Getting the sign…</p>;
  const slow = (video: HTMLVideoElement | null) => {
    if (video) video.defaultPlaybackRate = video.playbackRate = SPEED;
  };
  return <video ref={slow} src={avatarUrl(state.id)} aria-label={`AI avatar signing ${text}`} autoPlay loop muted playsInline controls className="frame w-full bg-ink" />;
}
