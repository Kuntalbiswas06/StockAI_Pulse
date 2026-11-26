import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { Shell } from "@/components/Shell";
import { Empty, Skeleton } from "@/components/ui/primitives";
import Dashboard from "@/pages/Dashboard";
import News from "@/pages/News";

const Watchlist = lazy(() => import("@/pages/Watchlist"));
const Intelligence = lazy(() => import("@/pages/Intelligence"));
const Company = lazy(() => import("@/pages/Company"));
const SearchPage = lazy(() => import("@/pages/Search"));
const Notifications = lazy(() => import("@/pages/Notifications"));
const SettingsPage = lazy(() => import("@/pages/Settings"));

export default function App() {
  return (
    <Suspense fallback={<Skeleton className="h-64" />}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Dashboard />} />
          <Route path="news" element={<News />} />
          <Route path="watchlist" element={<Watchlist />} />
          <Route path="intel" element={<Intelligence />} />
          <Route path="intel/:id" element={<Intelligence />} />
          <Route path="company" element={<Company />} />
          <Route path="company/:ticker" element={<Company />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<Empty title="Page not found" hint="Use the navigation to get back to the dashboard." />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
