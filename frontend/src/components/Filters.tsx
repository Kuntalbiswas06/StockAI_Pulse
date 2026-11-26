import { useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import { Button, Input, Select, Sheet, chipClass } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

export interface Filters {
  q: string; market: string; exchange: string; sentiment: string; importance: string; watchlist_only: boolean;
  ticker: string; category: string; event_type: string; date_from: string; date_to: string;
}
export const EMPTY_FILTERS: Filters = { q: "", market: "", exchange: "", sentiment: "", importance: "", watchlist_only: false, ticker: "", category: "", event_type: "", date_from: "", date_to: "" };

export const activeCount = (f: Filters) => Object.entries(f).filter(([k, v]) => k !== "q" && Boolean(v)).length;

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} aria-pressed={active} className={chipClass(active)}>
      {children}
    </button>
  );
}

function ChipRow({ label, value, options, onChange }: { label: string; value: string; options: [string, string][]; onChange: (v: string) => void }) {
  return (
    <div className="space-y-1.5">
      <div className="label text-faint">{label}</div>
      <div className="flex flex-wrap gap-1.5">
        <Chip active={!value} onClick={() => onChange("")}>All</Chip>
        {options.map(([v, l]) => <Chip key={v} active={value === v} onClick={() => onChange(value === v ? "" : v)}>{l}</Chip>)}
      </div>
    </div>
  );
}

const MARKETS: [string, string][] = [["IN", "Indian market"], ["US", "US market"]];
const EXCHANGES: [string, string][] = [["NSE", "NSE"], ["BSE", "BSE"], ["NYSE", "NYSE"], ["NASDAQ", "NASDAQ"], ["NEWS", "News feeds"]];
const SENT: [string, string][] = [["positive", "Positive"], ["negative", "Negative"], ["neutral", "Neutral"]];
const IMP: [string, string][] = [["CRITICAL", "Critical"], ["HIGH", "High"], ["CRITICAL,HIGH", "Critical + High"], ["MEDIUM", "Medium"], ["LOW", "Low"]];

function Body({ f, set, advanced }: { f: Filters; set: (p: Partial<Filters>) => void; advanced: boolean }) {
  return (
    <div className="space-y-4">
      <ChipRow label="Market" value={f.market} options={MARKETS} onChange={(v) => set({ market: v })} />
      <ChipRow label="Exchange or source" value={f.exchange} options={EXCHANGES} onChange={(v) => set({ exchange: v })} />
      <ChipRow label="Sentiment" value={f.sentiment} options={SENT} onChange={(v) => set({ sentiment: v })} />
      <ChipRow label="Importance" value={f.importance} options={IMP} onChange={(v) => set({ importance: v })} />
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-[var(--color-accent)]" checked={f.watchlist_only} onChange={(e) => set({ watchlist_only: e.target.checked })} />Watchlist only</label>
      {advanced && (
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="label block space-y-1.5 text-muted">Ticker or code<Input value={f.ticker} onChange={(e) => set({ ticker: e.target.value })} placeholder="RELIANCE, NVDA, 500325" /></label>
          <label className="label block space-y-1.5 text-muted">Announcement type<Input value={f.category} onChange={(e) => set({ category: e.target.value })} placeholder="8-K, Board Meeting, Result" /></label>
          <label className="label block space-y-1.5 text-muted">AI event type<Input value={f.event_type} onChange={(e) => set({ event_type: e.target.value })} placeholder="Order win, Dividend" /></label>
          <div className="grid grid-cols-2 gap-2">
            <label className="label block space-y-1.5 text-muted">From<Input type="date" value={f.date_from} onChange={(e) => set({ date_from: e.target.value })} /></label>
            <label className="label block space-y-1.5 text-muted">To<Input type="date" value={f.date_to} onChange={(e) => set({ date_to: e.target.value })} /></label>
          </div>
        </div>
      )}
    </div>
  );
}

/** Inline on large screens; a bottom sheet on phones so the list keeps the space. */
export function FiltersPanel({ f, set, reset, advanced = false, children }: { f: Filters; set: (p: Partial<Filters>) => void; reset: () => void; advanced?: boolean; children?: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const n = activeCount(f);
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">{children}</div>
        <Button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open filters"><SlidersHorizontal className="size-4" />Filters{n > 0 && <span className="rounded-full bg-accent px-1.5 text-[10px] text-black">{n}</span>}</Button>
        {n > 0 && <Button variant="ghost" className="hidden lg:inline-flex" onClick={reset}><X className="size-4" />Clear filters</Button>}
      </div>
      <div className="hidden rounded-xl border border-line bg-panel/60 p-5 lg:block"><Body f={f} set={set} advanced={advanced} /></div>
      <Sheet open={open} onOpenChange={setOpen} title="Filters">
        <Body f={f} set={set} advanced={advanced} />
        <div className="mt-5 flex gap-2"><Button className="flex-1" onClick={reset}>Clear all</Button><Button variant="primary" className="flex-1" onClick={() => setOpen(false)}>Show results</Button></div>
      </Sheet>
    </div>
  );
}

export function SelectField({ value, onChange, children, label }: { value: string; onChange: (v: string) => void; children: React.ReactNode; label: string }) {
  return <Select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>{children}</Select>;
}
