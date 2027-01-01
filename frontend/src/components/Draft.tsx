import { useEffect, useRef, type ReactNode } from "react";

interface Props {
  label: string;
  button: string;
  text: string;
  change: (text: string) => void;
  submit: () => void;
  busy: boolean;
  children?: ReactNode;
}

/** A sentence that can be corrected before it is used. */
export function Draft({ label, button, text, change, submit, busy, children }: Props) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, []); // it can start below the screen
  return (
    <div ref={box} className="scroll-mb-4 space-y-4">
      <label className="block">
        <span className="font-bold">{label}</span> <span className="text-soft">(you can change it)</span>
        <textarea className="field mt-2 block resize-none text-lg" rows={2} maxLength={4000} value={text} disabled={busy} onChange={(e) => change(e.target.value)} />
      </label>
      {children}
      <button className="btn-main min-h-12 w-full text-lg" onClick={submit} disabled={busy || !text.trim()}>
        {button}
      </button>
    </div>
  );
}
