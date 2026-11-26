import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Star, Trash2, Search } from "lucide-react";
import { Button, Card, Empty, ErrorBox, Field, Input, PageHead, Select, Sheet, Skeleton } from "@/components/ui/primitives";
import { ExchangeTag, ImportanceBadge, SentimentBadge } from "@/components/badges";
import { useApp } from "@/context/AppContext";
import { useDebounce } from "@/hooks/useDebounce";
import { cn, fmtTime } from "@/lib/utils";
import { del, get, patch, post } from "@/services/api";
import type { WatchEntry } from "@/types";

type SortKey = "symbol" | "count" | "recent";

function AddDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [exchange, setExchange] = useState<"NSE" | "BSE" | "US">("NSE");
  const [symbol, setSymbol] = useState("");
  const [name, setName] = useState("");
  const [priority, setPriority] = useState<"normal" | "high">("normal");
  const dq = useDebounce(symbol, 300);
  const sugg = useQuery({ queryKey: ["suggest", dq], queryFn: () => get<{ items: { exchange: "NSE" | "BSE" | "US"; symbol: string; name?: string }[] }>("/api/watchlist/suggest", { q: dq }), enabled: dq.trim().length >= 2 });
  const add = useMutation({
    mutationFn: () => post("/api/watchlist", { exchange, symbol, name: name || null, priority }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["watchlist"] }); toast("ok", `${symbol.toUpperCase()} added to watchlist`); setSymbol(""); setName(""); onOpenChange(false); },
    onError: (e: Error) => toast("error", e.message),
  });
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="Add stock to watchlist">
      <div className="space-y-4">
        <Field label="Market" htmlFor="wl-ex"><Select id="wl-ex" value={exchange} onChange={(e) => setExchange(e.target.value as "NSE" | "BSE" | "US")}>
          <option value="NSE">NSE (symbol, e.g. RELIANCE)</option><option value="BSE">BSE (security code, e.g. 500325)</option><option value="US">US (ticker, e.g. NVDA)</option></Select></Field>
        <Field label="Symbol or code" htmlFor="wl-sym"><Input id="wl-sym" value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} placeholder="Type to search companies already seen" autoComplete="off" /></Field>
        {sugg.data && sugg.data.items.length > 0 && (
          <ul className="max-h-40 overflow-y-auto rounded-xl border border-line">
            {sugg.data.items.map((s) => <li key={s.exchange + s.symbol}><button className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-ink/[0.05]" onClick={() => { setExchange(s.exchange); setSymbol(s.symbol); setName(s.name ?? ""); }}>
              <span className="mono text-accent">{s.symbol}</span><span className="flex-1 truncate text-muted">{s.name}</span><ExchangeTag exchange={s.exchange} /></button></li>)}
          </ul>
        )}
        <Field label="Company name (optional)" hint="Lets the same company be matched on other exchanges, for example an NSE stock reported on BSE." htmlFor="wl-name"><Input id="wl-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Reliance Industries" /></Field>
        <Field label="Priority" htmlFor="wl-pri"><Select id="wl-pri" value={priority} onChange={(e) => setPriority(e.target.value as "normal" | "high")}><option value="normal">Normal</option><option value="high">High</option></Select></Field>
        <Button variant="primary" className="w-full" disabled={!symbol.trim()} loading={add.isPending} onClick={() => add.mutate()}>Add to watchlist</Button>
      </div>
    </Sheet>
  );
}

