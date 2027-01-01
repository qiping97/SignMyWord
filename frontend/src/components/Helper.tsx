import { useEffect, useRef, useState } from "react";
import { api, type ChatLine, type Mode, type Step, type Story } from "../api";
import { useStore } from "../store";
import { AslInput } from "./AslInput";
import { SeeItSigned } from "./AvatarVideo";
import { Art, Icon } from "./Pixel";

const EXAMPLES: Record<Mode, string[]> = {
  visualize: ["Make it pixel art", "Make it look like a Van Gogh painting", "Make it night time"],
  learn: ["What is in this picture?", "How is my signing going?", "Make it pixel art"],
  cocreate: ["Give me three funny ideas for what's next", "Make it pixel art"],
};

interface Props {
  story: Story;
  step: Step;
  useIdea: (sentence: string) => void;
}

/** A helper that answers only when asked. The conversation lives in this page and isn't saved. */
export function Helper({ story, step, useIdea }: Props) {
  const { attempt, showSign, understood, watched } = useStore();
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState<(ChatLine & { ideas?: string[] })[]>([]);
  const [message, setMessage] = useState("");
  const [signing, setSigning] = useState(false);
  const [busy, setBusy] = useState(false);
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight });
  }, [lines, busy]);
  const waiting = busy || step.status === "drawing" || step.finding;

  const send = async (text: string) => {
    const replies = lines.filter((l) => l.role === "helper").map((l) => l.text.trim()); // these can be watched too, but aren't signs to learn
    const history = lines.slice(-10).map(({ role, text }) => ({ role, text: text.slice(0, 2000) }));
    setLines((l) => [...l, { role: "user", text }]);
    setMessage("");
    setSigning(false);
    setBusy(true);
    const answered = await attempt(async () => {
      const answer = await api.chat(story.id, { step_id: step.id, message: text, history, understood, watched: watched.filter((w) => !replies.includes(w)) });
      setLines((l) => [...l, { role: "helper", text: answer.text, ideas: answer.ideas }]);
      if (answer.sign) void showSign(answer.sign);
      return answer.story;
    });
    if (!answered) {
      setLines((l) => l.slice(0, -1));
      setMessage(text);
    }
    setBusy(false);
  };

  if (!open) {
    return (
      <button className="btn-gold min-h-12 w-full" onClick={() => setOpen(true)}>
        <Icon name="message" /> Ask the helper
      </button>
    );
  }
  return (
    <section className="card space-y-4 bg-honey" aria-label="Helper">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-2xl font-semibold">
          <Icon name="message" /> Helper
        </h2>
        <button className="btn-quiet min-h-9 px-4 text-sm" onClick={() => setOpen(false)}>
          <Icon name="close" className="size-5" /> Close
        </button>
      </div>
      {!lines.length && (
        <div className="space-y-3">
          <p className="text-soft">You can ask things like:</p>
          {EXAMPLES[story.mode].map((example) => (
            <button key={example} className="btn-quiet min-h-9 w-full justify-start px-4 text-left text-sm" disabled={waiting} onClick={() => send(example)}>
              {example}
            </button>
          ))}
        </div>
      )}
      {lines.length > 0 && (
        <ol ref={list} className="max-h-72 space-y-3 overflow-y-auto p-1" aria-live="polite">
          {lines.map((line, i) => (
            <li key={i} className={line.role === "user" ? "frame ml-8 bg-forest p-3 text-white" : "frame mr-4 space-y-3 bg-white p-3"}>
              <p>{line.text}</p>
              {line.role === "helper" && story.mode !== "visualize" && <SeeItSigned text={line.text} />}
              {line.ideas?.map((idea) => (
                <button key={idea} className="frame block w-full bg-honey p-2 text-left hover:bg-gold" onClick={() => useIdea(idea)}>
                  {idea} <span className="text-sm font-bold underline">Use this</span>
                </button>
              ))}
            </li>
          ))}
          {busy && <li className="text-soft">Thinking…</li>}
        </ol>
      )}
      {signing && <AslInput upload={false} onText={(text) => (setMessage(text), setSigning(false))} />}
      <form
        className="flex gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (message.trim()) void send(message.trim());
        }}
      >
        <button type="button" className="btn-quiet min-h-10 px-3" aria-label="Sign your question" aria-pressed={signing} onClick={() => setSigning(!signing)}>
          <Art name="hand" size={24} />
        </button>
        <input className="field min-w-0 flex-1 px-3 py-1.5" placeholder="Sign or type" aria-label="Ask the helper" maxLength={1000} value={message} onChange={(e) => setMessage(e.target.value)} />
        <button className="btn-main min-h-10 px-4" disabled={waiting || !message.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
