import logo from "../assets/logo.png";
import { MODES } from "../modes";
import { go, useStore } from "../store";
import { MockNotice } from "./MockNotice";
import { Art, Icon } from "./Pixel";
import { Progress } from "./Progress";

export function Landing() {
  const enter = useStore((s) => s.enter);
  return (
    <main className="mx-auto max-w-5xl space-y-8 px-5 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <img src={logo} alt="SignMyWorld" width={494} height={400} className="h-32 w-auto sm:h-40" />
        <div className="flex flex-wrap items-center gap-4">
          <Progress />
          <button className="btn-quiet" onClick={() => go({ name: "memories" })}>
            <Icon name="book-open" /> Memories
          </button>
        </div>
      </header>
      <div className="flex items-end justify-between gap-6 border-b-4 border-grass">
        <div className="space-y-4 pb-5">
          <h1 className="text-4xl leading-tight font-semibold text-balance sm:text-5xl">Your world, in ASL.</h1>
          <p className="max-w-2xl text-lg">
            Explore American Sign Language (ASL) through familiar places, everyday moments, and imaginary worlds. Start by signing, typing, or uploading your
            photos. Discover signs in context, bring your ideas to life, and let your creativity grow.
          </p>
          <div className="frame flex max-w-2xl items-start gap-3 bg-meadow p-4">
            <Art name="sprout" size={32} />
            <div>
              <h2 className="text-xl font-semibold">Let's try a voice-off adventure!</h2>
              <p>
                We encourage you to sign or type as you explore. It's a little way to practice thinking visually and immerse yourself in ASL. Every sign counts!
              </p>
            </div>
          </div>
          <p className="pt-2 text-lg text-soft">What would you like to do?</p>
        </div>
        <div aria-hidden className="relative flex items-end gap-1.5 max-lg:hidden">
          <Art name="cloud" size={48} className="absolute -top-14 left-2" />
          <Art name="cloud" size={32} className="absolute -top-8 right-4" />
          <Art name="tree" size={64} />
          <Art name="flower" size={32} />
          <Art name="chest" size={48} />
          <Art name="sprout" size={32} />
        </div>
      </div>
      <MockNotice />
      <div className="grid gap-6 md:grid-cols-3">
        {MODES.map((m) => (
          <button
            key={m.id}
            onClick={() => enter(m.id)}
            className={`card press flex flex-col items-start gap-3 p-6 text-left ${m.card}`}
          >
            <Art name={m.art} size={64} />
            <span className="font-display text-2xl leading-tight font-semibold">{m.name}</span>
            <span className="text-soft">{m.about}</span>
          </button>
        ))}
      </div>
    </main>
  );
}