export default function Watchlist() {
  const qc = useQueryClient();
  const { toast, timezone } = useApp();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["watchlist"], queryFn: () => get<{ items: WatchEntry[] }>("/api/watchlist") });
  const [adding, setAdding] = useState(false);
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<SortKey>("recent");
  const upd = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => patch(`/api/watchlist/${id}`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }), onError: (e: Error) => toast("error", e.message),
  });
  const rm = useMutation({
    mutationFn: (id: string) => del(`/api/watchlist/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["watchlist"] }); toast("ok", "Removed from watchlist"); }, onError: (e: Error) => toast("error", e.message),
  });

  const rows = useMemo(() => {
    const list = (data?.items ?? []).filter((w) => !q || w.symbol.includes(q.toUpperCase()) || (w.name ?? "").toLowerCase().includes(q.toLowerCase()));
    return [...list].sort((a, b) => sort === "symbol" ? a.symbol.localeCompare(b.symbol) : sort === "count" ? (b.announcement_count ?? 0) - (a.announcement_count ?? 0) :
      new Date(b.latest?.detected_at ?? 0).getTime() - new Date(a.latest?.detected_at ?? 0).getTime());
  }, [data, q, sort]);

  return (
    <div className="space-y-6">
      <PageHead index="03" eyebrow="Watchlist" title={<>Your <em>watchlist</em></>} action={<Button variant="primary" onClick={() => setAdding(true)}><Plus className="size-4" />Add stock</Button>} />
      <p className="max-w-[60ch] text-muted">Watchlisted companies get priority alerts. The platform still monitors every company outside your list.</p>
      <div className="flex gap-2">
        <div className="relative flex-1"><Search className="pointer-events-none absolute left-4 top-3 size-4 text-muted" /><Input className="pl-11" placeholder="Filter your watchlist" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter watchlist" /></div>
        <Select className="w-40" value={sort} onChange={(e) => setSort(e.target.value as SortKey)} aria-label="Sort"><option value="recent">Latest activity</option><option value="symbol">Symbol A-Z</option><option value="count">Most announcements</option></Select>
      </div>

      {error ? <ErrorBox error={error} retry={() => refetch()} /> : isLoading ? <Skeleton className="h-40" /> : rows.length === 0 ? (
        <Card><Empty title={data?.items.length ? "No match" : "Nothing on your watchlist yet"} hint={data?.items.length ? undefined : "Add NSE symbols, BSE security codes or US tickers to prioritise them."} action={!data?.items.length ? <Button variant="primary" onClick={() => setAdding(true)}><Plus className="size-4" />Add your first stock</Button> : undefined} /></Card>
      ) : (
        <Card className="overflow-hidden">
          <ul className="divide-y divide-line">
            {rows.map((w) => (
              <li key={w.id} className="grid gap-3 px-5 py-4 transition-colors hover:bg-ink/[0.03] md:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_auto] md:items-center">
                <div className="flex items-center gap-2">
                  <button aria-label={w.priority === "high" ? "Set normal priority" : "Set high priority"} onClick={() => upd.mutate({ id: w.id, body: { priority: w.priority === "high" ? "normal" : "high" } })}>
                    <Star className={cn("size-4", w.priority === "high" ? "fill-accent text-accent" : "text-muted")} /></button>
                  <div className="min-w-0"><Link to={`/company/${w.symbol}`} className="mono font-semibold text-accent hover:underline">{w.symbol}</Link><span className="ml-2"><ExchangeTag exchange={w.exchange} /></span>
                    <div className="truncate text-xs text-muted">{w.name ?? w.latest?.company ?? ""}</div></div>
                </div>
                <div className="min-w-0 text-sm">
                  {w.latest ? <>
                    <Link to={`/intel/${w.latest.id}`} className="line-clamp-2 hover:text-accent">{w.latest.headline}</Link>
                    <div className="mt-1 flex flex-wrap items-center gap-2"><SentimentBadge value={w.latest.ai_sentiment} pending={w.latest.status === "pending"} /><ImportanceBadge value={w.latest.ai_importance} />
                      <span className="mono text-[11px] text-muted">{fmtTime(w.latest.detected_at, timezone, { date: true })}</span></div>
                  </> : <span className="text-muted">No announcements yet</span>}
                </div>
                <div className="flex items-center gap-2 md:justify-end">
                  <span className="num label rounded-full border border-line px-3 py-1.5 text-muted">{w.announcement_count ?? 0} announcements</span>
                  <Select className="h-8 w-36 text-xs" aria-label={`Alert level for ${w.symbol}`} value={w.min_importance ?? "DEFAULT"} onChange={(e) => upd.mutate({ id: w.id, body: { min_importance: e.target.value === "DEFAULT" ? null : e.target.value } })}>
                    <option value="DEFAULT">Alert: default</option><option value="LOW">Alert: all</option><option value="MEDIUM">Alert: medium+</option><option value="HIGH">Alert: high+</option><option value="CRITICAL">Alert: critical</option></Select>
                  <Button size="icon" variant="ghost" aria-label={`Remove ${w.symbol}`} onClick={() => rm.mutate(w.id)}><Trash2 className="size-4" /></Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <AddDialog open={adding} onOpenChange={setAdding} />
    </div>
  );
}
