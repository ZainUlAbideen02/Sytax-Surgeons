"use client";

import { useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, Plus, Search, ShieldCheck, X } from "lucide-react";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { fetchLocations, fetchMe, type LocationRead } from "@/lib/api";
import {
  createAdminCategory,
  createOpportunity,
  fetchAdminCategories,
  fetchAdminOpportunities,
  searchAdminSources,
  updateOpportunity,
  updateAdminCategory,
  verifyOpportunity,
  type Opportunity,
  type OpportunityInput,
  type OpportunitySourceType,
  type OpportunityStatus,
  type ResearchCandidate,
  type VerificationDecision,
  type VerificationStatus,
} from "@/lib/opportunities-api";

interface SourceDraft {
  url: string;
  title: string;
  source_type: OpportunitySourceType;
  notes: string;
}

interface OpportunityDraft {
  category_id: string;
  government_level: "federal" | "provincial" | "district";
  province: string;
  funding_type: NonNullable<Opportunity["funding_type"]>;
  amount_or_benefit: string;
  short_description: string;
  eligible_regions: string;
  target_audience: string;
  keywords: string;
  application_method: NonNullable<Opportunity["application_method"]>;
  application_steps: string;
  information_url: string;
  title: string;
  organization: string;
  description: string;
  benefits: string;
  eligibility: string;
  required_documents: string;
  application_procedure: string;
  application_url: string;
  publication_date: string;
  opening_date: string;
  deadline: string;
  status: OpportunityStatus;
  location_ids: string[];
  sources: SourceDraft[];
}

const blankDraft = (): OpportunityDraft => ({
  category_id: "",
  government_level: "federal",
  province: "",
  funding_type: "other",
  amount_or_benefit: "",
  short_description: "",
  eligible_regions: "",
  target_audience: "",
  keywords: "",
  application_method: "unknown",
  application_steps: "",
  information_url: "",
  title: "",
  organization: "",
  description: "",
  benefits: "",
  eligibility: "",
  required_documents: "",
  application_procedure: "",
  application_url: "",
  publication_date: "",
  opening_date: "",
  deadline: "",
  status: "unknown",
  location_ids: [],
  sources: [{ url: "", title: "", source_type: "secondary", notes: "" }],
});

function toDraft(item: Opportunity): OpportunityDraft {
  return {
    category_id: item.category.id,
    government_level: item.government_level ?? "federal",
    province: item.province ?? "",
    funding_type: item.funding_type ?? "other",
    amount_or_benefit: item.amount_or_benefit ?? "",
    short_description: item.short_description ?? "",
    eligible_regions: (item.eligible_regions ?? []).join("\n"),
    target_audience: (item.target_audience ?? []).join("\n"),
    keywords: (item.keywords ?? []).join("\n"),
    application_method: item.application_method ?? "unknown",
    application_steps: (item.application_steps ?? []).join("\n"),
    information_url: item.information_url ?? "",
    title: item.title,
    organization: item.organization ?? "",
    description: item.description,
    benefits: item.benefits.join("\n"),
    eligibility: item.eligibility.join("\n"),
    required_documents: item.required_documents.join("\n"),
    application_procedure: item.application_procedure ?? "",
    application_url: item.application_url ?? "",
    publication_date: item.publication_date ?? "",
    opening_date: item.opening_date ?? "",
    deadline: item.deadline ?? "",
    status: item.status,
    location_ids: item.location_ids,
    sources: item.sources.length
      ? item.sources.map((source) => ({
          url: source.url,
          title: source.title ?? "",
          source_type: source.source_type,
          notes: source.notes ?? "",
        }))
      : [{ url: "", title: "", source_type: "secondary", notes: "" }],
  };
}

