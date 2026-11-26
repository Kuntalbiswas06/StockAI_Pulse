import { useState } from "react";
import { Search } from "lucide-react";
import { Card, Empty, ErrorBox, Input, PageHead, Pagination } from "@/components/ui/primitives";
import { EMPTY_FILTERS, FiltersPanel, type Filters } from "@/components/Filters";
import { NewsRow, NewsRowSkeleton } from "@/components/NewsRow";
import { useAnnouncements } from "@/hooks/useAnnouncements";
import { useDebounce } from "@/hooks/useDebounce";
import { useLiveState } from "@/hooks/useLive";

export default function News() {
  const [f, setF] = useState<Filters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const dq = useDebounce(f.q);
  const set = (p: Partial<Filters>) => { setF((x) => ({ ...x, ...p })); setPage(1); };
  const { data, isLoading, error, refetch, isFetching } = useAnnouncements({ ...f, q: dq }, page, 25);
  const live = useLiveState();

  return (
    <div className="space-y-6">
      <PageHead index="02" eyebrow="Live news" title={<>Live <em>news</em></>} sub={`${data ? `${data.total.toLocaleString()} announcements` : ""}${isFetching && !isLoading ? " · updating" : ""}`} />
      <FiltersPanel f={f} set={set} reset={() => { setF(EMPTY_FILTERS); setPage(1); }}>
        <div className="relative"><Search className="pointer-events-none absolute left-4 top-3 size-4 text-muted" /><Input className="pl-11" placeholder="Search headlines, companies, tickers" value={f.q} onChange={(e) => set({ q: e.target.value })} aria-label="Search news" /></div>
      </FiltersPanel>
      <Card>
        {error ? <ErrorBox error={error} retry={() => refetch()} /> : isLoading ? <>{[0, 1, 2, 3, 4].map((i) => <NewsRowSkeleton key={i} />)}</> :
          data && data.items.length === 0 ? (
            <Empty title="No announcements match" hint={live.state === "live" ? "Nothing yet for these filters. New announcements appear here automatically." : "Clear the filters, or check collector status on the dashboard."} />
          ) : data?.items.map((a) => <NewsRow key={a.id} a={a} />)}
        {data && <Pagination page={data.page} pages={data.pages} onChange={(p) => { setPage(p); window.scrollTo({ top: 0 }); document.querySelector("main")?.scrollTo({ top: 0 }); }} />}
      </Card>
    </div>
  );
}
