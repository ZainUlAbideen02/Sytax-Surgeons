"use client";

import { useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { fetchLocations, fetchMe, type LocationRead } from "@/lib/api";
import {
  createAdminResearchSource,
  disableAdminResearchSource,
  fetchAdminCategories,
  fetchAdminResearchIngestionLog,
  fetchAdminResearchSourceLogs,
  fetchAdminResearchSources,
  refreshAdminResearchSource,
  updateAdminResearchSource,
  type AdminResearchSource,
  type AdminResearchSourceInput,
} from "@/lib/opportunities-api";

type SourceDraft = AdminResearchSourceInput;

const blankSource = (): SourceDraft => ({
  slug: "",
  name: "",
  base_url: "",
  query: "",
  category_id: null,
  location_id: null,
  enabled: false,
  interval_minutes: 1440,
  max_results: 10,
});

function asDraft(source: AdminResearchSource): SourceDraft {
  return {
    slug: source.slug,
    name: source.name,
    base_url: source.base_url,
    query: source.query,
    category_id: source.category_id,
    location_id: source.location_id,
    enabled: source.enabled,
    interval_minutes: source.interval_minutes,
    max_results: source.max_results,
  };
}

function locationLabel(location: LocationRead, locations: LocationRead[]) {
  const byId = new Map(locations.map((item) => [item.id, item]));
  const names = [location.name];
  let parentId = location.parent_id;
  let depth = 0;
  while (parentId && depth < 6) {
    const parent = byId.get(parentId);
    if (!parent) break;
    names.push(parent.name);
    parentId = parent.parent_id;
    depth += 1;
  }
  return names.reverse().join(" · ");
}

function responseItems(value: unknown): unknown[] {
  if (Array.isArray(value)) return value;
  if (value && typeof value === "object" && "items" in value && Array.isArray(value.items)) return value.items;
  return value == null ? [] : [value];
}

function logId(value: unknown): string | null {
  return value && typeof value === "object" && "id" in value && typeof value.id === "string" ? value.id : null;
}

function displayDate(value: string | null) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat("en-PK", { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function derivedDomain(value: string) {
  try {
    return new URL(value).hostname;
  } catch {
    return "Enter a valid HTTPS base URL";
  }
}

export default function AdminResearchSourcesPage() {
  const { isLoaded, isSignedIn, getToken } = useSupabaseAuth();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<SourceDraft>(blankSource);
  const [selectedLogId, setSelectedLogId] = useState<string | null>(null);

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchMe(token);
    },
  });
  const isAdmin = meQuery.data?.role === "admin" || meQuery.data?.role === "super_admin";
  const sourcesQuery = useQuery({
    queryKey: ["admin", "research-sources"],
    enabled: Boolean(isAdmin),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchAdminResearchSources(token);
    },
  });
  const categoriesQuery = useQuery({
    queryKey: ["opportunities", "admin-categories"],
    enabled: Boolean(isAdmin),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchAdminCategories(token);
    },
  });
  const locationsQuery = useQuery({ queryKey: ["locations"], enabled: Boolean(isAdmin), queryFn: fetchLocations });
  const locations = useMemo(
    () => [...(locationsQuery.data ?? [])].sort((a, b) => locationLabel(a, locationsQuery.data ?? []).localeCompare(locationLabel(b, locationsQuery.data ?? []))),
    [locationsQuery.data]
  );
  const selectedSource = sourcesQuery.data?.items.find((source) => source.id === selectedId) ?? null;

  const saveMutation = useMutation({
    mutationFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      const payload = {
        ...draft,
        slug: draft.slug.trim(),
        name: draft.name.trim(),
        base_url: draft.base_url.trim(),
        query: draft.query.trim(),
      };
      return selectedId
        ? updateAdminResearchSource(token, selectedId, payload)
        : createAdminResearchSource(token, payload);
    },
    onSuccess: (source) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "research-sources"] });
      if (source?.id) {
        setSelectedId(source.id);
        setDraft(asDraft(source));
      }
    },
  });
  const disableMutation = useMutation({
    mutationFn: async (sourceId: string) => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return disableAdminResearchSource(token, sourceId);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin", "research-sources"] }),
  });
  const refreshMutation = useMutation({
    mutationFn: async (sourceId: string) => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return refreshAdminResearchSource(token, sourceId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "research-sources"] });
      if (selectedId) queryClient.invalidateQueries({ queryKey: ["admin", "research-source-logs", selectedId] });
    },
  });
  const logsQuery = useQuery({
    queryKey: ["admin", "research-source-logs", selectedId],
    enabled: Boolean(isAdmin && selectedId),
    queryFn: async () => {
      const token = await getToken();
      if (!token || !selectedId) throw new Error("Your session has expired. Sign in again.");
      return fetchAdminResearchSourceLogs(token, selectedId);
    },
  });
  const logDetailQuery = useQuery({
    queryKey: ["admin", "research-ingestion-log", selectedLogId],
    enabled: Boolean(isAdmin && selectedLogId),
    queryFn: async () => {
      const token = await getToken();
      if (!token || !selectedLogId) throw new Error("Your session has expired. Sign in again.");
      return fetchAdminResearchIngestionLog(token, selectedLogId);
    },
  });

  function updateDraft<Key extends keyof SourceDraft>(key: Key, value: SourceDraft[Key]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  if (!isLoaded) return <main className="container py-16"><p className="text-sm text-[#52606d]">Checking your session…</p></main>;
  if (!isSignedIn) return <main className="container py-16"><Card className="mx-auto max-w-lg"><CardHeader><CardTitle>Sign in required</CardTitle><CardDescription>Sign in with an admin account to manage research sources.</CardDescription></CardHeader><CardContent><Button asChild><Link href="/login">Sign in</Link></Button></CardContent></Card></main>;
  if (meQuery.isLoading) return <main className="container py-16"><p className="flex items-center gap-2 text-sm text-[#52606d]"><Loader2 className="h-4 w-4 animate-spin" />Loading your access…</p></main>;
  if (!isAdmin) return <main className="container py-16"><Alert variant="destructive">This page is available to administrators only.</Alert></main>;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    saveMutation.mutate();
  }

  const logs = responseItems(logsQuery.data);
  return (
    <main className="container space-y-6 py-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="eyebrow">Administration</div><h1 className="mt-2 text-3xl font-bold tracking-tight text-[#102a43]">Research sources</h1><p className="mb-0 mt-2 max-w-2xl text-sm text-[#52606d]">Manage scheduled public source searches and inspect ingestion logs. Research results remain candidates until reviewed.</p></div>
        <Button asChild variant="secondary"><Link href="/admin/opportunities"><ShieldCheck className="h-4 w-4" />Opportunity review</Link></Button>
      </div>

      {sourcesQuery.isError && <Alert variant="destructive">Unable to load source records: {(sourcesQuery.error as Error).message}</Alert>}
      {saveMutation.isError && <Alert variant="destructive">Unable to save source: {(saveMutation.error as Error).message}</Alert>}
      {disableMutation.isError && <Alert variant="destructive">Unable to disable source: {(disableMutation.error as Error).message}</Alert>}
      {refreshMutation.isError && <Alert variant="destructive">Unable to run source refresh: {(refreshMutation.error as Error).message}</Alert>}
      {refreshMutation.isSuccess && <Alert variant="success">Refresh request submitted. Check the source logs for its result.</Alert>}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <Card>
          <CardHeader><div className="flex items-center justify-between gap-3"><div><CardTitle>Configured sources</CardTitle><CardDescription>{sourcesQuery.data?.total ?? 0} total</CardDescription></div><Button type="button" variant="secondary" size="sm" onClick={() => { setSelectedId(null); setDraft(blankSource()); setSelectedLogId(null); }}><Plus className="h-4 w-4" />New source</Button></div></CardHeader>
          <CardContent className="space-y-3">
            {sourcesQuery.isLoading ? <p className="m-0 text-sm text-[#52606d]">Loading source records…</p> : (sourcesQuery.data?.items ?? []).length === 0 ? <div className="rounded-xl border border-dashed border-[#b9d6d1] p-4 text-sm text-[#52606d]">No research sources are configured.</div> : (sourcesQuery.data?.items ?? []).map((source) => (
              <button key={source.id} type="button" onClick={() => { setSelectedId(source.id); setDraft(asDraft(source)); setSelectedLogId(null); }} className={`w-full rounded-xl border p-3 text-left ${selectedId === source.id ? "border-[#0f766e] bg-[#e7f5f3]" : "border-[#d9e8e5] hover:bg-[#f8f6f1]"}`}>
                <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-semibold text-[#102a43]">{source.name}</span><Badge variant={source.enabled ? "success" : "outline"}>{source.enabled ? "Enabled" : "Disabled"}</Badge></div>
                <p className="mb-0 mt-1 truncate text-xs text-[#52606d]">{source.domain} · {source.slug}</p><p className="mb-0 mt-1 text-xs text-[#7b8794]">Next run: {displayDate(source.next_run_at)}</p>
              </button>
            ))}
            {(sourcesQuery.data?.total ?? 0) > (sourcesQuery.data?.items.length ?? 0) && <p className="m-0 text-xs text-[#7b8794]">Showing {sourcesQuery.data?.items.length} of {sourcesQuery.data?.total} sources.</p>}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>{selectedId ? "Edit source" : "Create source"}</CardTitle><CardDescription>Configure a scheduled public source query and its refresh interval.</CardDescription></CardHeader>
            <CardContent>
              <form onSubmit={submit} className="space-y-4">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="space-y-1.5"><label htmlFor="source-slug" className="text-sm font-semibold">Slug</label><Input id="source-slug" required maxLength={80} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={draft.slug} onChange={(event) => updateDraft("slug", event.target.value.toLowerCase())} /></div>
                  <div className="space-y-1.5"><label htmlFor="source-name" className="text-sm font-semibold">Name</label><Input id="source-name" required maxLength={160} value={draft.name} onChange={(event) => updateDraft("name", event.target.value)} /></div>
                  <div className="space-y-1.5"><label htmlFor="source-base-url" className="text-sm font-semibold">Base URL (HTTPS)</label><Input id="source-base-url" type="url" pattern="https://.*" title="Use an HTTPS base URL." required maxLength={2048} value={draft.base_url} onChange={(event) => updateDraft("base_url", event.target.value)} placeholder="https://example.gov.pk" /></div>
                  <div className="space-y-1.5"><label className="text-sm font-semibold">Derived domain</label><p className="m-0 flex h-10 items-center rounded-xl border border-[#d9e8e5] bg-[#f8f6f1] px-3 text-sm text-[#52606d]">{derivedDomain(draft.base_url)}</p></div>
                </div>
                <div className="space-y-1.5"><label htmlFor="source-query" className="text-sm font-semibold">Search query</label><Textarea id="source-query" required maxLength={300} value={draft.query} onChange={(event) => updateDraft("query", event.target.value)} className="min-h-20" /></div>
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="space-y-1.5"><label htmlFor="source-category" className="text-sm font-semibold">Category filter</label><select id="source-category" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.category_id ?? ""} onChange={(event) => updateDraft("category_id", event.target.value || null)}><option value="">All categories</option>{(categoriesQuery.data ?? []).map((category) => <option key={category.id} value={category.id}>{category.name}{category.is_active === false ? " (inactive)" : ""}</option>)}</select></div>
                  <div className="space-y-1.5"><label htmlFor="source-location" className="text-sm font-semibold">Location filter</label><select id="source-location" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.location_id ?? ""} onChange={(event) => updateDraft("location_id", event.target.value || null)}><option value="">All regions</option>{locations.map((location) => <option key={location.id} value={location.id}>{locationLabel(location, locations)}</option>)}</select></div>
                  <div className="space-y-1.5"><label htmlFor="source-interval" className="text-sm font-semibold">Interval (minutes)</label><Input id="source-interval" type="number" min={60} max={10080} required value={draft.interval_minutes} onChange={(event) => updateDraft("interval_minutes", Number(event.target.value))} /></div>
                  <div className="space-y-1.5"><label htmlFor="source-max-results" className="text-sm font-semibold">Maximum results</label><Input id="source-max-results" type="number" min={1} max={10} required value={draft.max_results} onChange={(event) => updateDraft("max_results", Number(event.target.value))} /></div>
                </div>
                <label className="flex items-center gap-2 text-sm font-semibold text-[#334e68]"><input type="checkbox" checked={draft.enabled} onChange={(event) => updateDraft("enabled", event.target.checked)} className="accent-[#0f766e]" />Enable scheduled ingestion</label>
                {selectedSource && <div className="grid gap-2 rounded-xl bg-[#f8f6f1] p-3 text-xs text-[#52606d] sm:grid-cols-2"><p className="m-0">Last run: {displayDate(selectedSource.last_run_at)}</p><p className="m-0">Next run: {displayDate(selectedSource.next_run_at)}</p></div>}
                <div className="flex flex-wrap gap-2"><Button type="submit" disabled={saveMutation.isPending}>{saveMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}{selectedId ? "Save source" : "Create source"}</Button>{selectedId && <><Button type="button" variant="secondary" disabled={refreshMutation.isPending} onClick={() => refreshMutation.mutate(selectedId)}>{refreshMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}Refresh now</Button>{selectedSource?.enabled && <Button type="button" variant="destructive" disabled={disableMutation.isPending} onClick={() => disableMutation.mutate(selectedId)}>Disable source</Button>}</>}</div>
                {saveMutation.isSuccess && <Alert variant="success">Source saved.</Alert>}
              </form>
            </CardContent>
          </Card>

          {selectedId && <Card>
            <CardHeader><div className="flex flex-wrap items-center justify-between gap-2"><div><CardTitle>Ingestion logs</CardTitle><CardDescription>Run history and full details for selected log entries.</CardDescription></div><Button type="button" variant="secondary" size="sm" onClick={() => void logsQuery.refetch()}><RefreshCw className="h-4 w-4" />Refresh logs</Button></div></CardHeader>
            <CardContent className="space-y-4">
              {logsQuery.isError && <Alert variant="destructive">Unable to load source logs: {(logsQuery.error as Error).message}</Alert>}
              {logsQuery.isLoading ? <p className="m-0 text-sm text-[#52606d]">Loading source logs…</p> : logs.length === 0 ? <p className="m-0 text-sm text-[#52606d]">No ingestion logs are available for this source.</p> : logs.map((log, index) => {
                const id = logId(log);
                return <article key={id ?? index} className="rounded-xl border border-[#d9e8e5] p-3"><div className="mb-2 flex flex-wrap items-center justify-between gap-2"><span className="text-xs font-semibold text-[#52606d]">Log {id ?? index + 1}</span>{id && <Button type="button" variant="secondary" size="sm" onClick={() => setSelectedLogId(id)}>View details</Button>}</div><pre className="m-0 max-h-40 overflow-auto whitespace-pre-wrap break-words text-xs text-[#334e68]">{JSON.stringify(log, null, 2)}</pre></article>;
              })}
              {selectedLogId && <div className="space-y-2 rounded-xl bg-[#f8f6f1] p-3"><div className="flex items-center justify-between gap-2"><h3 className="m-0 text-sm font-semibold text-[#102a43]">Ingestion log details</h3><Button type="button" variant="ghost" size="sm" onClick={() => setSelectedLogId(null)}>Close</Button></div>{logDetailQuery.isError && <Alert variant="destructive">Unable to load log details: {(logDetailQuery.error as Error).message}</Alert>}{logDetailQuery.isLoading ? <p className="m-0 text-sm text-[#52606d]">Loading log details…</p> : logDetailQuery.data !== undefined && <pre className="m-0 max-h-64 overflow-auto whitespace-pre-wrap break-words text-xs text-[#334e68]">{JSON.stringify(logDetailQuery.data, null, 2)}</pre>}</div>}
            </CardContent>
          </Card>}
        </div>
      </div>
    </main>
  );
}
