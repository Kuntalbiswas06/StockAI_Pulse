import { useEffect, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Lock, Plus, Trash2 } from "lucide-react";
import { Badge, Button, Card, CardHeader, ErrorBox, Field, Input, PageHead, Select, Skeleton, Switch } from "@/components/ui/primitives";
import { useApp } from "@/context/AppContext";
import { cn } from "@/lib/utils";
import { get, post, put } from "@/services/api";
import type { RssFeed, RuntimeSettings } from "@/types";

const TZ = ["Asia/Kolkata", "America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/London", "Europe/Berlin", "Asia/Singapore", "Asia/Tokyo", "Australia/Sydney", "UTC"];

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <div className="flex items-center justify-between gap-4 py-2.5"><div className="min-w-0"><div className="text-sm">{label}</div>{hint && <div className="text-xs text-muted">{hint}</div>}</div><div className="shrink-0">{children}</div></div>;
}
const num = (v: string, d: number) => (v === "" || Number.isNaN(Number(v)) ? d : Number(v));

function SecretField({ name, label, configured, value, onChange, type = "password", hint, disabled }: { name: string; label: string; configured: boolean; value: string; onChange: (v: string) => void; type?: string; hint?: string; disabled: boolean }) {
  return (
    <Field label={label} hint={hint} htmlFor={name}>
      <div className="relative"><Input id={name} type={type} autoComplete="off" disabled={disabled} value={value} onChange={(e) => onChange(e.target.value)} placeholder={configured ? "Saved. Type to replace." : "Not set"} />
        {configured && <CheckCircle2 className="absolute right-4 top-3 size-4 text-pos" aria-label="configured" />}</div>
    </Field>
  );
}

