import { useEffect, useState } from "react";
import { api } from "../api";
import { secondsToday } from "../practiceTime";
import { Art } from "./Pixel";

/** What the user has saved, and how long they signed on camera today. */
export function Progress() {
  const [memories, setMemories] = useState<number | null>(null);
  useEffect(() => {
    api.stories().then((all) => setMemories(all.filter((s) => s.saved).length), () => {}); // the page works without it
  }, []);
  const seconds = secondsToday();
  const minutes = Math.floor(seconds / 60);

  return (
    <ul aria-label="Your progress" className="frame flex min-h-11 divide-x-2 divide-ink bg-honey text-sm">
      <li className="flex items-center gap-2 px-3 py-1">
        <Art name="chest" size={24} />
        <span>
          <b>{memories ?? "–"}</b> {memories === 1 ? "memory" : "memories"} created
        </span>
      </li>
      <li className="flex items-center gap-2 px-3 py-1">
        <Art name="hand" size={24} />
        <span>
          <b>{seconds > 0 && minutes < 1 ? "<1" : minutes} min</b> signed today
        </span>
      </li>
    </ul>
  );
}
