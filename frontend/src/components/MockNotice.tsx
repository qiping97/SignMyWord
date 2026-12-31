import { useStore } from "../store";

const NAMES = {
  recognition: "sign recognition",
  avatar: "the avatar",
  pictures: "pictures",
  storyteller: "story ideas and finding things in pictures",
};

/** Says which parts are pretend because their API key is missing. */
export function MockNotice() {
  const mocks = useStore((s) => s.config!.mocks);
  const names = (Object.keys(NAMES) as (keyof typeof NAMES)[]).filter((k) => mocks[k]).map((k) => NAMES[k]);
  if (!names.length) return null;
  return (
    <p className="rounded-2xl bg-sun px-4 py-2 text-sm">
      <b>Mock mode:</b> {new Intl.ListFormat("en").format(names)} {names.length > 1 || mocks.pictures ? "use" : "uses"} sample
      results until the API keys are added.
    </p>
  );
}