function toPayload(draft: OpportunityDraft): OpportunityInput {
  const lines = (value: string) => value.split("\n").map((part) => part.trim()).filter(Boolean);
  return {
    category_id: draft.category_id,
    government_level: draft.government_level,
    province: draft.province.trim() || null,
    funding_type: draft.funding_type,
    amount_or_benefit: draft.amount_or_benefit.trim() || null,
    short_description: draft.short_description.trim() || null,
    eligible_regions: lines(draft.eligible_regions),
    target_audience: lines(draft.target_audience),
    keywords: lines(draft.keywords),
    application_method: draft.application_method,
    application_steps: lines(draft.application_steps),
    information_url: draft.information_url.trim() || null,
    title: draft.title.trim(),
    organization: draft.organization.trim() || null,
    description: draft.description.trim(),
    benefits: lines(draft.benefits),
    eligibility: lines(draft.eligibility),
    required_documents: lines(draft.required_documents),
    application_procedure: draft.application_procedure.trim() || null,
    application_url: draft.application_url.trim() || null,
    publication_date: draft.publication_date || null,
    opening_date: draft.opening_date || null,
    deadline: draft.deadline || null,
    status: draft.status,
    location_ids: draft.location_ids,
    sources: draft.sources
      .filter((source) => source.url.trim())
      .map((source) => ({
        url: source.url.trim(),
        title: source.title.trim() || null,
        source_type: source.source_type,
        is_official: source.source_type === "official",
        notes: source.notes.trim() || null,
      })),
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

export default function AdminOpportunitiesPage() {
  const { isLoaded, isSignedIn, getToken } = useSupabaseAuth();
  const queryClient = useQueryClient();
  const [queryText, setQueryText] = useState("");
  const [query, setQuery] = useState("");
  const [verificationFilter, setVerificationFilter] = useState<VerificationStatus | "all">("unverified");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<"create" | "edit">("create");
  const [draft, setDraft] = useState<OpportunityDraft>(blankDraft);
  const [decision, setDecision] = useState<VerificationDecision>("verified");
  const [decisionNotes, setDecisionNotes] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [researchQuery, setResearchQuery] = useState("");
  const [categoryName, setCategoryName] = useState("");
  const [categorySlug, setCategorySlug] = useState("");
  const [categoryDescription, setCategoryDescription] = useState("");
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const [editCategoryName, setEditCategoryName] = useState("");
  const [editCategorySlug, setEditCategorySlug] = useState("");
  const [editCategoryDescription, setEditCategoryDescription] = useState("");
  const [editCategorySortOrder, setEditCategorySortOrder] = useState("0");
  const [editCategoryActive, setEditCategoryActive] = useState(true);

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
  const categoriesQuery = useQuery({
    queryKey: ["opportunities", "admin-categories"],
    enabled: Boolean(isAdmin),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchAdminCategories(token);
    },
  });
  const categories = (categoriesQuery.data ?? []).filter((category) => category.is_active !== false);
  const locationsQuery = useQuery({ queryKey: ["locations"], queryFn: fetchLocations, enabled: Boolean(isAdmin) });
  const locations = useMemo(() => [...(locationsQuery.data ?? [])].sort((a, b) => locationLabel(a, locationsQuery.data ?? []).localeCompare(locationLabel(b, locationsQuery.data ?? []))), [locationsQuery.data]);
  const opportunitiesQuery = useQuery({
    queryKey: ["opportunities", "admin", query, verificationFilter],
    enabled: Boolean(isAdmin),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return fetchAdminOpportunities(token, { query, verification_status: verificationFilter, limit: 50 });
    },
  });
  const selected = opportunitiesQuery.data?.items.find((item) => item.id === selectedId) ?? null;

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!draft.category_id) throw new Error("Choose an active category before saving.");
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      const payload = toPayload(draft);
      return mode === "edit" && selectedId
        ? updateOpportunity(token, selectedId, payload)
        : createOpportunity(token, payload);
    },
    onSuccess: (item) => {
      setFormError(null);
      setSelectedId(item.id);
      setMode("edit");
      setDraft(toDraft(item));
      queryClient.invalidateQueries({ queryKey: ["opportunities", "admin"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities", "public"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities", "detail", item.id] });
    },
    onError: (error) => setFormError(error instanceof Error ? error.message : "Unable to save this opportunity."),
  });

  const verificationMutation = useMutation({
    mutationFn: async () => {
      if (!selectedId) throw new Error("Choose an opportunity to review.");
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return verifyOpportunity(token, selectedId, { verification_status: decision, notes: decisionNotes.trim() || null });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["opportunities", "admin"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities", "public"] });
      if (selectedId) queryClient.invalidateQueries({ queryKey: ["opportunities", "detail", selectedId] });
    },
  });

  const researchMutation = useMutation({
    mutationFn: async (manualQuery: string) => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return searchAdminSources(token, manualQuery);
    },
  });

  const createCategoryMutation = useMutation({
    mutationFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return createAdminCategory(token, {
        name: categoryName.trim(),
        slug: categorySlug.trim().toLowerCase(),
        description: categoryDescription.trim() || null,
        sort_order: (categoriesQuery.data?.length ?? 0) * 10,
        is_active: true,
      });
    },
    onSuccess: () => {
      setCategoryName("");
      setCategorySlug("");
      setCategoryDescription("");
      queryClient.invalidateQueries({ queryKey: ["opportunities", "admin-categories"] });
    },
  });

  const updateCategoryMutation = useMutation({
    mutationFn: async () => {
      if (!selectedCategoryId) throw new Error("Choose a category to edit.");
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Sign in again.");
      return updateAdminCategory(token, selectedCategoryId, {
        name: editCategoryName.trim(),
        slug: editCategorySlug.trim().toLowerCase(),
        description: editCategoryDescription.trim() || null,
        sort_order: Number(editCategorySortOrder),
        is_active: editCategoryActive,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["opportunities", "admin-categories"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities", "categories"] });
    },
  });

  function selectCategory(categoryId: string) {
    updateCategoryMutation.reset();
    setSelectedCategoryId(categoryId);
    const category = categoriesQuery.data?.find((item) => item.id === categoryId);
    if (!category) return;
    setEditCategoryName(category.name);
    setEditCategorySlug(category.slug);
    setEditCategoryDescription(category.description ?? "");
    setEditCategorySortOrder(String(category.sort_order));
    setEditCategoryActive(category.is_active !== false);
  }

  function selectOpportunity(item: Opportunity) {
    setSelectedId(item.id);
    setMode("edit");
    setDraft(toDraft(item));
    setDecisionNotes("");
    setFormError(null);
  }

  function startNew() {
    setSelectedId(null);
    setMode("create");
    setDraft(blankDraft());
    setDecisionNotes("");
    setFormError(null);
    saveMutation.reset();
    verificationMutation.reset();
  }

  function updateDraft<K extends keyof OpportunityDraft>(key: K, value: OpportunityDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  function updateSource(index: number, patch: Partial<SourceDraft>) {
    setDraft((current) => ({
      ...current,
      sources: current.sources.map((source, sourceIndex) => sourceIndex === index ? { ...source, ...patch } : source),
    }));
  }

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(queryText.trim());
  }

  function submitResearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (researchQuery.trim()) researchMutation.mutate(researchQuery.trim());
  }

  function applyResearchCandidate(candidate: ResearchCandidate) {
    setSelectedId(null);
    setMode("create");
    setDraft({
      ...blankDraft(),
      title: candidate.title,
      description: candidate.content,
      sources: [{ url: candidate.url, title: candidate.title, source_type: "secondary", notes: "Research candidate. Review this source manually before deciding its classification." }],
    });
    setFormError(null);
  }

  if (!isLoaded) return <main className="container py-16 text-sm text-[#52606d]">Checking your session…</main>;
  if (!isSignedIn) {
    return <main className="container py-16"><Card className="mx-auto max-w-lg"><CardHeader><CardTitle>Admin sign in required</CardTitle><CardDescription>Opportunity review tools are restricted to authorized Dastak administrators.</CardDescription></CardHeader><CardContent><Button asChild><Link href="/login?next=/admin/opportunities">Sign in</Link></Button></CardContent></Card></main>;
  }
  if (meQuery.isLoading) return <main className="container py-16 text-sm text-[#52606d]">Loading your administrator profile…</main>;
  if (meQuery.isError) return <main className="container py-16"><Alert variant="destructive">Unable to confirm your access: {(meQuery.error as Error).message}</Alert></main>;
  if (!isAdmin) return <main className="container py-16"><Card className="mx-auto max-w-lg"><CardHeader><CardTitle>Administrator access required</CardTitle><CardDescription>Your account does not have an opportunity administration role.</CardDescription></CardHeader><CardContent><Button asChild variant="secondary"><Link href="/dashboard">Return to dashboard</Link></Button></CardContent></Card></main>;

  const listingError = opportunitiesQuery.error as Error | null;
  const activeCategories = categories;

  return (
    <main className="container space-y-7 py-9 md:py-12">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div><div className="eyebrow">Administration · Opportunity verification</div><h1 className="mb-0 mt-2 text-3xl font-bold text-[#102a43] md:text-4xl">Review public opportunities</h1><p className="mb-0 mt-2 max-w-3xl text-sm leading-relaxed text-[#52606d]">Create and maintain listings with source records. New or edited listings stay unverified until an administrator records a review decision.</p></div>
        <div className="flex flex-wrap gap-2"><Button asChild type="button" variant="secondary"><Link href="/admin/research-sources">Research sources</Link></Button><Button type="button" onClick={startNew}><Plus className="h-4 w-4" />New opportunity</Button></div>
      </header>

      <section className="grid gap-6 xl:grid-cols-[320px_minmax(0,1fr)]">
        <aside className="space-y-5">
          <Card>
            <CardHeader className="pb-3"><CardTitle className="text-base">Review queue</CardTitle><CardDescription>Unverified records are selected first.</CardDescription></CardHeader>
            <CardContent className="space-y-3">
              <form onSubmit={submitSearch} className="flex gap-2"><Input value={queryText} onChange={(event) => setQueryText(event.target.value)} placeholder="Search opportunities" aria-label="Search admin opportunities" /><Button size="icon" type="submit" variant="secondary" aria-label="Search"><Search className="h-4 w-4" /></Button></form>
              <select aria-label="Verification status" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={verificationFilter} onChange={(event) => setVerificationFilter(event.target.value as VerificationStatus | "all")}>
                <option value="unverified">Unverified</option><option value="needs_review">Needs review</option><option value="conflicting">Conflicting information</option><option value="verified">Verified</option><option value="rejected">Rejected</option><option value="all">All statuses</option>
              </select>
              {opportunitiesQuery.isLoading ? <p className="text-xs text-[#52606d]">Loading queue…</p> : listingError ? <Alert variant="destructive">{listingError.message}</Alert> : (opportunitiesQuery.data?.items.length ?? 0) === 0 ? <p className="rounded-xl border border-dashed border-[#d9e8e5] p-4 text-xs text-[#52606d]">No opportunities in this queue.</p> : (
                <div className="max-h-[560px] space-y-2 overflow-y-auto pr-1">
                  {opportunitiesQuery.data?.items.map((item) => (
                    <button key={item.id} type="button" onClick={() => selectOpportunity(item)} className={`w-full rounded-xl border p-3 text-left transition-colors ${selectedId === item.id ? "border-[#0f766e] bg-[#e7f5f3]" : "border-[#d9e8e5] bg-white hover:bg-[#f8f6f1]"}`}>
                      <div className="mb-1 flex flex-wrap items-center gap-1.5"><Badge variant={item.verification_status === "verified" ? "success" : item.verification_status === "rejected" ? "destructive" : "warning"}>{item.verification_status.replace("_", " ")}</Badge>{item.source_review_pending && <Badge variant="destructive">Source changed · review</Badge>}<span className="text-[11px] text-[#7b8794]">{item.category.name}</span></div>
                      <span className="block text-sm font-semibold leading-snug text-[#102a43]">{item.title}</span>
                      <span className="mt-1 block text-xs text-[#52606d]">Updated {new Intl.DateTimeFormat("en-PK", { dateStyle: "medium" }).format(new Date(item.updated_at))}</span>
                    </button>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3"><CardTitle className="text-base">Manage categories</CardTitle><CardDescription>Edit database categories and create new ones.</CardDescription></CardHeader>
            <CardContent className="space-y-5">
              <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); updateCategoryMutation.mutate(); }}>
                <label htmlFor="category-to-edit" className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">Select category</label>
                <select id="category-to-edit" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={selectedCategoryId} onChange={(event) => selectCategory(event.target.value)}>
                  <option value="">Choose a category</option>
                  {(categoriesQuery.data ?? []).map((category) => <option key={category.id} value={category.id}>{category.name}{category.is_active === false ? " (inactive)" : ""}</option>)}
                </select>
                {selectedCategoryId && <>
                  <Input value={editCategoryName} onChange={(event) => setEditCategoryName(event.target.value)} placeholder="Category name" aria-label="Edit category name" required minLength={2} maxLength={120} />
                  <Input value={editCategorySlug} onChange={(event) => setEditCategorySlug(event.target.value)} placeholder="url-slug" aria-label="Edit category slug" required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" maxLength={80} />
                  <Input value={editCategoryDescription} onChange={(event) => setEditCategoryDescription(event.target.value)} placeholder="Short description (optional)" aria-label="Edit category description" maxLength={500} />
                  <div className="space-y-1"><label htmlFor="category-sort-order" className="text-xs font-semibold text-[#52606d]">Sort order</label><Input id="category-sort-order" type="number" value={editCategorySortOrder} onChange={(event) => setEditCategorySortOrder(event.target.value)} min={0} max={10000} required /></div>
                  <label className="flex items-center gap-2 text-sm text-[#334e68]"><input type="checkbox" checked={editCategoryActive} onChange={(event) => setEditCategoryActive(event.target.checked)} />Category is active</label>
                  {updateCategoryMutation.isError && <Alert variant="destructive">{(updateCategoryMutation.error as Error).message}</Alert>}
                  {updateCategoryMutation.isSuccess && <Alert variant="success">Category updated.</Alert>}
                  <Button type="submit" size="sm" className="w-full" disabled={updateCategoryMutation.isPending}>{updateCategoryMutation.isPending ? "Saving…" : "Save category changes"}</Button>
                </>}
                {categoriesQuery.isError && <Alert variant="destructive">Unable to load categories: {(categoriesQuery.error as Error).message}</Alert>}
              </form>

              <div className="border-t border-[#d9e8e5] pt-4">
                <h3 className="mb-3 mt-0 text-sm font-semibold text-[#102a43]">Add a category</h3>
                <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); createCategoryMutation.mutate(); }}>
                  <Input value={categoryName} onChange={(event) => setCategoryName(event.target.value)} placeholder="Category name" aria-label="New category name" required minLength={2} maxLength={120} />
                  <Input value={categorySlug} onChange={(event) => setCategorySlug(event.target.value)} placeholder="url-slug" aria-label="New category URL slug" required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" maxLength={80} />
                  <Input value={categoryDescription} onChange={(event) => setCategoryDescription(event.target.value)} placeholder="Short description (optional)" aria-label="New category description" maxLength={500} />
                  {createCategoryMutation.isError && <Alert variant="destructive">{(createCategoryMutation.error as Error).message}</Alert>}
                  {createCategoryMutation.isSuccess && <Alert variant="success">Category added.</Alert>}
                  <Button type="submit" size="sm" className="w-full" disabled={createCategoryMutation.isPending}>{createCategoryMutation.isPending ? "Adding…" : "Add category"}</Button>
                </form>
              </div>
            </CardContent>
          </Card>
        </aside>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div><div className="eyebrow">{mode === "create" ? "New record" : "Opportunity record"}</div><CardTitle className="mt-1">{mode === "create" ? "Create an opportunity" : selected?.title ?? "Edit opportunity"}</CardTitle><CardDescription className="mt-1">{mode === "create" ? "New listings are saved as unverified." : `Current verification status: ${selected?.verification_status ?? "loading"}`}</CardDescription></div>
                {mode === "edit" && <Button type="button" size="sm" variant="ghost" onClick={startNew}><Plus className="h-4 w-4" />New record</Button>}
              </div>
            </CardHeader>
            <CardContent>
              {mode === "edit" && !selected ? <p className="text-sm text-[#52606d]">Choose an opportunity from the review queue.</p> : (
                <form className="space-y-5" onSubmit={(event) => { event.preventDefault(); saveMutation.mutate(); }}>
                  {selected?.verification_status === "verified" && mode === "edit" && <Alert variant="warning">Editing this verified listing will move it to “needs review” until it is verified again.</Alert>}
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-1.5"><label htmlFor="op-category" className="text-sm font-semibold">Category</label><select id="op-category" required className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.category_id} onChange={(event) => updateDraft("category_id", event.target.value)}><option value="">Choose category</option>{activeCategories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select>{categoriesQuery.isError && <p role="alert" className="text-xs text-red-700">{(categoriesQuery.error as Error).message}</p>}</div>
                    <div className="space-y-1.5"><label htmlFor="op-status" className="text-sm font-semibold">Application status</label><select id="op-status" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.status} onChange={(event) => updateDraft("status", event.target.value as OpportunityStatus)}><option value="unknown">Unknown / not confirmed</option><option value="active">Open (source confirms)</option><option value="ongoing">Ongoing registration</option><option value="upcoming">Upcoming</option><option value="paused">Temporarily paused</option><option value="closed">Closed</option><option value="expired">Expired</option></select></div>
                  </div>
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-1.5"><label htmlFor="op-title" className="text-sm font-semibold">Title</label><Input id="op-title" required minLength={2} maxLength={250} value={draft.title} onChange={(event) => updateDraft("title", event.target.value)} /></div>
                    <div className="space-y-1.5"><label htmlFor="op-organization" className="text-sm font-semibold">Organization / provider</label><Input id="op-organization" maxLength={250} value={draft.organization} onChange={(event) => updateDraft("organization", event.target.value)} placeholder="Department or organization, if confirmed" /></div>
                  </div>
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-1.5"><label htmlFor="op-level" className="text-sm font-semibold">Government level</label><select id="op-level" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.government_level} onChange={(event) => updateDraft("government_level", event.target.value as OpportunityDraft["government_level"])}><option value="federal">Federal</option><option value="provincial">Provincial</option><option value="district">District</option></select></div>
                    <div className="space-y-1.5"><label htmlFor="op-province" className="text-sm font-semibold">Province / territory (if applicable)</label><Input id="op-province" maxLength={80} value={draft.province} onChange={(event) => updateDraft("province", event.target.value)} placeholder="e.g. Sindh" /></div>
                    <div className="space-y-1.5"><label htmlFor="op-funding-type" className="text-sm font-semibold">Support type</label><select id="op-funding-type" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.funding_type} onChange={(event) => updateDraft("funding_type", event.target.value as OpportunityDraft["funding_type"])}><option value="other">Other</option><option value="grant">Grant / stipend</option><option value="scholarship">Scholarship</option><option value="loan">Loan</option><option value="subsidy">Subsidy</option><option value="training">Training</option><option value="service">Service</option></select></div>
                    <div className="space-y-1.5"><label htmlFor="op-amount" className="text-sm font-semibold">Amount or benefit label</label><Input id="op-amount" maxLength={2000} value={draft.amount_or_benefit} onChange={(event) => updateDraft("amount_or_benefit", event.target.value)} placeholder="Use only source-confirmed amounts/benefits" /></div>
                  </div>
                  <div className="space-y-1.5"><label htmlFor="op-short-description" className="text-sm font-semibold">Short description</label><Input id="op-short-description" maxLength={600} value={draft.short_description} onChange={(event) => updateDraft("short_description", event.target.value)} /></div>
                  <div className="space-y-1.5"><label htmlFor="op-description" className="text-sm font-semibold">Description</label><Textarea id="op-description" required maxLength={20000} value={draft.description} onChange={(event) => updateDraft("description", event.target.value)} className="min-h-28" /></div>
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-1.5"><label htmlFor="op-regions" className="text-sm font-semibold">Eligible regions <span className="font-normal text-[#7b8794]">(one per line)</span></label><Textarea id="op-regions" value={draft.eligible_regions} onChange={(event) => updateDraft("eligible_regions", event.target.value)} /></div>
                    <div className="space-y-1.5"><label htmlFor="op-audience" className="text-sm font-semibold">Applicant types <span className="font-normal text-[#7b8794]">(one per line)</span></label><Textarea id="op-audience" value={draft.target_audience} onChange={(event) => updateDraft("target_audience", event.target.value)} /></div>
                    <div className="space-y-1.5 md:col-span-2"><label htmlFor="op-keywords" className="text-sm font-semibold">Search keywords <span className="font-normal text-[#7b8794]">(one per line)</span></label><Textarea id="op-keywords" value={draft.keywords} onChange={(event) => updateDraft("keywords", event.target.value)} /></div>
                  </div>
                  <div className="grid gap-4 md:grid-cols-3">
                    <div className="space-y-1.5"><label htmlFor="op-benefits" className="text-sm font-semibold">Benefits <span className="font-normal text-[#7b8794]">(one per line)</span></label><Textarea id="op-benefits" value={draft.benefits} onChange={(event) => updateDraft("benefits", event.target.value)} /></div>
                    <div className="space-y-1.5"><label htmlFor="op-eligibility" className="text-sm font-semibold">Eligibility <span className="font-normal text-[#7b8794]">(one per line)</span></label><Textarea id="op-eligibility" value={draft.eligibility} onChange={(event) => updateDraft("eligibility", event.target.value)} /></div>
                    <div className="space-y-1.5"><label htmlFor="op-documents" className="text-sm font-semibold">Required documents <span className="font-normal text-[#7b8794]">(one per line)</span></label><Textarea id="op-documents" value={draft.required_documents} onChange={(event) => updateDraft("required_documents", event.target.value)} /></div>
                  </div>
                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-4">
                      <div className="space-y-1.5"><label htmlFor="op-procedure" className="text-sm font-semibold">Application procedure</label><Textarea id="op-procedure" value={draft.application_procedure} onChange={(event) => updateDraft("application_procedure", event.target.value)} /></div>
                      <div className="grid gap-4 md:grid-cols-2">
                        <div className="space-y-1.5"><label htmlFor="op-method" className="text-sm font-semibold">Application method</label><select id="op-method" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={draft.application_method} onChange={(event) => updateDraft("application_method", event.target.value as OpportunityDraft["application_method"])}><option value="unknown">Unknown</option><option value="online">Online</option><option value="in_person">In person</option><option value="institution">Through institution</option><option value="online_and_in_person">Online and in person</option><option value="ongoing_registration">Ongoing registration</option></select></div>
                        <div className="space-y-1.5"><label htmlFor="op-information-url" className="text-sm font-semibold">Official information URL</label><Input id="op-information-url" type="url" value={draft.information_url} onChange={(event) => updateDraft("information_url", event.target.value)} placeholder="https://official.gov.pk/programme" /></div>
                        <div className="space-y-1.5 md:col-span-2"><label htmlFor="op-steps" className="text-sm font-semibold">Application steps <span className="font-normal text-[#7b8794]">(one confirmed step per line)</span></label><Textarea id="op-steps" value={draft.application_steps} onChange={(event) => updateDraft("application_steps", event.target.value)} /></div>
                      </div>
                      <div className="space-y-1.5"><label htmlFor="op-application-url" className="text-sm font-semibold">Application URL <span className="font-normal text-[#7b8794]">(HTTPS only)</span></label><Input id="op-application-url" type="url" pattern="https://.*" title="Use an HTTPS application URL." value={draft.application_url} onChange={(event) => updateDraft("application_url", event.target.value)} placeholder="https://department.gov.pk/apply" /></div>
                    </div>
                    <div className="space-y-4">
                      <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-1.5"><label htmlFor="op-publication-date" className="text-sm font-semibold">Publication date</label><Input id="op-publication-date" type="date" value={draft.publication_date} onChange={(event) => updateDraft("publication_date", event.target.value)} /></div>
                        <div className="space-y-1.5"><label htmlFor="op-opening-date" className="text-sm font-semibold">Opening date</label><Input id="op-opening-date" type="date" value={draft.opening_date} onChange={(event) => updateDraft("opening_date", event.target.value)} /></div>
                        <div className="space-y-1.5 sm:col-span-2"><label htmlFor="op-deadline" className="text-sm font-semibold">Closing date / deadline</label><Input id="op-deadline" type="date" value={draft.deadline} onChange={(event) => updateDraft("deadline", event.target.value)} /></div>
                      </div>
                      <fieldset className="space-y-2"><legend className="text-sm font-semibold">Coverage regions</legend><p className="m-0 text-xs text-[#7b8794]">Select the coverage area(s), including federal if applicable. Unselected opportunities won’t match a regional browse filter.</p><div className="max-h-36 space-y-1 overflow-y-auto rounded-xl border border-[#d9e8e5] p-2">{locations.map((location) => <label key={location.id} className="flex items-start gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-[#f8f6f1]"><input type="checkbox" checked={draft.location_ids.includes(location.id)} onChange={(event) => updateDraft("location_ids", event.target.checked ? [...draft.location_ids, location.id] : draft.location_ids.filter((id) => id !== location.id))} /><span>{locationLabel(location, locations)}</span></label>)}</div></fieldset>
                    </div>
                  </div>

                  <fieldset className="space-y-3 rounded-2xl border border-[#d9e8e5] p-4">
                    <legend className="text-sm font-bold">Source records</legend>
                    <div className="flex items-start justify-between gap-3"><p className="m-0 text-xs text-[#52606d]">An official source is required before marking an opportunity verified. Confirm the source yourself.</p><Button type="button" size="sm" variant="secondary" onClick={() => updateDraft("sources", [...draft.sources, { url: "", title: "", source_type: "secondary", notes: "" }])}><Plus className="h-3.5 w-3.5" />Add source</Button></div>
                    {draft.sources.map((source, index) => (
                      <div key={`source-${index}`} className="grid gap-3 rounded-xl bg-[#f8f6f1] p-3 md:grid-cols-[1fr_180px_auto]">
                        <div className="space-y-2"><Input type="url" placeholder="https://official-source.gov.pk/page" aria-label={`Source URL ${index + 1}`} value={source.url} onChange={(event) => updateSource(index, { url: event.target.value })} /><Input placeholder="Source title (optional)" aria-label={`Source title ${index + 1}`} value={source.title} onChange={(event) => updateSource(index, { title: event.target.value })} /><Input placeholder="Review notes (optional)" aria-label={`Source notes ${index + 1}`} value={source.notes} onChange={(event) => updateSource(index, { notes: event.target.value })} /></div>
                        <div className="space-y-1.5"><label className="text-xs font-semibold text-[#52606d]" htmlFor={`source-type-${index}`}>Classification</label><select id={`source-type-${index}`} className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={source.source_type} onChange={(event) => updateSource(index, { source_type: event.target.value as OpportunitySourceType })}><option value="secondary">Secondary</option><option value="institution">Institution</option><option value="official">Official (reviewed)</option></select></div>
                        <Button type="button" size="icon" variant="ghost" aria-label="Remove source" disabled={draft.sources.length <= 1} onClick={() => updateDraft("sources", draft.sources.filter((_, sourceIndex) => sourceIndex !== index))}><X className="h-4 w-4" /></Button>
                      </div>
                    ))}
                  </fieldset>

                  {formError && <Alert variant="destructive">{formError}</Alert>}
                  {saveMutation.isSuccess && <Alert variant="success">Record saved as {saveMutation.data.verification_status.replace("_", " ")}.</Alert>}
                  <Button type="submit" disabled={saveMutation.isPending || !activeCategories.length}>{saveMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}{mode === "create" ? "Create unverified record" : "Save changes"}</Button>
                </form>
              )}
            </CardContent>
          </Card>

          {mode === "edit" && selected && (
            <Card className="border-[#b9d6d1]">
              <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><ShieldCheck className="h-5 w-5 text-[#0f766e]" />Verification decision</CardTitle><CardDescription>Record the outcome of source review. The API requires at least one HTTPS source explicitly classified as official before a verified decision.</CardDescription></CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-2"><Badge variant={selected.verification_status === "verified" ? "success" : selected.verification_status === "rejected" ? "destructive" : "warning"}>Current: {selected.verification_status.replace("_", " ")}</Badge>{selected.last_verified_at && <span className="self-center text-xs text-[#52606d]">Last verified {new Intl.DateTimeFormat("en-PK", { dateStyle: "medium" }).format(new Date(selected.last_verified_at))}</span>}</div>
                <div className="grid gap-3 md:grid-cols-2"><div><label htmlFor="verification-decision" className="mb-1 block text-sm font-semibold">Decision</label><select id="verification-decision" className="h-10 w-full rounded-xl border border-[#b9d6d1] bg-white px-3 text-sm" value={decision} onChange={(event) => setDecision(event.target.value as VerificationDecision)}><option value="verified">Verified</option><option value="needs_review">Needs review</option><option value="conflicting">Conflicting information</option><option value="rejected">Rejected</option></select></div><div><label htmlFor="verification-notes" className="mb-1 block text-sm font-semibold">Review notes</label><Input id="verification-notes" value={decisionNotes} onChange={(event) => setDecisionNotes(event.target.value)} maxLength={5000} placeholder="What did you confirm or what needs follow-up?" /></div></div>
                {verificationMutation.isError && <Alert variant="destructive">{(verificationMutation.error as Error).message}</Alert>}
                {verificationMutation.isSuccess && <Alert variant="success"><Check className="mr-1 inline h-4 w-4" />Verification decision recorded.</Alert>}
                <Button type="button" onClick={() => verificationMutation.mutate()} disabled={verificationMutation.isPending}>{verificationMutation.isPending ? "Recording…" : "Record verification decision"}</Button>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader><CardTitle className="text-lg">Research candidates</CardTitle><CardDescription>Search public sources with a query you enter. Results remain unverified and are never published automatically.</CardDescription></CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={submitResearch} className="flex flex-col gap-2 sm:flex-row"><Input value={researchQuery} onChange={(event) => setResearchQuery(event.target.value)} maxLength={300} placeholder="Manual query, e.g. official Punjab scholarship notice" aria-label="Manual admin research query" required /><Button type="submit" disabled={researchMutation.isPending || !researchQuery.trim()}>{researchMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}Search</Button></form>
              {researchMutation.isError && <Alert variant="destructive">Research search failed: {(researchMutation.error as Error).message}</Alert>}
              {researchMutation.isSuccess && researchMutation.data.items.length === 0 && <p className="m-0 text-sm text-[#52606d]">No candidates were returned. Try a different query.</p>}
              {researchMutation.data?.items.map((candidate) => (
                <article key={candidate.candidate_id ?? candidate.url} className="rounded-xl border border-[#d9e8e5] p-4">
                  <div className="mb-2 flex flex-wrap gap-2"><Badge variant="warning">Unverified candidate</Badge>{candidate.official_domain_candidate && <Badge variant="outline">Possible official domain; confirm manually</Badge>}{candidate.potential_conflicts.length > 0 && <Badge variant="destructive">Conflicting candidates</Badge>}</div>
                  <h3 className="mb-1 mt-0 font-semibold text-[#102a43]">{candidate.title}</h3>
                  <a href={candidate.url} target="_blank" rel="noreferrer" className="break-all text-sm font-semibold text-[#0f766e] hover:underline">{candidate.domain}</a>
                  {candidate.content && <p className="mb-0 mt-2 line-clamp-3 text-sm text-[#52606d]">{candidate.content}</p>}
                  <Button type="button" size="sm" variant="secondary" className="mt-3" onClick={() => applyResearchCandidate(candidate)}>Use as unverified draft</Button>
                </article>
              ))}
            </CardContent>
          </Card>
        </div>
      </section>
    </main>
  );
}
