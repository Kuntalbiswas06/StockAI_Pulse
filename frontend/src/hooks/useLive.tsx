import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";

type LiveState = "connecting" | "live" | "reconnecting";
interface LiveCtx { state: LiveState; lastEventAt: number | null; freshIds: Set<string> }
const Ctx = createContext<LiveCtx>({ state: "connecting", lastEventAt: null, freshIds: new Set() });
export const useLiveState = () => useContext(Ctx);

/** One SSE connection for the whole app. Server events invalidate the relevant queries (no polling storms). */
export function LiveProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [state, setState] = useState<LiveState>("connecting");
  const [lastEventAt, setLast] = useState<number | null>(null);
  const [freshIds, setFresh] = useState<Set<string>>(new Set());
  const retry = useRef(0);

  useEffect(() => {
    let es: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout>;
    let closed = false;
    const connect = () => {
      es = new EventSource("/api/stream");
      es.addEventListener("hello", () => { retry.current = 0; setState("live"); });
      es.addEventListener("update", (ev) => {
        setLast(Date.now());
        try {
          const { id } = JSON.parse((ev as MessageEvent).data) as { id?: string };
          if (id) {
            setFresh((s) => new Set(s).add(id));
            setTimeout(() => setFresh((s) => { const n = new Set(s); n.delete(id); return n; }), 4000);
          }
        } catch { /* malformed event: still refresh */ }
        qc.invalidateQueries({ queryKey: ["announcements"] });
        qc.invalidateQueries({ queryKey: ["dashboard"] });
        qc.invalidateQueries({ queryKey: ["watchlist"] });
        qc.invalidateQueries({ queryKey: ["notifications"] });
      });
      es.onerror = () => {
        setState("reconnecting");
        es?.close();
        if (closed) return;
        retry.current += 1;
        timer = setTimeout(connect, Math.min(30_000, 1000 * 2 ** retry.current));
      };
    };
    connect();
    return () => { closed = true; clearTimeout(timer); es?.close(); };
  }, [qc]);

  return <Ctx.Provider value={{ state, lastEventAt, freshIds }}>{children}</Ctx.Provider>;
}
