import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { get } from "@/services/api";
import type { Announcement, Paged } from "@/types";
import type { Filters } from "@/components/Filters";

export function useAnnouncements(f: Filters, page: number, pageSize = 25, extra: Record<string, string | boolean | undefined> = {}) {
  const params = { ...f, page, page_size: pageSize, ...extra };
  return useQuery({
    queryKey: ["announcements", params],
    queryFn: () => get<Paged<Announcement>>("/api/announcements", params),
    placeholderData: keepPreviousData,
  });
}
