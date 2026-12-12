"use client";

import { useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Loader2, MapPin, Search, ShieldCheck } from "lucide-react";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { OpportunityCard } from "@/components/opportunities/opportunity-card";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { fetchLocations, fetchMe, updateProfileLocation, type LocationRead } from "@/lib/api";
import {
  fetchOpportunityCategories,
  fetchOpportunities,
  fetchSavedOpportunities,
  setOpportunitySaved,
  type OpportunityStatus,
} from "@/lib/opportunities-api";

const PAGE_SIZE = 12;
type BrowseStatus = OpportunityStatus | "all";
type BrowseFunding = "" | "grant" | "scholarship" | "loan" | "subsidy" | "training" | "service" | "other";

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

export default function DiscoverPage() {
  const { isLoaded, isSignedIn, getToken } = useSupabaseAuth();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [searchText, setSearchText] = useState("");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [exploreRegion, setExploreRegion] = useState("");
  const [governmentLevel, setGovernmentLevel] = useState("");
  const [province, setProvince] = useState("");
  const [audience, setAudience] = useState("");
  const [fundingType, setFundingType] = useState<BrowseFunding>("");
  const [sort, setSort] = useState<"deadline" | "recently_verified" | "title">("deadline");
  const [status, setStatus] = useState<BrowseStatus>("active");
  const [offset, setOffset] = useState(0);
  const [saveError, setSaveError] = useState<string | null>(null);

  const locationsQuery = useQuery({ queryKey: ["locations"], queryFn: fetchLocations });
  const locations = useMemo(() => locationsQuery.data ?? [], [locationsQuery.data]);
  const sortedLocations = useMemo(
    () => [...locations].sort((a, b) => locationLabel(a, locations).localeCompare(locationLabel(b, locations))),
    [locations]
  );

  const categoriesQuery = useQuery({
    queryKey: ["opportunities", "categories"],
    queryFn: fetchOpportunityCategories,
  });
  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchMe(token);
    },
  });
  const savedQuery = useQuery({
    queryKey: ["opportunities", "saved"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchSavedOpportunities(token);
    },
  });
  const listQuery = useQuery({
    queryKey: ["opportunities", "public", query, category, exploreRegion, governmentLevel, province, audience, fundingType, sort, status, offset],
    queryFn: () => fetchOpportunities({
      query,
      category,
      region_id: exploreRegion || undefined,
      government_level: (governmentLevel || undefined) as "federal" | "provincial" | "district" | undefined,
      province: province || undefined,
      audience: audience || undefined,
      funding_type: fundingType || undefined,
      sort,
      status,
      limit: PAGE_SIZE,
      offset,
    }),
  });

  const locationMutation = useMutation({
    mutationFn: async (locationId: string) => {
      const token = await getToken();
      if (!token) throw new Error("Sign in again to update your location.");
      await updateProfileLocation(token, locationId);
      return fetchMe(token);
    },
    onSuccess: (updated) => queryClient.setQueryData(["auth", "me"], updated),
  });
  const saveMutation = useMutation({
    mutationFn: async ({ opportunityId, saved }: { opportunityId: string; saved: boolean }) => {
      const token = await getToken();
      if (!token) throw new Error("Sign in to save this opportunity.");
      return setOpportunitySaved(token, opportunityId, saved);
    },
    onSuccess: () => {
      setSaveError(null);
      queryClient.invalidateQueries({ queryKey: ["opportunities", "saved"] });
    },
    onError: (error) => setSaveError(error instanceof Error ? error.message : "Unable to save this opportunity."),
  });

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(searchText.trim());
    setOffset(0);
  }

  function changeFilter(setter: (value: string) => void, value: string) {
    setter(value);
    setOffset(0);
  }

  const page = listQuery.data;
  const savedIds = new Set((savedQuery.data?.items ?? []).map((item) => item.id));
  const recommendedItems = useMemo(() => {
    const items = [...(page?.items ?? [])];
    const preferredId = meQuery.data?.location_id;
    if (!preferredId) return items;
    const byId = new Map(locations.map((item) => [item.id, item]));
    const relevant = (locationId: string) => {
      let current = byId.get(preferredId);
      let depth = 0;
      while (current && depth < 8) {
        if (current.id === locationId) return true;
        current = current.parent_id ? byId.get(current.parent_id) : undefined;
        depth += 1;
      }
      return false;
    };
    return items.sort((a, b) => {
      const score = (item: (typeof items)[number]) =>
        item.region_names.includes("Federal / Nationwide") || item.location_ids.some(relevant) ? 1 : 0;
      return score(b) - score(a);
    });
  }, [page?.items, meQuery.data?.location_id, locations]);

  return (
    <main className="container space-y-8 py-10 md:py-14">
      <section className="relative overflow-hidden rounded-[28px] bg-[#102a43] px-6 py-8 text-white md:px-10 md:py-10">
        <div className="relative z-10 max-w-3xl">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#8ce2d7]"><ShieldCheck className="h-4 w-4" />Verified public opportunities</div>
          <h1 className="m-0 text-3xl font-bold tracking-tight md:text-4xl">Find support that fits your next step.</h1>
          <p className="mb-0 mt-3 max-w-2xl text-sm leading-relaxed text-[#d9e8e5] md:text-base">
            Browse opportunities with published source details and review dates. Only verified listings appear here; availability can still change, so check the official source before applying.
          </p>
        </div>
        <div aria-hidden="true" className="pointer-events-none absolute -right-14 -top-24 h-72 w-72 rounded-full border-[36px] border-[#0f766e]/40" />
      </section>

      <section aria-label="Opportunity search and filters" className="space-y-5">
        <form onSubmit={submitSearch} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[#7b8794]" />
            <Input value={searchText} onChange={(event) => setSearchText(event.target.value)} placeholder="Search scholarships, health support, jobs…" aria-label="Search opportunities" className="h-12 rounded-full pl-11" />
          </div>
          <Button type="submit" size="lg">Search opportunities</Button>
        </form>

        <Card className="border-[#d9e8e5] shadow-sm">
          <CardContent className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4 lg:p-5">
            <div className="space-y-1.5">
              <label htmlFor="explore-region" className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#52606d]"><MapPin className="h-3.5 w-3.5 text-[#0f766e]" />Explore Region</label>
              <select id="explore-region" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={exploreRegion} onChange={(event) => { setExploreRegion(event.target.value); setOffset(0); }}>
                <option value="">All Pakistan</option>
                {sortedLocations.map((loc) => <option key={loc.id} value={loc.id}>{locationLabel(loc, locations)}</option>)}
              </select>
              <p className="m-0 text-[11px] text-[#7b8794]">Filters the listings you browse.</p>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="government-level" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Government level</label>
              <select id="government-level" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={governmentLevel} onChange={(event) => changeFilter(setGovernmentLevel, event.target.value)}>
                <option value="">Federal and provincial</option><option value="federal">Federal</option><option value="provincial">Provincial</option><option value="district">District</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="province-filter" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Province / region</label>
              <select id="province-filter" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={province} onChange={(event) => changeFilter(setProvince, event.target.value)}>
                <option value="">All regions</option><option value="Punjab">Punjab</option><option value="Sindh">Sindh</option><option value="Khyber Pakhtunkhwa">Khyber Pakhtunkhwa</option><option value="Balochistan">Balochistan</option><option value="Islamabad Capital Territory">Islamabad Capital Territory</option><option value="Azad Jammu and Kashmir">Azad Jammu and Kashmir</option><option value="Gilgit-Baltistan">Gilgit-Baltistan</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="audience-filter" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Applicant type</label>
              <select id="audience-filter" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={audience} onChange={(event) => changeFilter(setAudience, event.target.value)}>
                <option value="">All applicants</option><option value="students">Students</option><option value="youth">Youth</option><option value="entrepreneurs">Entrepreneurs</option><option value="women">Women</option><option value="children">Children</option><option value="BISP">BISP families</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="funding-type" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Support type</label>
              <select id="funding-type" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={fundingType} onChange={(event) => { setFundingType(event.target.value as BrowseFunding); setOffset(0); }}>
                <option value="">All support</option><option value="scholarship">Scholarship</option><option value="loan">Loan</option><option value="grant">Grant / stipend</option><option value="subsidy">Subsidy</option><option value="training">Training</option><option value="service">Public service</option><option value="other">Other</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="my-location" className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#52606d]"><MapPin className="h-3.5 w-3.5 text-[#0f766e]" />My Location</label>
              {isSignedIn ? (
                <select id="my-location" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={meQuery.data?.location_id ?? ""} disabled={locationsQuery.isLoading || locationMutation.isPending} onChange={(event) => { if (event.target.value) locationMutation.mutate(event.target.value); }}>
                  <option value="">{meQuery.isLoading ? "Loading saved location…" : "Choose your location"}</option>
                  {sortedLocations.map((loc) => <option key={loc.id} value={loc.id}>{locationLabel(loc, locations)}</option>)}
                </select>
              ) : (
                <Button asChild size="sm" variant="secondary" className="h-10 w-full"><Link href="/login?next=/discover">Sign in to set your location</Link></Button>
              )}
              <p className="m-0 text-[11px] text-[#7b8794]">Saved to your profile; it does not change Explore Region.</p>
              {locationMutation.isError && <p role="alert" className="m-0 text-xs text-red-700">{(locationMutation.error as Error).message}</p>}
              {locationMutation.isSuccess && <p className="m-0 text-xs text-emerald-700">My Location saved.</p>}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="category-filter" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Category</label>
              <select id="category-filter" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={category} onChange={(event) => changeFilter(setCategory, event.target.value)}>
                <option value="">All categories</option>
                {(categoriesQuery.data ?? []).map((item) => <option key={item.id} value={item.slug}>{item.name}</option>)}
              </select>
              {categoriesQuery.isError && <p role="alert" className="m-0 text-xs text-red-700">Categories could not be loaded.</p>}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="status-filter" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Application status</label>
              <select id="status-filter" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={status} onChange={(event) => { setStatus(event.target.value as BrowseStatus); setOffset(0); }}>
                <option value="active">Open now</option>
                <option value="closing_soon">Closing within 7 days</option>
                <option value="ongoing">Ongoing registration</option>
                <option value="upcoming">Upcoming</option>
                <option value="paused">Temporarily paused</option>
                <option value="closed">Closed</option>
                <option value="expired">Expired</option>
                <option value="unknown">Status unconfirmed</option>
                <option value="all">Any status</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="sort-opportunities" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Sort results</label>
              <select id="sort-opportunities" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm text-[#102a43]" value={sort} onChange={(event) => { setSort(event.target.value as typeof sort); setOffset(0); }}>
                <option value="deadline">Soonest deadline</option><option value="recently_verified">Recently verified</option><option value="title">Scheme name</option>
              </select>
            </div>
          </CardContent>
        </Card>
        <p className="m-0 text-xs text-[#52606d]">My Location stores your preferred area and prioritises relevant listings. It never removes other schemes. Explore Region filters results, and federal opportunities remain visible for the selected province.</p>
      </section>

      {saveError && <Alert variant="destructive">{saveError}</Alert>}
      {savedQuery.isError && isSignedIn && <Alert variant="warning">Saved opportunities are temporarily unavailable.</Alert>}

      <section>
        <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="eyebrow">Public directory</div>
            <h2 className="mb-0 mt-1 text-2xl font-bold text-[#102a43]">Opportunities for you</h2>
          </div>
          {page && <p className="m-0 text-sm text-[#52606d]">{page.total} verified {page.total === 1 ? "listing" : "listings"}</p>}
        </div>

        {listQuery.isLoading ? (
          <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#d9e8e5] bg-white p-12 text-sm text-[#52606d]"><Loader2 className="h-4 w-4 animate-spin text-[#0f766e]" />Loading verified opportunities…</div>
        ) : listQuery.isError ? (
          <Alert variant="destructive">Could not load opportunities: {(listQuery.error as Error).message}</Alert>
        ) : (page?.items.length ?? 0) === 0 ? (
          <Card className="border-dashed bg-white/80">
            <CardHeader className="items-center text-center">
              <div className="mb-2 flex h-12 w-12 items-center justify-center rounded-full bg-[#e7f5f3] text-[#0f766e]"><Search className="h-5 w-5" /></div>
              <CardTitle>No verified opportunities match these filters</CardTitle>
              <CardDescription>Try another category or region. We only show listings with reviewed source information.</CardDescription>
            </CardHeader>
            <CardContent className="flex justify-center pb-6"><Button type="button" variant="secondary" onClick={() => { setQuery(""); setSearchText(""); setCategory(""); setExploreRegion(""); setGovernmentLevel(""); setProvince(""); setAudience(""); setFundingType(""); setSort("deadline"); setStatus("active"); setOffset(0); }}>Clear filters</Button></CardContent>
          </Card>
        ) : (
          <>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {recommendedItems.map((opportunity) => (
                <OpportunityCard
                  key={opportunity.id}
                  opportunity={opportunity}
                  isSaved={savedIds.has(opportunity.id)}
                  showSave
                  savePending={saveMutation.isPending && saveMutation.variables?.opportunityId === opportunity.id}
                  onToggleSave={(item) => {
                    if (!isSignedIn) {
                      router.push("/login?next=/discover");
                      return;
                    }
                    saveMutation.mutate({ opportunityId: item.id, saved: !savedIds.has(item.id) });
                  }}
                />
              ))}
            </div>
            <div className="mt-6 flex items-center justify-between gap-3">
              <Button type="button" variant="secondary" disabled={offset === 0 || listQuery.isFetching} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}><ArrowLeft className="h-4 w-4" />Previous</Button>
              <span className="text-sm text-[#52606d]">Showing {offset + 1}–{Math.min(offset + (page?.items.length ?? 0), page?.total ?? 0)} of {page?.total ?? 0}</span>
              <Button type="button" variant="secondary" disabled={!page || offset + page.items.length >= page.total || listQuery.isFetching} onClick={() => setOffset(offset + PAGE_SIZE)}>Next<ArrowRight className="h-4 w-4" /></Button>
            </div>
          </>
        )}
      </section>

      <div className="rounded-2xl border border-[#d9e8e5] bg-[#f1faf8] p-5 text-sm text-[#52606d]">
        <p className="m-0"><strong className="text-[#102a43]">Check the source before you apply.</strong> Verification means Dastak reviewed an official source; it does not guarantee that applications are still open. Deadline and status fields appear only when recorded.</p>
      </div>
    </main>
  );
}
