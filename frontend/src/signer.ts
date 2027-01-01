// Live ASL recognition. The browser streams the camera straight to Sign-Speak over WebRTC,
// with a one-time secret from our server. Guide: https://docs.sign-speak.com/guides/realtime

import { api } from "./api";
import { addSeconds } from "./practiceTime";

const CALLS = "https://api.sign-speak.com/v1/realtime/calls";
// The account allows two live sessions by default, so an unused one is given up quickly.
const IDLE_MS = 45_000;
const ADMISSION_MS = 90_000;
const FINAL_MS = 30_000;
const MOCK_SENTENCES = [
  "I went to the beach with my dog and we flew a kite.",
  "My grandmother baked a cake and a cat sat by the tree.",
  "We rode a boat and saw a big fish.",
];

export type SignerState = "idle" | "connecting" | "signing" | "finishing";

interface Handlers {
  onState: (state: SignerState, detail?: string) => void;
  onText: (text: string) => void;
}

interface Deferred {
  resolve: () => void;
  reject: (error: Error) => void;
}

export class Signer {
  private pc: RTCPeerConnection | null = null;
  private channel: RTCDataChannel | null = null;
  private callUrl: string | null = null;
  private secret = "";
  private mock = false;
  private mockTurn = 0;
  private texts = new Map<string, string>();
  private dropped = new Set<string>(); // earlier turns, whose late words must not join the new one
  private waiting = new Map<string, Deferred>();
  private idleTimer = 0;
  private startedAt = 0; // 0 while nobody is signing
  private generation = 0; // goes up on close, so a connection still being made knows to stop

  constructor(private handlers: Handlers) {}

  /** Connects if needed. Resolves when the person can start signing. */
  async start(stream: MediaStream): Promise<void> {
    clearTimeout(this.idleTimer);
    for (const id of this.texts.keys()) this.dropped.add(id);
    this.texts.clear();
    this.handlers.onState("connecting");
    try {
      if (!this.connected) await this.connect(stream);
      if (!this.mock) {
        const started = this.expect("slr.started", 10_000);
        this.send("slr.start");
        await started;
      }
    } catch (error) {
      this.close();
      throw error;
    }
    this.startedAt = performance.now();
    this.handlers.onState("signing");
  }

  /** Resolves with everything that was signed, and for how long. */
  async stop(): Promise<{ text: string; seconds: number }> {
    const seconds = this.countTime();
    this.handlers.onState("finishing");
    try {
      if (this.mock) {
        await new Promise((r) => setTimeout(r, 500));
        const text = MOCK_SENTENCES[this.mockTurn++ % MOCK_SENTENCES.length];
        this.handlers.onState("idle");
        return { text, seconds };
      }
      const done = this.expect("slr.transcript.done", FINAL_MS);
      this.send("slr.stop");
      await done;
    } catch (error) {
      this.close();
      // Words that did arrive are worth keeping.
      if (!this.text) throw error;
    }
    this.handlers.onState("idle");
    this.idleTimer = window.setTimeout(() => this.close(), IDLE_MS);
    return { text: this.text, seconds };
  }

