import { forwardRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { cva, type VariantProps } from "class-variance-authority";
import { ChevronLeft, ChevronRight, Inbox, Loader2, X } from "lucide-react";
import { cn } from "@/lib/utils";

/* Pill buttons with a slide-up fill on hover, as on the portfolio. */
const button = cva(
  "btn inline-flex items-center justify-center gap-2 rounded-full font-mono text-[12px] font-medium uppercase tracking-[0.08em] disabled:opacity-40 disabled:pointer-events-none select-none whitespace-nowrap",
  {
    variants: {
      variant: {
        primary: "border border-accent bg-accent text-black [--fill:var(--color-ink)]",
        outline: "border border-ink/40 text-ink [--fill:var(--color-ink)] hover:text-black",
        ghost: "border border-transparent text-muted [--fill:var(--color-panel-2)] hover:text-ink",
        danger: "border border-neg/50 text-neg [--fill:var(--color-neg)] hover:text-black",
      },
      size: { sm: "h-8 px-4 text-[11px]", md: "h-10 px-6", icon: "size-9 px-0" },
    },
    defaultVariants: { variant: "outline", size: "md" },
  },
);
export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button> & { loading?: boolean }>(
  ({ className, variant, size, loading, children, disabled, ...p }, ref) => (
    <button ref={ref} className={cn(button({ variant, size }), className)} disabled={disabled || loading} {...p}>
      {loading && <Loader2 className="size-4 animate-spin" />}{children}
    </button>
  ),
);

/** Filter / tab pill used by the filter rows and tab strips. */
export const chipClass = (active: boolean) => cn(
  "h-8 shrink-0 rounded-full border px-3.5 font-mono text-[11px] uppercase tracking-[0.06em] transition-colors",
  active ? "border-accent bg-accent/10 text-accent" : "border-line-2 text-muted hover:border-ink/50 hover:text-ink",
);

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input ref={ref} className={cn("h-10 w-full rounded-full border border-line-2 bg-transparent px-4 text-sm text-ink placeholder:text-muted/70 transition-colors hover:border-ink/40 focus-visible:border-accent focus-visible:outline-none disabled:opacity-50", className)} {...p} />
));

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(({ className, children, ...p }, ref) => (
  <select ref={ref} className={cn("h-10 w-full rounded-full border border-line-2 bg-bg px-3 text-sm text-ink transition-colors hover:border-ink/40 focus-visible:border-accent focus-visible:outline-none", className)} {...p}>{children}</select>
));

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <section className={cn("rounded-xl border border-line bg-panel/60 backdrop-blur-[2px]", className)}>{children}</section>;
}
export function CardHeader({ title, action, className }: { title: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-center justify-between gap-2 border-b border-line px-4 py-3", className)}>
      <h2 className="label text-muted">{title}</h2>{action}
    </div>
  );
}

/**
 * Page title block, the portfolio's section head: mono index + label, a rule that draws in,
 * then a big serif title where <em> words go italic orange.
 */
export function PageHead({ index, eyebrow, title, action, sub, className }: { index: string; eyebrow: string; title: ReactNode; action?: ReactNode; sub?: ReactNode; className?: string }) {
  return (
    <header className={cn("mb-2", className)}>
      <div className="mb-5 flex items-center gap-4 text-muted">
        <span className="label">{index} — {eyebrow}</span>
        <span className="rule" aria-hidden />
        {sub && <span className="label hidden text-faint sm:inline">{sub}</span>}
      </div>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <h1 className="display text-[clamp(40px,5.4vw,84px)]">{title}</h1>
        {action}
      </div>
    </header>
  );
}

export function Badge({ className, children }: { className?: string; children: ReactNode }) {
  return <span className={cn("inline-flex items-center rounded-full px-2 py-1 font-mono text-[10px] font-medium uppercase leading-none tracking-[0.06em] whitespace-nowrap", className)}>{children}</span>;
}

export function Switch({ checked, onCheckedChange, label, id }: { checked: boolean; onCheckedChange: (v: boolean) => void; label: string; id?: string }) {
  return (
    <SwitchPrimitive.Root id={id} aria-label={label} checked={checked} onCheckedChange={onCheckedChange}
      className="relative h-5 w-9 shrink-0 rounded-full border border-line-2 bg-transparent transition-colors data-[state=checked]:border-accent data-[state=checked]:bg-accent">
      <SwitchPrimitive.Thumb className="block size-3.5 translate-x-[3px] rounded-full bg-ink transition-transform data-[state=checked]:translate-x-[18px] data-[state=checked]:bg-black" />
    </SwitchPrimitive.Root>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-xl bg-ink/[0.05]", className)} />;
}

export function Empty({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 px-4 py-14 text-center">
      <Inbox className="size-7 text-muted/60" aria-hidden />
      <p className="display text-3xl">{title}</p>
      {hint && <p className="max-w-md text-sm text-muted">{hint}</p>}
      {action}
    </div>
  );
}

export function ErrorBox({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div role="alert" className="m-3 rounded-xl border border-neg/40 bg-neg/5 p-4 text-sm">
      <p className="label text-neg">Could not load data</p>
      <p className="mt-1.5 text-muted break-words">{error instanceof Error ? error.message : String(error)}</p>
      {retry && <Button size="sm" className="mt-3" onClick={retry}>Try again</Button>}
    </div>
  );
}

export function Pagination({ page, pages, onChange }: { page: number; pages: number; onChange: (p: number) => void }) {
  if (pages <= 1) return null;
  return (
    <nav className="flex items-center justify-center gap-4 py-4" aria-label="Pagination">
      <Button size="sm" disabled={page <= 1} onClick={() => onChange(page - 1)}><ChevronLeft className="size-4" />Previous</Button>
      <span className="label num text-muted">Page {page} / {pages}</span>
      <Button size="sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next<ChevronRight className="size-4" /></Button>
    </nav>
  );
}

/** Bottom sheet on phones, centred dialog on larger screens. */
export function Sheet({ open, onOpenChange, title, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; children: ReactNode }) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-[70] bg-black/70 backdrop-blur-sm" />
        <DialogPrimitive.Content aria-describedby={undefined}
          className="fixed z-[71] bg-panel border border-line shadow-2xl inset-x-0 bottom-0 max-h-[88dvh] overflow-y-auto rounded-t-2xl safe-b sm:inset-auto sm:left-1/2 sm:top-1/2 sm:-translate-x-1/2 sm:-translate-y-1/2 sm:w-[min(32rem,92vw)] sm:rounded-2xl">
          <div className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-panel px-5 py-4">
            <DialogPrimitive.Title className="display text-3xl">{title}</DialogPrimitive.Title>
            <DialogPrimitive.Close aria-label="Close" className="rounded-full border border-line-2 p-1.5 text-muted transition-colors hover:border-accent hover:text-accent"><X className="size-4" /></DialogPrimitive.Close>
          </div>
          <div className="p-5">{children}</div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: string; children: ReactNode; htmlFor?: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="label block text-muted">{label}</label>
      {children}
      {hint && <p className="text-xs text-muted/80">{hint}</p>}
    </div>
  );
}
