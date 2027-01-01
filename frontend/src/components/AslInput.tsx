import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { Signer, type SignerState } from "../signer";
import { useStore } from "../store";
import { Art, Icon } from "./Pixel";

const LONGEST = 180; // seconds of uploaded video

interface Props {
  onText: (english: string, video: Blob | null) => unknown;
  onStart?: () => void; // new signing has begun, so an earlier result is out of date
  upload?: boolean;
}

/** Takes ASL from the camera or a video file, and hands over its English translation. */
export function AslInput({ onText, onStart, upload = true }: Props) {
  const attempt = useStore((s) => s.attempt);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [state, setState] = useState<SignerState>("idle");
  const [detail, setDetail] = useState("");
  const [live, setLive] = useState("");
  const [signed, setSigned] = useState(false); // signed at least once since the camera came on
  const [restarting, setRestarting] = useState(false);
  const [video, setVideo] = useState<{ name: string; url: string; reading: boolean; playable: boolean } | null>(null);
  const camera = useRef<HTMLVideoElement>(null);
  const files = useRef<HTMLInputElement>(null);
  const signer = useRef<Signer | null>(null);
  const recording = useRef<(() => Promise<Blob | null>) | null>(null);
  const turn = useRef(0); // goes up when a video is replaced or the page is left, so a late result is ignored

  useEffect(() => {
    const mine = new Signer({
      onState: (next, note = "") => {
        setState(next);
        setDetail(note);
      },
      onText: setLive,
    });
    signer.current = mine;
    const leave = () => mine.close();
    addEventListener("pagehide", leave);
    return () => {
      removeEventListener("pagehide", leave);
      mine.close();
      turn.current++;
    };
  }, []);
  useEffect(() => {
    if (camera.current) camera.current.srcObject = stream;
    return () => stream?.getTracks().forEach((t) => t.stop());
  }, [stream]);
  const url = video?.url;
  useEffect(() => () => void (url && URL.revokeObjectURL(url)), [url]);

  const cameraOff = () => {
    signer.current!.close();
    setStream(null);
    setSigned(false);
  };

  const cameraOn = () =>
    attempt(async () => {
      const mine = ++turn.current;
      setVideo(null);
      let opened: MediaStream;
      try {
        // Sign-Speak recommends about 640x480: faster, and accurate enough.
        opened = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } },
        });
      } catch {
        throw new Error(`The camera isn't available. Allow it in your browser's settings${upload ? ", or upload a video" : ""}.`);
      }
      if (mine === turn.current) setStream(opened);
      else opened.getTracks().forEach((t) => t.stop()); // the page was left meanwhile
    });

  const begin = async () => {
    setLive("");
    onStart?.();
    await signer.current!.start(stream!);
    setSigned(true);
    recording.current = record(stream!);
  };
  const start = () => attempt(begin);

  /** Drops what was signed so far and listens again. */
  const startOver = () =>
    attempt(async () => {
      const mine = turn.current;
      setRestarting(true);
      try {
        void recording.current?.();
        // The old signs have to be finished first, or their words would join the new ones.
        await signer.current!.stop().catch(() => {}); // if that fails it disconnects, and `begin` connects again
        if (mine === turn.current) await begin();
      } finally {
        setRestarting(false);
      }
    });

  const stop = () =>
    attempt(async () => {
      const mine = turn.current;
      const recorded = recording.current?.() ?? null;
      const { text } = await signer.current!.stop();
      const video = await recorded;
      if (mine !== turn.current) return;
      if (!text) throw new Error("No signs were recognized. Check that your hands and face are in view, then sign again.");
      await onText(text, video);
    });

  const read = (file: File) =>
    attempt(async () => {
      const mine = ++turn.current;
      cameraOff();
      onStart?.();
      const url = URL.createObjectURL(file);
      setVideo({ name: file.name, url, reading: true, playable: true });
      try {
        if ((await videoLength(url)) > LONGEST) throw new Error("This video is too long. Please choose one under 3 minutes.");
        if (mine !== turn.current) return;
        const { id } = await api.readVideo(file);
        let answer = await api.reading(id);
        while (!answer.ready && mine === turn.current) {
          await new Promise((resolve) => setTimeout(resolve, 1000));
          answer = await api.reading(id);
        }
        if (mine !== turn.current) return;
        if (answer.problem) throw new Error(answer.problem);
        setVideo((v) => v && { ...v, reading: false });
        await onText(answer.text, file);
      } catch (error) {
        if (mine !== turn.current) return;
        setVideo(null);
        throw error;
      }
    });

  const status = restarting
    ? "Starting over…"
    : video?.reading
    ? "Reading your signs…"
    : {
        idle: "",
        connecting: detail || "Getting ready…",
        signing: live || "Sign now!",
        finishing: live || "Reading your signs…",
      }[state];
  const chooseVideo = () => files.current!.click();

  return (
    <div className="space-y-4">
      <div className={`frame relative aspect-[4/3] overflow-hidden ${stream || video ? "bg-ink" : "bg-sky"}`}>
        <video ref={camera} autoPlay muted playsInline className={`size-full -scale-x-100 object-cover ${stream ? "" : "hidden"}`} />
        {state === "signing" && <div className="pointer-events-none absolute inset-0 border-6 border-grass" />}
        {video?.playable && (
          <video src={video.url} controls muted playsInline className="size-full object-contain" onError={() => setVideo((v) => v && { ...v, playable: false })} />
        )}
        {video && !video.playable && <p className="absolute inset-0 grid place-content-center p-6 text-center break-all text-white">{video.name}</p>}
        {!stream && !video && (
          <div className="absolute inset-0 grid place-content-center gap-5 p-6">
            <Art name="cloud" size={64} className="absolute top-[6%] left-[8%]" />
            <Art name="cloud" size={48} className="absolute top-[10%] right-[12%]" />
            <span aria-hidden className="absolute inset-x-0 bottom-0 h-4 border-t-2 border-ink bg-grass" />
            <Art name="tree" size={48} className="absolute bottom-4 left-[8%]" />
            <Art name="flower" size={32} className="absolute right-[10%] bottom-4" />
            <button className="btn-main z-1 min-h-12 px-8 text-lg" onClick={cameraOn}>
              <Icon name="camera" /> Use camera
            </button>
            {upload && (
              <button className="btn-quiet z-1 min-h-12 px-8 text-lg" onClick={chooseVideo}>
                <Icon name="upload" /> Upload a video
              </button>
            )}
          </div>
        )}
        {status && (
          <p role="status" className={`absolute inset-x-3 bg-ink/90 px-3 py-2 text-center text-lg text-white ${video ? "top-3" : "bottom-3"}`}>
            {status}
          </p>
        )}
      </div>

      {stream && (
        <div className="flex flex-wrap gap-4">
          {state === "signing" || restarting ? (
            <>
              <button className="btn min-h-12 flex-1 bg-berry text-lg whitespace-nowrap text-white" onClick={stop} disabled={restarting}>
                <Icon name="check" /> I'm done
              </button>
              <button className="btn-quiet min-h-12 px-4" onClick={startOver} disabled={restarting}>
                <Icon name="refresh" className="size-5" /> Start over
              </button>
            </>
          ) : (
            <button className="btn-main min-h-12 flex-1 text-lg" onClick={start} disabled={state !== "idle"}>
              {signed && <Icon name="refresh" />} {signed ? "Sign again" : "Start signing"}
            </button>
          )}
          <button className="btn-quiet min-h-12 px-4" onClick={cameraOff} disabled={state === "finishing" || restarting}>
            Camera off
          </button>
        </div>
      )}
      {video && !video.reading && (
        <div className="flex gap-4">
          <button className="btn-quiet flex-1 px-4" onClick={chooseVideo}>
            Another video
          </button>
          <button className="btn-quiet flex-1 px-4" onClick={cameraOn}>
            Use camera
          </button>
        </div>
      )}
      {upload && (
        <input
          ref={files}
          type="file"
          accept="video/mp4,video/quicktime,video/webm"
          aria-label="Video of someone signing"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = ""; // so the same file can be chosen again
            if (file) void read(file);
          }}
        />
      )}
    </div>
  );
}

/** Records the camera in this page's memory. Call the result to stop and get the video. */
function record(stream: MediaStream): () => Promise<Blob | null> {
  const type = ["video/webm;codecs=vp9", "video/webm", "video/mp4"].find((t) => window.MediaRecorder?.isTypeSupported(t));
  if (!type) return async () => null;
  const recorder = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 1_500_000 });
  const parts: Blob[] = [];
  const stopped = new Promise<Blob | null>((resolve) => {
    recorder.ondataavailable = (e) => parts.push(e.data);
    recorder.onstop = () => resolve(parts.length ? new Blob(parts, { type }) : null);
  });
  recorder.start();
  return () => {
    if (recorder.state !== "inactive") recorder.stop();
    return stopped;
  };
}

/** Seconds, or 0 when this browser can't tell. */
function videoLength(url: string): Promise<number> {
  return new Promise((resolve) => {
    const probe = document.createElement("video");
    probe.preload = "metadata";
    probe.onloadedmetadata = () => resolve(Number.isFinite(probe.duration) ? probe.duration : 0);
    probe.onerror = () => resolve(0);
    setTimeout(() => resolve(0), 4000);
    probe.src = url;
  });
}
