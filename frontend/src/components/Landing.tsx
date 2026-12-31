import { MODES } from "../modes";
import { go, useStore } from "../store";
import { MockNotice } from "./MockNotice";

export function Landing() {
  const enter = useStore((s) => s.enter);
  return (
    <main className="mx-auto max-w-5xl space-y-8 px-5 py-8">
      <header className="flex items-center justify-between">
        <p className="font-display text-2xl font-bold">🤟 SignMyWorld</p>
        <button className="btn-quiet" onClick={() => go({ name: "memories" })}>
          Memories
        </button>
      </header>
      <div className="space-y-2">
        <h1 className="text-4xl leading-tight font-bold text-balance sm:text-5xl">Sign a story. See it come to life.</h1>
        <p className="text-lg text-soft">What would you like to do?</p>
      </div>
      <MockNotice />
      <div className="grid gap-4 md:grid-cols-3">
        {MODES.map((m) => (
          <button
            key={m.id}
            onClick={() => enter(m.id)}
            className="card flex flex-col items-start gap-2 p-6 text-left ring-4 ring-transparent transition-shadow ring-inset hover:ring-lake"
          >
            <span className="text-5xl">{m.emoji}</span>
            <span className="font-display text-xl leading-tight font-bold">{m.name}</span>
            <span className="text-soft">{m.about}</span>
          </button>
        ))}
      </div>
    </main>
  );
}
