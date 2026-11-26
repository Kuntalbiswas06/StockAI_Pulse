import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import { get } from "@/services/api";
import { useLiveState } from "@/hooks/useLive";
import type { ServicesHealth } from "@/types";

// `short` is the label used in the compact pill nav; `label` is used in the full-screen menu.
const NAV = [
  { to: "/", label: "Dashboard", short: "Dashboard", end: true },
  { to: "/news", label: "Live news", short: "News" },
  { to: "/watchlist", label: "Watchlist", short: "Watchlist" },
  { to: "/intel", label: "AI intelligence", short: "Intelligence" },
  { to: "/company", label: "Company research", short: "Companies" },
  { to: "/search", label: "Search", short: "Search" },
  { to: "/notifications", label: "Notifications", short: "Alerts" },
  { to: "/settings", label: "Settings", short: "Settings" },
];

function useOverallHealth() {
  const { data, isError } = useQuery({ queryKey: ["health"], queryFn: () => get<ServicesHealth>("/api/health/services"), refetchInterval: 20_000 });
  if (isError) return { level: "down" as const, text: "Backend unreachable" };
  if (!data) return { level: "unknown" as const, text: "Checking services" };
  const down = [data.mongodb, data.redis].some((s) => s.status === "down");
  const degraded = data.ollama.status === "down" || data.collectors.some((c) => c.status === "down" || c.status === "degraded");
  if (down) return { level: "down" as const, text: "Core service down" };
  if (degraded) return { level: "warn" as const, text: "Some sources degraded" };
  return { level: "ok" as const, text: "All services running" };
}

