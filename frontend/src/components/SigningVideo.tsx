import { useState } from "react";
import { api, mediaUrl, type Story } from "../api";
import { useStore } from "../store";
import { Icon } from "./Pixel";

interface Props {
  story: Story;
  clipId: string | null; // set once it is saved
  video: Blob | null | undefined; // a video still only in this page
  about: { step_id: string } | { text: string };
}

/** Saves the user's own signing video when they ask, then plays it back. */
export function SigningVideo({ story, clipId, video, about }: Props) {
  const attempt = useStore((s) => s.attempt);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!clipId) {
    if (!video) return null;
    const save = async () => {
      setBusy(true);
      await attempt(() => api.saveClip(story.id, video, about));
      setBusy(false);
    };
    return (
      <button className="btn-quiet min-h-9 px-4 text-sm" onClick={save} disabled={busy}>
        <Icon name="save" className="size-5" /> {busy ? "Saving…" : "Save my signing video"}
      </button>
    );
  }
  if (!open) {
    return (
      <button className="btn-quiet min-h-9 px-4 text-sm" onClick={() => setOpen(true)}>
        <Icon name="play" className="size-5" /> My signing video
      </button>
    );
  }
  return (
<div className="order-last basis-full"> {/* its own row, below the buttons */}
    <figure className="mx-auto w-full max-w-md space-y-2 text-center">
      <video src={mediaUrl(clipId)} aria-label="My signing video" autoPlay muted playsInline controls className="frame w-full bg-ink" />
      <figcaption className="space-x-3 text-sm text-soft">
        <button className="underline" onClick={() => setOpen(false)}>
          Hide
        </button>
        <button className="underline" onClick={() => confirm("Delete this signing video?") && attempt(() => api.removeClip(story.id, clipId))}>
          Delete video
        </button>
      </figcaption>
    </figure></div>
  );
}
