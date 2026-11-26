import { createContext, useContext, useState, useCallback, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { get } from "@/services/api";
import type { RuntimeSettings } from "@/types";
import { cn } from "@/lib/utils";
import { CheckCircle2, AlertTriangle, X } from "lucide-react";

interface Toast { id: number; kind: "ok" | "error"; text: string }
interface AppCtx { timezone: string; toast: (kind: Toast["kind"], text: string) => void }
const Ctx = createContext<AppCtx>({ timezone: "UTC", toast: () => {} });
export const useApp = () => useContext(Ctx);

export function AppProvider({ children }: { children: ReactNode }) {
  const { data } = useQuery({ queryKey: ["settings"], queryFn: () => get<RuntimeSettings>("/api/settings"), staleTime: 60_000 });
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toast = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000);
  }, []);
  return (
    <Ctx.Provider value={{ timezone: data?.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone, toast }}>
      {children}
      <div className="fixed z-[100] bottom-5 right-3 left-3 sm:left-auto sm:right-6 sm:bottom-6 sm:w-96 flex flex-col gap-2 pointer-events-none" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={cn("pointer-events-auto flex items-start gap-2.5 rounded-2xl border px-4 py-3 text-sm shadow-2xl bg-panel-2 backdrop-blur",
            t.kind === "ok" ? "border-pos/40" : "border-neg/50")}>
            {t.kind === "ok" ? <CheckCircle2 className="size-4 mt-0.5 text-pos shrink-0" /> : <AlertTriangle className="size-4 mt-0.5 text-neg shrink-0" />}
            <span className="flex-1 break-words">{t.text}</span>
            <button aria-label="Dismiss" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}><X className="size-4 text-muted" /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
