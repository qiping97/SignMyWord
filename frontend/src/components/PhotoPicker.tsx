import { useRef } from "react";
import { useStore } from "../store";
import { Icon } from "./Pixel";

const LONGEST_SIDE = 1024; // enough to see what is in it

interface Props {
  photo: string | null; // a JPEG data URL
  change: (photo: string | null) => void;
  disabled: boolean;
}

/** An optional photo that shows what the sentence is about. It guides the drawing and isn't saved. */
export function PhotoPicker({ photo, change, disabled }: Props) {
  const attempt = useStore((s) => s.attempt);
  const files = useRef<HTMLInputElement>(null);

  return (
    <div className="flex flex-wrap items-center gap-4">
      {photo && <img src={photo} alt="The photo you added" className="frame h-24 max-w-40 object-cover" />}
      <div className="min-w-0 flex-1 basis-56 space-y-2">
        <button type="button" className="btn-quiet min-h-9 px-4 text-sm" disabled={disabled} onClick={() => (photo ? change(null) : files.current!.click())}>
          <Icon name={photo ? "close" : "images"} className="size-5" /> {photo ? "Remove photo" : "Add a photo (optional)"}
        </button>
        <p className="text-sm text-soft">Show what you mean, like your dog or your room. Google's AI looks at it to plan the picture. We don't save it.</p>
      </div>
      <input
        ref={files}
        type="file"
        accept="image/*"
        aria-label="Photo of what you mean"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // so the same file can be chosen again
          if (file) void attempt(async () => change(await shrink(file)));
        }}
      />
    </div>
  );
}

/** A smaller JPEG copy. Drawing it anew also leaves out hidden data such as where it was taken. */
async function shrink(file: File): Promise<string> {
  const image = await createImageBitmap(file).catch(() => {
    throw new Error("This photo can't be opened. Please try a JPG or PNG.");
  });
  const scale = Math.min(1, LONGEST_SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.width * scale));
  canvas.height = Math.max(1, Math.round(image.height * scale));
  const paper = canvas.getContext("2d")!;
  paper.fillStyle = "white"; // behind see-through pictures
  paper.fillRect(0, 0, canvas.width, canvas.height);
  paper.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  return canvas.toDataURL("image/jpeg", 0.85);
}
