import { useEffect, useState } from "react";
import { api, type Summary } from "./api";

/** The free Render instance sleeps when idle; the first request wakes it (up to ~50 s). */
export function useServer() {
  const [state, setState] = useState<"waking" | "ready" | "down">("waking");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [models, setModels] = useState<Record<string, number>>({});
  useEffect(() => {
    let dead = false;
    (async () => {
      for (let attempt = 0; attempt < 4 && !dead; attempt++) {
        try {
          const r = await api.ready();
          if (dead) return;
          setModels(r.models);
          setState("ready");
          setSummary(await api.summary());
          return;
        } catch {
          await new Promise((res) => setTimeout(res, 3000));
        }
      }
      if (!dead) setState("down");
    })();
    return () => { dead = true; };
  }, []);
  return { state, summary, models };
}
