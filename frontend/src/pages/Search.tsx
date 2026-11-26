import { useState } from "react";
import { Search as SearchIcon } from "lucide-react";
import { Card, Empty, ErrorBox, Input, PageHead, Pagination } from "@/components/ui/primitives";
import { EMPTY_FILTERS, FiltersPanel, type Filters } from "@/components/Filters";
import { NewsRow, NewsRowSkeleton } from "@/components/NewsRow";
import { useAnnouncements } from "@/hooks/useAnnouncements";
import { useDebounce } from "@/hooks/useDebounce";

const EXAMPLES = ["Kaynes order", "insider selling", "quarterly results", "government contract", "raising capital"];

export default function SearchPage() {
  const [f, setF] = useState<Filters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const dq = useDebounce(f.q, 400);
  const set = (p: Partial<Filters>) => { setF((x) => ({ ...x, ...p })); setPage(1); };
  const filtered = Boolean(dq || Object.entries(f).some(([k, v]) => k !== "q" && v));
  const { data, isLoading, error, refetch } = useAnnouncements({ ...f, q: dq }, page, 25, { sort: "published" });

  return (
    <div className="space-y-6">
      <PageHead index="06" eyebrow="Archive" title={<>Search <em>history</em></>} sub={data ? `${data.total.toLocaleString()} stored` : undefined} />
      <FiltersPanel f={f} set={set} reset={() => { setF(EMPTY_FILTERS); setPage(1); }} advanced>
        <div className="relative"><SearchIcon className="pointer-events-none absolute left-4 top-3 size-4 text-muted" />
          <Input className="pl-11" placeholder="Company, ticker or keywords" value={f.q} onChange={(e) => set({ q: e.target.value })} aria-label="Search all stored announcements" /></div>
      </FiltersPanel>
      {!filtered && <div className="label flex flex-wrap items-center gap-2 text-faint">Try {EXAMPLES.map((x) => <button key={x} className="rounded-full border border-line-2 px-3 py-1.5 normal-case tracking-normal text-muted transition-colors hover:border-accent hover:text-accent" onClick={() => set({ q: x })}>{x}</button>)}</div>}
      <Card>
        {error ? <ErrorBox error={error} retry={() => refetch()} /> : isLoading ? <>{[0, 1, 2].map((i) => <NewsRowSkeleton key={i} />)}</> :
          data && data.items.length === 0 ? <Empty title="No results" hint="Search covers every stored announcement. Broaden the date range or remove a filter." /> :
            <>
              <div className="label border-b border-line px-5 py-3 text-faint">{data?.total.toLocaleString()} results, newest publication first</div>
              {data?.items.map((a) => <NewsRow key={a.id} a={a} />)}
            </>}
        {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
      </Card>
    </div>
  );
}
