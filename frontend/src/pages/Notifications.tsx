import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Send, RotateCw, Newspaper } from "lucide-react";
import { Badge, Button, Card, Empty, ErrorBox, PageHead, Pagination, Skeleton, chipClass } from "@/components/ui/primitives";
import { useApp } from "@/context/AppContext";
import { cn, fmtTime } from "@/lib/utils";
import { get, post } from "@/services/api";
import type { NotificationItem, Paged } from "@/types";

type Resp = Paged<NotificationItem> & { counts: Record<string, number> };
const TABS: [string, string][] = [["", "All"], ["sent", "Sent"], ["pending", "Pending"], ["deferred", "Deferred"], ["failed", "Failed"], ["skipped", "Skipped"]];
const TONE: Record<string, string> = { sent: "bg-pos/10 text-pos", pending: "bg-info/10 text-info", deferred: "bg-accent/10 text-accent", failed: "bg-neg/10 text-neg", failed_permanent: "bg-neg/10 text-neg", skipped: "bg-muted/10 text-muted" };
const LABEL: Record<string, string> = { failed_permanent: "Failed", deferred: "Held (quiet hours)" };
const ICON = { telegram: Send, email: Mail, digest: Newspaper, all: Send };

export default function Notifications() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const { timezone, toast } = useApp();
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["notifications", status, page], queryFn: () => get<Resp>("/api/notifications", { status, page }), refetchInterval: 15_000 });
  const retry = useMutation({ mutationFn: (id: string) => post<{ status: string }>(`/api/notifications/${id}/retry`), onSuccess: (r) => { toast(r.status === "sent" ? "ok" : "error", r.status === "sent" ? "Notification delivered" : `Retry result: ${r.status}`); qc.invalidateQueries({ queryKey: ["notifications"] }); }, onError: (e: Error) => toast("error", e.message) });
  const digest = useMutation({ mutationFn: () => post<Record<string, string>>("/api/notifications/digest"), onSuccess: (r) => { toast("ok", Object.entries(r).map(([k, v]) => `${k}: ${v}`).join(", ") || "Nothing to send"); qc.invalidateQueries({ queryKey: ["notifications"] }); }, onError: (e: Error) => toast("error", e.message) });

  return (
    <div className="space-y-6">
      <PageHead index="07" eyebrow="Alerts" title={<>Notification <em>center</em></>} action={<Button size="sm" onClick={() => digest.mutate()} loading={digest.isPending}>Send daily summary now</Button>} />
      <div className="grid grid-cols-2 gap-x-5 border-t border-line sm:grid-cols-4">
        {[["Sent", data?.counts.sent, "text-pos"], ["Pending", (data?.counts.pending ?? 0) + (data?.counts.deferred ?? 0), "text-info"], ["Failed", data?.counts.failed, "text-neg"], ["Skipped", data?.counts.skipped, "text-muted"]].map(([l, v, t]) => (
          <div key={l as string} className="border-b border-line py-5 pr-4"><div className="label text-accent">{l}</div><div className={cn("display num mt-2 text-[clamp(40px,4vw,64px)]", t as string)}>{v ?? "-"}</div></div>))}
      </div>
      <div className="flex gap-1.5 overflow-x-auto no-scrollbar">{TABS.map(([v, l]) => <button key={v} onClick={() => { setStatus(v); setPage(1); }} aria-pressed={status === v} className={chipClass(status === v)}>{l}</button>)}</div>
      <Card>
        {error ? <ErrorBox error={error} retry={() => refetch()} /> : isLoading ? <Skeleton className="m-3 h-40" /> : data?.items.length === 0 ? <Empty title="No notifications here" hint="Alerts appear after the AI worker analyses news that matches your notification rules. Configure channels in Settings." /> :
          <ul className="divide-y divide-line">{data?.items.map((n) => {
            const Icon = ICON[n.channel] ?? Send;
            return (
              <li key={n.id} className="flex flex-wrap items-start gap-3 px-5 py-4 transition-colors hover:bg-ink/[0.03]">
                <Icon className="mt-0.5 size-4 shrink-0 text-muted" aria-label={n.channel} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">{n.announcement_id ? <Link to={`/intel/${n.announcement_id}`} className="text-[15px] hover:text-accent">{n.title}</Link> : <span className="text-sm">{n.title}</span>}</div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                    <Badge className={TONE[n.status]}>{LABEL[n.status] ?? n.status[0].toUpperCase() + n.status.slice(1)}</Badge>
                    <span className="capitalize">{n.channel}</span>{n.priority === "watchlist" && <span className="text-accent">watchlist</span>}
                    <span className="mono">{fmtTime(n.sent_at ?? n.created_at, timezone, { date: true, seconds: true })}</span>
                    {n.attempts > 0 && n.status !== "sent" && <span>{n.attempts} attempt{n.attempts > 1 ? "s" : ""}</span>}
                  </div>
                  <p className="mt-1 text-xs text-muted">{n.error ? <span className="text-neg">{n.error}</span> : n.reason}</p>
                </div>
                {(n.status === "failed" || n.status === "failed_permanent" || n.status === "deferred") && <Button size="sm" onClick={() => retry.mutate(n.id)} loading={retry.isPending && retry.variables === n.id}><RotateCw className="size-4" />Retry now</Button>}
              </li>);
          })}</ul>}
        {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
      </Card>
    </div>
  );
}