export function Shell() {
  const [menu, setMenu] = useState(false);
  const [hidden, setHidden] = useState(false);
  const live = useLiveState();
  const health = useOverallHealth();
  const loc = useLocation();
  const bar = useRef<HTMLElement>(null);
  const spot = useRef<HTMLDivElement>(null);
  const dot = { ok: "bg-pos", warn: "bg-accent", down: "bg-neg", unknown: "bg-muted" }[health.level];

  // Scroll progress bar + hide the nav while scrolling down (as on the portfolio).
  useEffect(() => {
    let last = window.scrollY;
    let raf = 0;
    const tick = () => {
      raf = 0;
      const y = window.scrollY;
      const max = document.documentElement.scrollHeight - window.innerHeight;
      bar.current?.style.setProperty("--p", String(max > 0 ? Math.min(1, y / max) : 0));
      if (Math.abs(y - last) > 6) { setHidden(y > last && y > 160); last = y; }
    };
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(tick); };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => { window.removeEventListener("scroll", onScroll); if (raf) cancelAnimationFrame(raf); };
  }, []);

  // Soft blue spotlight that follows a mouse (fine pointers only).
  useEffect(() => {
    if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    const onMove = (e: MouseEvent) => {
      spot.current?.style.setProperty("--mx", `${e.clientX}px`);
      spot.current?.style.setProperty("--my", `${e.clientY}px`);
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  // Close the menu and reset scroll on navigation between top-level pages.
  const section = loc.pathname.split("/")[1] || "home";
  useEffect(() => { setMenu(false); setHidden(false); window.scrollTo({ top: 0 }); }, [section]);
  useEffect(() => {
    document.body.style.overflow = menu ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [menu]);

  const liveText = live.state === "live" ? "Live" : live.state === "connecting" ? "Connecting" : "Reconnecting";

  return (
    <div className="relative min-h-dvh">
      <div ref={spot} className="spot" aria-hidden />
      <span ref={bar} className="progress" aria-hidden><i style={{ transform: "scaleX(var(--p, 0))" }} /></span>

      {/* floating pill nav */}
      <header className={cn("safe-t pointer-events-none fixed inset-x-0 top-0 z-50 flex justify-center px-[var(--pad)] py-4 transition-transform duration-[600ms] [transition-timing-function:var(--ease)]", hidden && !menu && "-translate-y-[120%]")}>
        <div className="pointer-events-auto flex w-[min(1240px,100%)] items-center gap-3 rounded-full border border-line bg-bg/60 py-2 pl-5 pr-2 backdrop-blur-[14px] lg:gap-5">
          <NavLink to="/" className="display mr-auto whitespace-nowrap text-[26px] leading-none tracking-tight" aria-label="StockPulse AI home">
            Stock<em>Pulse</em><span className="ml-2 font-sans text-[13px] not-italic text-muted max-xl:hidden">AI</span>
          </NavLink>

          <nav className="hidden items-center gap-5 text-[14px] lg:flex xl:gap-7" aria-label="Main">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => cn("nav-link py-1 transition-colors", isActive ? "active text-ink" : "text-muted hover:text-ink")}>{n.short}</NavLink>
            ))}
          </nav>

          <div className="hidden items-center gap-3 rounded-full border border-line px-3.5 py-2 xl:flex" aria-live="polite">
            <span className="label flex items-center gap-2 text-muted" title={health.text}><span className={cn("size-1.5 rounded-full", dot)} />{health.level === "ok" ? "Healthy" : health.level === "unknown" ? "Checking" : "Degraded"}</span>
            <span className="h-3 w-px bg-line-2" />
            <span className="label flex items-center gap-2 text-muted"><span className={cn("size-1.5 rounded-full", live.state === "live" ? "bg-pos live-dot" : "bg-accent")} />{liveText}</span>
          </div>

          {/* tablet / phone: compact live dot + burger */}
          <span className="flex items-center gap-2 xl:hidden" title={`${health.text} · ${liveText}`}>
            <span className={cn("size-2 rounded-full", dot)} /><span className={cn("size-2 rounded-full", live.state === "live" ? "bg-pos live-dot" : "bg-accent")} />
          </span>
          <button className="relative size-11 lg:hidden" aria-expanded={menu} aria-controls="app-menu" aria-label={menu ? "Close menu" : "Open menu"} onClick={() => setMenu((m) => !m)}>
            <i className={cn("absolute left-3 right-3 top-[18px] h-[1.5px] bg-ink transition-transform duration-500", menu && "translate-y-[3.5px] rotate-45")} />
            <i className={cn("absolute left-3 right-3 top-[25px] h-[1.5px] bg-ink transition-transform duration-500", menu && "-translate-y-[3.5px] -rotate-45")} />
          </button>
        </div>
      </header>

      {/* full-screen menu */}
      <nav id="app-menu" className={cn("menu lg:hidden", menu && "open")} aria-label="Menu" aria-hidden={!menu}>
        {NAV.map((n, i) => (
          <NavLink key={n.to} to={n.to} end={n.end} tabIndex={menu ? 0 : -1} onClick={() => setMenu(false)}
            className={({ isActive }) => cn("display flex items-baseline gap-4 border-b border-line py-2 text-[clamp(36px,10vw,64px)] transition-colors hover:text-accent", isActive ? "italic text-accent" : "text-ink")}>
            <span className="label w-6 shrink-0 text-faint not-italic">{String(i + 1).padStart(2, "0")}</span>{n.label}
          </NavLink>
        ))}
        <p className="label mt-6 flex items-center gap-2 text-muted"><span className={cn("size-1.5 rounded-full", dot)} />{health.text} · {liveText}</p>
      </nav>

      <main className="relative z-[2] px-[var(--pad)] pb-10 pt-[104px]">
        <div key={section} className="page-in mx-auto w-full max-w-[1500px]"><Outlet /></div>
        <footer className="mx-auto mt-24 flex w-full max-w-[1500px] flex-wrap items-center justify-between gap-3 border-t border-line pt-5 text-faint">
          <span className="label">StockPulse AI</span>
          <span className="label">Source-linked, AI-assisted. Not investment advice.</span>
        </footer>
      </main>
    </div>
  );
}
