import type { Style } from "../api";
import { STYLES } from "../modes";

export function StylePicker({ style, choose }: { style: Style; choose: (style: Style) => void }) {
  return (
    <label className="inline-flex items-center gap-2 text-sm">
      <span className="text-soft">Picture style</span>
      <select className="min-h-9 rounded-full border-2 border-line bg-white px-3 font-bold" value={style} onChange={(e) => choose(e.target.value as Style)}>
        {STYLES.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </select>
    </label>
  );
}
