import { Badge } from "@/components/ui/primitives";
import { cn, importanceMeta, sentimentMeta } from "@/lib/utils";
import type { Importance, Sentiment } from "@/types";
import { TrendingDown, TrendingUp, Minus, HelpCircle } from "lucide-react";

export function SentimentBadge({ value, pending }: { value?: Sentiment | null; pending?: boolean }) {
  if (!value) return <Badge className="border border-line text-muted">{pending ? "Awaiting AI" : "Not analysed"}</Badge>;
  const m = sentimentMeta[value];
  const Icon = value.includes("POSITIVE") ? TrendingUp : value.includes("NEGATIVE") ? TrendingDown : value === "UNCERTAIN" ? HelpCircle : Minus;
  return <Badge className={cn(m.bg, m.text, "gap-1")}><Icon className="size-3" aria-hidden />{m.label}</Badge>;
}
export function ImportanceBadge({ value }: { value?: Importance | null }) {
  if (!value) return null;
  const m = importanceMeta[value];
  return <Badge className={cn(m.bg, m.text)}>{m.label}</Badge>;
}
export function ExchangeTag({ exchange }: { exchange: string }) {
  return <span className="mono rounded-full border border-line-2 px-2 py-0.5 text-[10px] uppercase tracking-[0.06em] text-muted">{exchange === "NEWS" ? "NEWS" : exchange}</span>;
}