  close(): void {
    this.generation++;
    this.countTime();
    clearTimeout(this.idleTimer);
    if (this.callUrl) {
      void fetch(this.callUrl, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${this.secret}` },
        keepalive: true, // still sent when the page is closing
      }).catch(() => {});
    }
    this.callUrl = null;
    this.pc?.close();
    this.pc = this.channel = null;
    this.failAll(new Error("The signing session ended."));
    this.handlers.onState("idle");
  }

  /** Adds the turn that just ended to today's signing time. Returns its seconds. */
  private countTime(): number {
    if (!this.startedAt) return 0;
    const seconds = (performance.now() - this.startedAt) / 1000;
    this.startedAt = 0;
    addSeconds(seconds);
    return seconds;
  }

  private get connected(): boolean {
    return this.mock || (this.channel?.readyState === "open" && this.pc?.connectionState === "connected");
  }

  private get text(): string {
    return [...this.texts.values()].join(" ").trim();
  }

  private async connect(stream: MediaStream): Promise<void> {
    const generation = this.generation;
    const stillWanted = () => {
      if (generation !== this.generation) throw new Error("The signing session ended.");
    };
    const live = await api.live();
    stillWanted();
    if (live.mock) {
      this.mock = true;
      return;
    }
    this.secret = live.secret;
    const pc = (this.pc = new RTCPeerConnection({ iceServers: live.ice_servers }));
    this.channel = pc.createDataChannel("sign-speak-events");
    this.channel.onmessage = (message) => this.handle(JSON.parse(message.data));
    pc.onconnectionstatechange = () => {
      if (pc === this.pc && pc.connectionState === "failed") {
        this.failAll(new Error("The connection to sign recognition was lost. Please sign again."));
      }
    };
    // The server reads the first media section as audio and the second as video,
    // so the audio section has to be there although we send no sound.
    pc.addTransceiver("audio");
    pc.addTrack(stream.getVideoTracks()[0], stream);

    // Listen before the call opens: admission can come right after it.
    const admitted = this.expect("session.admitted", ADMISSION_MS);
    admitted.catch(() => {}); // an earlier step may fail first
    await pc.setLocalDescription(await pc.createOffer());
    await gathered(pc);
    stillWanted();
    const response = await fetch(CALLS, {
      method: "POST",
      headers: { Authorization: `Bearer ${live.secret}`, "Content-Type": "application/sdp" },
      body: pc.localDescription!.sdp,
    });
    if (!response.ok) throw new Error(`Sign recognition didn't connect (${response.status}).`);
    this.callUrl = new URL(response.headers.get("Location") ?? "", CALLS).href;
    const answer = await response.text();
    if (generation !== this.generation) {
      this.close(); // closed while the call was opening, so hang it up
      stillWanted();
    }
    await pc.setRemoteDescription({ type: "answer", sdp: answer });
    await admitted;
  }

  private handle(event: any): void {
    if (event.type === "session.waiting") {
      const place = event.queue_position ? ` You're number ${event.queue_position} in line.` : "";
      this.handlers.onState("connecting", `Waiting for a free spot.${place}`);
    } else if (event.type === "slr.transcript.delta" || event.type === "slr.transcript.done") {
      if (this.dropped.has(event.item_id)) return;
      this.texts.set(event.item_id, event.text);
      this.handlers.onText(this.text);
    } else if (event.type === "error" && event.fatal) {
      const spent = /quota|credits|suspended/.test(event.error.code);
      this.failAll(
        new Error(
          spent ? "Sign recognition is out of credits." : "Sign recognition stopped. Please try again.",
        ),
      );
    }
    this.waiting.get(event.type)?.resolve();
  }

  private send(type: string): void {
    this.channel!.send(JSON.stringify({ type, event_id: crypto.randomUUID() }));
  }

  private expect(type: string, timeout: number): Promise<void> {
    return new Promise<void>((resolve, reject) => {
      const timer = setTimeout(
        () => reject(new Error("Sign recognition is taking too long. Please try again.")),
        timeout,
      );
      this.waiting.set(type, {
        resolve: () => (clearTimeout(timer), this.waiting.delete(type), resolve()),
        reject: (error) => (clearTimeout(timer), this.waiting.delete(type), reject(error)),
      });
    });
  }

  private failAll(error: Error): void {
    for (const deferred of [...this.waiting.values()]) deferred.reject(error);
  }
}

/** Waits until the offer lists every network route, or long enough to have the useful ones. */
function gathered(pc: RTCPeerConnection): Promise<void> {
  if (pc.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, 4000);
    pc.addEventListener("icegatheringstatechange", () => {
      if (pc.iceGatheringState === "complete") {
        clearTimeout(timer);
        resolve();
      }
    });
  });
}
