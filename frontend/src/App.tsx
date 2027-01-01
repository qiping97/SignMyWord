import { useEffect, useState } from "react";
import { api } from "./api";
import { Landing } from "./components/Landing";
import { Memories } from "./components/Memories";
import { Brand, Icon } from "./components/Pixel";
import { StoryPage } from "./components/StoryPage";
import { readPage, useStore } from "./store";

export function App() {
  const { config, error } = useStore();
  const [page, setPage] = useState(readPage);

  const load = () => api.config().then((c) => useStore.setState({ config: c, error: null }), showError);
  useEffect(() => {
    void load();
    const follow = () => setPage(readPage());
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);

  return (
    <>
      {error && (
        <div role="alert" className="fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-xl items-center gap-4 bg-ink p-4 text-white">
          <p className="flex-1">{error}</p>
          <button className="btn-quiet min-h-9 px-4" onClick={() => useStore.setState({ error: null })}>
            <Icon name="close" className="size-5" /> Close
          </button>
        </div>
      )}
      {config && !config.entered && <Gate onEnter={load} />}
      {config?.entered && page.name === "home" && <Landing />}
      {config?.entered && page.name === "story" && <StoryPage id={page.id} key={page.id} />}
      {config?.entered && page.name === "memories" && <Memories />}
    </>
  );
}

const showError = (error: Error) => useStore.setState({ error: error.message });

function Gate({ onEnter }: { onEnter: () => void }) {
  const [code, setCode] = useState("");
  return (
    <main className="mx-auto grid min-h-dvh max-w-sm place-content-center p-6">
      <form
        className="card space-y-4 p-6"
        onSubmit={(e) => {
          e.preventDefault();
          api.enter(code).then(onEnter, showError);
        }}
      >
        <h1>
          <Brand />
        </h1>
        <label className="block font-bold">
          Access code
          <input className="field mt-2 font-normal" value={code} onChange={(e) => setCode(e.target.value)} autoFocus />
        </label>
        <button className="btn-main w-full" disabled={!code.trim()}>
          Come in
        </button>
      </form>
    </main>
  );
}