export default function SettingsPage() {
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["settings"], queryFn: () => get<RuntimeSettings>("/api/settings") });
  const feeds = useQuery({ queryKey: ["rss"], queryFn: () => get<{ items: RssFeed[]; is_default: boolean }>("/api/settings/rss") });
  const [s, setS] = useState<RuntimeSettings | null>(null);
  const [secrets, setSecrets] = useState({ telegram_bot_token: "", telegram_chat_id: "", smtp_username: "", smtp_password: "" });
  const [rss, setRss] = useState<RssFeed[]>([]);
  useEffect(() => { if (data) setS(data); }, [data]);
  useEffect(() => { if (feeds.data) setRss(feeds.data.items); }, [feeds.data]);

  const save = useMutation({
    mutationFn: () => put<RuntimeSettings>("/api/settings", { ai: s!.ai, notifications: s!.notifications, collectors: s!.collectors, timezone: s!.timezone, retention_days: s!.retention_days }),
    onSuccess: () => { toast("ok", "Settings saved"); qc.invalidateQueries({ queryKey: ["settings"] }); }, onError: (e: Error) => toast("error", e.message),
  });
  const saveSecrets = useMutation({
    mutationFn: () => put("/api/settings/secrets", Object.fromEntries(Object.entries(secrets).filter(([, v]) => v.trim() !== ""))),
    onSuccess: () => { toast("ok", "Credentials saved (encrypted)"); setSecrets({ telegram_bot_token: "", telegram_chat_id: "", smtp_username: "", smtp_password: "" }); qc.invalidateQueries({ queryKey: ["settings"] }); }, onError: (e: Error) => toast("error", e.message),
  });
  const test = useMutation({
    mutationFn: (ch: "telegram" | "email") => post<{ ok: boolean; error?: string }>(`/api/notifications/test/${ch}`),
    onSuccess: (r, ch) => toast(r.ok ? "ok" : "error", r.ok ? `Test ${ch} message sent` : (r.error ?? "Test failed")), onError: (e: Error) => toast("error", e.message),
  });
  const saveRss = useMutation({
    mutationFn: () => put("/api/settings/rss", rss), onSuccess: () => { toast("ok", "RSS sources saved"); qc.invalidateQueries({ queryKey: ["rss"] }); }, onError: (e: Error) => toast("error", e.message),
  });

  if (error) return <ErrorBox error={error} retry={() => refetch()} />;
  if (isLoading || !s) return <div className="space-y-3"><Skeleton className="h-40" /><Skeleton className="h-60" /></div>;
  const ai = s.ai, n = s.notifications;
  const setAi = (p: Partial<typeof ai>) => setS({ ...s, ai: { ...ai, ...p } });
  const setN = (p: Partial<typeof n>) => setS({ ...s, notifications: { ...n, ...p } });
  const setC = (k: string, v: number | boolean) => setS({ ...s, collectors: { ...s.collectors, [k]: v } });
  const noKey = !s.encryption_available;

  return (
    <div className="space-y-6 pb-16">
      <PageHead index="08" eyebrow="Settings" title={<>Your <em>settings</em></>} action={<Button variant="primary" onClick={() => save.mutate()} loading={save.isPending} className="hidden sm:inline-flex">Save settings</Button>} />

      <div className="grid gap-6 xl:grid-cols-2">
        <Card><CardHeader title="AI model (Ollama)" />
          <div className="grid gap-4 p-4 sm:grid-cols-2">
            <Field label="Model name" hint="Must be installed in Ollama, e.g. qwen3:4b or llama3.2:3b" htmlFor="m"><Input id="m" value={ai.model} onChange={(e) => setAi({ model: e.target.value })} /></Field>
            <Field label="Temperature" hint="Lower is more consistent (0 to 1.5)" htmlFor="t"><Input id="t" type="number" step="0.05" min={0} max={1.5} value={ai.temperature} onChange={(e) => setAi({ temperature: num(e.target.value, 0.1) })} /></Field>
            <Field label="Maximum context (tokens)" hint="4096 suits a 6 GB GPU" htmlFor="c"><Input id="c" type="number" min={512} max={32768} step={512} value={ai.num_ctx} onChange={(e) => setAi({ num_ctx: num(e.target.value, 4096) })} /></Field>
            <Field label="GPU layers" hint="-1 automatic, 0 CPU only" htmlFor="g"><Input id="g" type="number" min={-1} max={99} value={ai.num_gpu} onChange={(e) => setAi({ num_gpu: num(e.target.value, -1) })} /></Field>
            <Field label="Analysis timeout (seconds)" htmlFor="to"><Input id="to" type="number" min={10} value={ai.timeout_seconds} onChange={(e) => setAi({ timeout_seconds: num(e.target.value, 180) })} /></Field>
            <Field label="Retries on invalid output" htmlFor="r"><Input id="r" type="number" min={0} max={5} value={ai.max_retries} onChange={(e) => setAi({ max_retries: num(e.target.value, 2) })} /></Field>
            <Field label="Text sent per chunk (characters)" hint="Smaller is safer for small models" htmlFor="mc"><Input id="mc" type="number" min={1000} step={500} value={ai.max_doc_chars} onChange={(e) => setAi({ max_doc_chars: num(e.target.value, 12000) })} /></Field>
          </div>
        </Card>

        <Card><CardHeader title="Notification rules" />
          <div className="divide-y divide-line px-4">
            <Row label="Telegram"><Switch label="Telegram enabled" checked={n.telegram_enabled} onCheckedChange={(v) => setN({ telegram_enabled: v })} /></Row>
            <Row label="Email"><Switch label="Email enabled" checked={n.email_enabled} onCheckedChange={(v) => setN({ email_enabled: v })} /></Row>
            <Row label="Minimum importance" hint="For companies not on your watchlist"><Select className="w-32" value={n.min_importance} onChange={(e) => setN({ min_importance: e.target.value as typeof n.min_importance })}><option value="CRITICAL">Critical</option><option value="HIGH">High</option><option value="MEDIUM">Medium</option><option value="LOW">Low</option></Select></Row>
            <Row label="Every watchlist announcement" hint="Regardless of importance"><Switch label="Notify all watchlist" checked={n.watchlist_all} onCheckedChange={(v) => setN({ watchlist_all: v })} /></Row>
            <Row label="Positive news"><Switch label="Notify positive" checked={n.notify_positive} onCheckedChange={(v) => setN({ notify_positive: v })} /></Row>
            <Row label="Negative news"><Switch label="Notify negative" checked={n.notify_negative} onCheckedChange={(v) => setN({ notify_negative: v })} /></Row>
            <Row label="Neutral news" hint="Off by default to prevent spam"><Switch label="Notify neutral" checked={n.notify_neutral} onCheckedChange={(v) => setN({ notify_neutral: v })} /></Row>
            <Row label="Cooldown per company (minutes)" hint="Critical events ignore the cooldown"><Input className="w-24" type="number" min={0} max={1440} value={n.cooldown_minutes} onChange={(e) => setN({ cooldown_minutes: num(e.target.value, 30) })} /></Row>
            <Row label="Quiet hours"><Switch label="Quiet hours" checked={n.quiet_hours.enabled} onCheckedChange={(v) => setN({ quiet_hours: { ...n.quiet_hours, enabled: v } })} /></Row>
            {n.quiet_hours.enabled && <div className="space-y-2 py-3"><div className="grid grid-cols-2 gap-3"><Field label="From" htmlFor="qs"><Input id="qs" type="time" value={n.quiet_hours.start} onChange={(e) => setN({ quiet_hours: { ...n.quiet_hours, start: e.target.value } })} /></Field><Field label="Until" htmlFor="qe"><Input id="qe" type="time" value={n.quiet_hours.end} onChange={(e) => setN({ quiet_hours: { ...n.quiet_hours, end: e.target.value } })} /></Field></div>
              <Row label="Still send critical alerts"><Switch label="Critical bypass" checked={n.quiet_hours.critical_bypass} onCheckedChange={(v) => setN({ quiet_hours: { ...n.quiet_hours, critical_bypass: v } })} /></Row></div>}
            <Row label="Daily summary"><Switch label="Daily summary" checked={n.daily_summary.enabled} onCheckedChange={(v) => setN({ daily_summary: { ...n.daily_summary, enabled: v } })} /></Row>
            {n.daily_summary.enabled && <div className="py-3"><Field label="Send at" htmlFor="ds"><Input id="ds" type="time" className="w-36" value={n.daily_summary.time} onChange={(e) => setN({ daily_summary: { ...n.daily_summary, time: e.target.value } })} /></Field></div>}
          </div>
        </Card>

        <Card><CardHeader title="Telegram and Gmail credentials" action={<Lock className="size-4 text-muted" />} />
          <div className="space-y-4 p-4">
            {noKey && <div className="rounded-xl border border-accent/40 bg-accent/5 p-3 text-xs">Saving credentials here needs <span className="mono">SECRETS_ENCRYPTION_KEY</span> in your <span className="mono">.env</span>. Without it, put <span className="mono">TELEGRAM_BOT_TOKEN</span>, <span className="mono">SMTP_PASSWORD</span> and the rest in <span className="mono">.env</span> and restart the stack.</div>}
            <div className="grid gap-4 sm:grid-cols-2">
              <SecretField name="telegram_bot_token" label="Telegram bot token" configured={s.secrets_configured.telegram_bot_token} value={secrets.telegram_bot_token} onChange={(v) => setSecrets({ ...secrets, telegram_bot_token: v })} disabled={noKey} hint="From @BotFather" />
              <SecretField name="telegram_chat_id" label="Telegram chat ID" type="text" configured={s.secrets_configured.telegram_chat_id} value={secrets.telegram_chat_id} onChange={(v) => setSecrets({ ...secrets, telegram_chat_id: v })} disabled={noKey} hint="Message your bot first, then read getUpdates" />
              <SecretField name="smtp_username" label="Gmail address (SMTP user)" type="text" configured={s.secrets_configured.smtp_username} value={secrets.smtp_username} onChange={(v) => setSecrets({ ...secrets, smtp_username: v })} disabled={noKey} />
              <SecretField name="smtp_password" label="Gmail app password" configured={s.secrets_configured.smtp_password} value={secrets.smtp_password} onChange={(v) => setSecrets({ ...secrets, smtp_password: v })} disabled={noKey} hint="16-character app password, not your Google password" />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Send emails to" htmlFor="et"><Input id="et" type="email" value={n.email_to} onChange={(e) => setN({ email_to: e.target.value })} /></Field>
              <Field label="From address (optional)" htmlFor="ef"><Input id="ef" type="email" value={n.email_from} onChange={(e) => setN({ email_from: e.target.value })} /></Field>
              <Field label="SMTP host" htmlFor="sh"><Input id="sh" value={n.smtp_host} onChange={(e) => setN({ smtp_host: e.target.value })} /></Field>
              <Field label="SMTP port" htmlFor="sp"><Input id="sp" type="number" value={n.smtp_port} onChange={(e) => setN({ smtp_port: num(e.target.value, 587) })} /></Field>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" disabled={noKey} loading={saveSecrets.isPending} onClick={() => saveSecrets.mutate()}>Save credentials</Button>
              <Button onClick={() => save.mutate(undefined, { onSuccess: () => test.mutate("telegram") })} loading={test.isPending && test.variables === "telegram"}>Save and send Telegram test</Button>
              <Button onClick={() => save.mutate(undefined, { onSuccess: () => test.mutate("email") })} loading={test.isPending && test.variables === "email"}>Save and send email test</Button>
            </div>
          </div>
        </Card>

        <Card><CardHeader title="Exchange collectors and polling" />
          <div className="divide-y divide-line px-4">
            {([["sec", "SEC EDGAR (official feed)", 30], ["nse", "NSE India (best effort)", 30], ["bse", "BSE India (best effort)", 30], ["rss", "RSS news feeds", 60]] as const).map(([k, label, min]) => (
              <Row key={k} label={label} hint={`Poll every (seconds, min ${min})`}>
                <div className="flex items-center gap-3"><Input className="w-24" type="number" min={min} value={Number(s.collectors[`${k}_poll_seconds`])} onChange={(e) => setC(`${k}_poll_seconds`, num(e.target.value, min))} /><Switch label={`${label} enabled`} checked={Boolean(s.collectors[`${k}_enabled`])} onCheckedChange={(v) => setC(`${k}_enabled`, v)} /></div>
              </Row>))}
          </div>
          <p className="px-4 pb-4 pt-2 text-xs text-muted">Changes are picked up by the collector on its next cycle, no restart needed. Polling NSE or BSE faster than 60 seconds can get your IP blocked.</p>
        </Card>

        <Card><CardHeader title="General" />
          <div className="grid gap-4 p-4 sm:grid-cols-2">
            <Field label="Display timezone" hint="All times are stored in UTC and shown in this timezone" htmlFor="tz"><Select id="tz" value={s.timezone} onChange={(e) => setS({ ...s, timezone: e.target.value })}>{(TZ.includes(s.timezone) ? TZ : [s.timezone, ...TZ]).map((z) => <option key={z}>{z}</option>)}</Select></Field>
            <Field label="Data retention (days)" hint="0 keeps everything" htmlFor="rd"><Input id="rd" type="number" min={0} max={3650} value={s.retention_days} onChange={(e) => setS({ ...s, retention_days: num(e.target.value, 365) })} /></Field>
          </div>
        </Card>

        <Card><CardHeader title="RSS sources" action={<Badge className="bg-panel-2 text-muted">{feeds.data?.is_default ? "defaults" : "custom"}</Badge>} />
          <div className="space-y-3 p-4">
            {rss.map((f, i) => (
              <div key={i} className="grid grid-cols-[1fr_auto] gap-2 rounded-xl border border-line p-3 sm:grid-cols-[9rem_1fr_6rem_auto_auto]">
                <Input aria-label="Feed id" value={f.id} onChange={(e) => setRss(rss.map((x, j) => j === i ? { ...x, id: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-") } : x))} />
                <Input aria-label="Feed URL" className="col-span-2 sm:col-span-1 sm:order-none order-last" value={f.url} onChange={(e) => setRss(rss.map((x, j) => j === i ? { ...x, url: e.target.value } : x))} />
                <Select aria-label="Market" value={f.market} onChange={(e) => setRss(rss.map((x, j) => j === i ? { ...x, market: e.target.value as RssFeed["market"] } : x))}><option value="IN">India</option><option value="US">US</option><option value="GLOBAL">Global</option></Select>
                <div className="flex items-center"><Switch label={`${f.id} enabled`} checked={f.enabled} onCheckedChange={(v) => setRss(rss.map((x, j) => j === i ? { ...x, enabled: v } : x))} /></div>
                <Button size="icon" variant="ghost" aria-label="Remove feed" onClick={() => setRss(rss.filter((_, j) => j !== i))}><Trash2 className="size-4" /></Button>
              </div>))}
            <div className="flex flex-wrap gap-2"><Button size="sm" onClick={() => setRss([...rss, { id: `feed-${rss.length + 1}`, url: "https://", market: "GLOBAL", enabled: true }])}><Plus className="size-4" />Add feed</Button>
              <Button size="sm" variant="primary" onClick={() => saveRss.mutate()} loading={saveRss.isPending}>Save RSS sources</Button></div>
          </div>
        </Card>
      </div>

      <div className="safe-b fixed inset-x-0 bottom-0 z-30 border-t border-line bg-bg/90 p-3 backdrop-blur sm:hidden"><Button variant="primary" className="w-full" onClick={() => save.mutate()} loading={save.isPending}>Save settings</Button></div>
      <p className={cn("text-xs text-muted", "hidden")}>.</p>
    </div>
  );
}
