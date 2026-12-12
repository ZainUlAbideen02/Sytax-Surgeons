"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Bookmark, CalendarDays, ExternalLink, FileText, Loader2, MapPin, ShieldCheck } from "lucide-react";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchOpportunity, fetchSavedOpportunities, setOpportunitySaved } from "@/lib/opportunities-api";

function formatDate(value: string | null) {
  if (!value) return null;
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("en-PK", { day: "numeric", month: "long", year: "numeric" })
    .format(new Date(year, month - 1, day));
}

function formatTimestamp(value: string | null) {
  if (!value) return null;
  return new Intl.DateTimeFormat("en-PK", { dateStyle: "medium" }).format(new Date(value));
}

export default function OpportunityDetailPage() {
  const { opportunityId } = useParams<{ opportunityId: string }>();
  const { isLoaded, isSignedIn, getToken } = useSupabaseAuth();
  const queryClient = useQueryClient();
  const router = useRouter();
  const opportunityQuery = useQuery({
    queryKey: ["opportunities", "detail", opportunityId],
    enabled: Boolean(opportunityId),
    queryFn: () => fetchOpportunity(opportunityId),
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
  const saveMutation = useMutation({
    mutationFn: async (saved: boolean) => {
      const token = await getToken();
      if (!token) throw new Error("Sign in to save this opportunity.");
      return setOpportunitySaved(token, opportunityId, saved);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["opportunities", "saved"] }),
  });

  const opportunity = opportunityQuery.data;
  const saved = Boolean(savedQuery.data?.items.some((item) => item.id === opportunityId));

  if (opportunityQuery.isLoading) {
    return <main className="container py-16"><div className="flex items-center gap-2 text-sm text-[#52606d]"><Loader2 className="h-4 w-4 animate-spin text-[#0f766e]" />Loading opportunity…</div></main>;
  }
  if (opportunityQuery.isError || !opportunity) {
    return <main className="container space-y-5 py-16"><Alert variant="destructive">{(opportunityQuery.error as Error | null)?.message ?? "This verified opportunity could not be found."}</Alert><Button asChild variant="secondary"><Link href="/discover"><ArrowLeft className="h-4 w-4" />Back to Discover</Link></Button></main>;
  }

  const deadline = formatDate(opportunity.deadline);
  const statusLabel = opportunity.deadline_passed
    ? "Deadline passed · confirm current status at source"
    : opportunity.closing_soon
      ? "Closing soon · check the official source"
      : ({
    active: "Applications marked open",
    closed: "Applications marked closed",
    expired: "Marked expired",
    unknown: "Application status not confirmed",
    upcoming: "Upcoming",
    ongoing: "Ongoing registration · no fixed closing date",
    paused: "Temporarily paused",
      }[opportunity.status]);
  const savedError = saveMutation.error || savedQuery.error;

  return (
    <main className="container max-w-5xl space-y-7 py-9 md:py-12">
      <Button asChild variant="ghost" size="sm"><Link href="/discover"><ArrowLeft className="h-4 w-4" />Back to Discover</Link></Button>
      <section className="overflow-hidden rounded-[28px] bg-[#102a43] text-white">
        <div className="space-y-5 px-6 py-8 md:px-10 md:py-10">
          <div className="flex flex-wrap gap-2"><Badge variant="secondary">{opportunity.category.name}</Badge><Badge variant="success"><ShieldCheck className="mr-1 h-3.5 w-3.5" />Official source reviewed</Badge><Badge variant="outline">{opportunity.government_level === "federal" ? "Federal" : `${opportunity.province ?? "Provincial"} · provincial`}</Badge><Badge variant="secondary">{opportunity.funding_type === "loan" ? "Loan · repayable" : (opportunity.funding_type ?? "other").replaceAll("_", " ")}</Badge></div>
          <div className="flex flex-wrap items-start justify-between gap-5">
            <div className="max-w-3xl">
              <h1 className="m-0 text-3xl font-bold leading-tight tracking-tight md:text-4xl">{opportunity.title}</h1>
              {opportunity.organization && <p className="mb-0 mt-2 text-sm font-semibold text-[#8ce2d7]">Provided by {opportunity.organization}</p>}
              <p className="mb-0 mt-4 whitespace-pre-wrap text-base leading-relaxed text-[#d9e8e5]">{opportunity.description}</p>
            </div>
            <Button type="button" variant="secondary" disabled={saveMutation.isPending || !isLoaded} onClick={() => {
              if (!isSignedIn) {
                router.push(`/login?next=/discover/${opportunityId}`);
                return;
              }
              saveMutation.mutate(!saved);
            }}>
              {saveMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Bookmark className={`h-4 w-4 ${saved ? "fill-current" : ""}`} />}
              {saved ? "Saved" : "Save opportunity"}
            </Button>
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-[#d9e8e5]">
            <span className="flex items-center gap-1.5"><MapPin className="h-4 w-4 text-[#8ce2d7]" />{opportunity.region_names.length ? opportunity.region_names.join(", ") : "Coverage not listed"}</span>
            {formatDate(opportunity.publication_date) && <span className="flex items-center gap-1.5"><CalendarDays className="h-4 w-4 text-[#8ce2d7]" />Published: {formatDate(opportunity.publication_date)}</span>}
            {formatDate(opportunity.opening_date) && <span className="flex items-center gap-1.5"><CalendarDays className="h-4 w-4 text-[#8ce2d7]" />Opens: {formatDate(opportunity.opening_date)}</span>}
            <span className="flex items-center gap-1.5"><CalendarDays className="h-4 w-4 text-[#8ce2d7]" />{deadline ? `Closes: ${deadline}` : "No verified closing date recorded"}</span>
            <span>{statusLabel}</span>
          </div>
          {opportunity.amount_or_benefit && <p className="mb-0 mt-3 max-w-3xl rounded-xl border border-white/15 bg-white/5 p-3 text-sm leading-relaxed text-[#d9e8e5]">{opportunity.amount_or_benefit}</p>}
        </div>
      </section>

      {savedError && <Alert variant="destructive">{(savedError as Error).message}</Alert>}
      {saveMutation.isSuccess && <Alert variant="success">{saved ? "Opportunity saved to your dashboard." : "Opportunity removed from your saved list."}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="space-y-6">
          {(opportunity.eligible_regions?.length || opportunity.target_audience?.length) ? <Card><CardHeader><CardTitle>Who this is for</CardTitle></CardHeader><CardContent className="space-y-3 text-sm text-[#334e68]">
            {opportunity.eligible_regions?.length ? <p className="m-0"><strong>Coverage:</strong> {opportunity.eligible_regions.join("; ")}</p> : null}
            {opportunity.target_audience?.length ? <p className="m-0"><strong>Applicant groups:</strong> {opportunity.target_audience.join(", ")}</p> : null}
          </CardContent></Card> : null}
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2"><ShieldCheck className="h-5 w-5 text-[#0f766e]" />Eligibility</CardTitle><CardDescription>Review the conditions against the official source before applying.</CardDescription></CardHeader>
            <CardContent>{opportunity.eligibility.length ? <ul className="m-0 space-y-2 pl-5 text-sm leading-relaxed text-[#334e68]">{opportunity.eligibility.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul> : <p className="m-0 text-sm text-[#52606d]">Eligibility details have not been recorded.</p>}</CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Benefits</CardTitle></CardHeader>
            <CardContent>{opportunity.benefits.length ? <ul className="m-0 space-y-2 pl-5 text-sm leading-relaxed text-[#334e68]">{opportunity.benefits.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul> : <p className="m-0 text-sm text-[#52606d]">Benefits have not been recorded.</p>}</CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2"><FileText className="h-5 w-5 text-[#0f766e]" />Documents and application</CardTitle></CardHeader>
            <CardContent className="space-y-5">
              {opportunity.required_documents.length ? <div><h3 className="mb-2 mt-0 text-sm font-semibold text-[#102a43]">Documents to prepare</h3><ul className="m-0 space-y-2 pl-5 text-sm text-[#334e68]">{opportunity.required_documents.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul></div> : <p className="m-0 text-sm text-[#52606d]">Required documents have not been recorded.</p>}
              <div><h3 className="mb-2 mt-0 text-sm font-semibold text-[#102a43]">How to apply</h3>
                {opportunity.application_procedure && <p className="mb-3 whitespace-pre-wrap text-sm leading-relaxed text-[#334e68]">{opportunity.application_procedure}</p>}
                {opportunity.application_steps?.length ? <ol className="m-0 space-y-2 pl-5 text-sm leading-relaxed text-[#334e68]">{opportunity.application_steps.map((step, index) => <li key={`${index}-${step}`}>{step}</li>)}</ol> : !opportunity.application_procedure ? <p className="m-0 text-sm text-[#52606d]">Application steps have not been confirmed. Use the official source below for current instructions.</p> : null}
              </div>
              {opportunity.application_method && <p className="m-0 text-xs text-[#52606d]">Application route: {opportunity.application_method.replaceAll("_", " ")}</p>}
              {opportunity.application_url && <Button asChild variant="secondary"><a href={opportunity.application_url} target="_blank" rel="noreferrer">Apply on Official Website<ExternalLink className="h-4 w-4" /></a></Button>}
              {!opportunity.application_url && <p className="m-0 text-xs text-[#52606d]">No separate application link is confirmed. Follow the official procedure and source links.</p>}
            </CardContent>
          </Card>
        </div>

        <aside className="space-y-6">
          <Card className="border-[#b9d6d1] bg-[#f1faf8]">
            <CardHeader><CardTitle className="text-lg">Verification details</CardTitle></CardHeader>
            <CardContent className="space-y-3 text-sm text-[#334e68]">
              <p className="m-0">Dastak records the sources and review date. Availability can change after verification.</p>
              {opportunity.government_level && <p className="m-0">Government level: <strong>{opportunity.government_level}{opportunity.province ? ` · ${opportunity.province}` : ""}</strong></p>}
              <p className="m-0">Last verified: <strong>{formatTimestamp(opportunity.last_verified_at) ?? "Date not recorded"}</strong></p>
              {opportunity.verified_at && <p className="m-0">Verified: <strong>{formatTimestamp(opportunity.verified_at)}</strong></p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle className="text-lg">Sources</CardTitle><CardDescription>Check the linked source for the latest instructions and availability.</CardDescription></CardHeader>
            <CardContent className="space-y-3">
              {opportunity.sources.length ? opportunity.sources.map((source) => (
                <div key={source.id ?? source.url} className="rounded-xl border border-[#d9e8e5] p-3">
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <Badge variant={source.is_official ? "success" : "outline"}>{source.is_official ? "Official source" : source.source_type}</Badge>
                    {source.domain && <span className="text-xs text-[#52606d]">{source.domain}</span>}
                  </div>
                  <a href={source.url} target="_blank" rel="noreferrer" className="flex items-start gap-1.5 break-all text-sm font-semibold text-[#0f766e] hover:underline">
                    <span>{source.title || source.url}</span><ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  </a>
                  {source.retrieved_at && <p className="mb-0 mt-1 text-xs text-[#7b8794]">Source retrieved {formatTimestamp(source.retrieved_at)}</p>}
                  {source.notes && <p className="mb-0 mt-2 text-xs leading-relaxed text-[#52606d]">{source.notes}</p>}
                </div>
              )) : <p className="m-0 text-sm text-[#52606d]">No source links are listed. Confirm details with the responsible department before taking action.</p>}
            </CardContent>
          </Card>
          {opportunity.official_contact && Object.keys(opportunity.official_contact).length > 0 && <Card><CardHeader><CardTitle className="text-lg">Official contact</CardTitle></CardHeader><CardContent className="space-y-2 text-sm text-[#334e68]">{Object.entries(opportunity.official_contact).map(([label, value]) => <p className="m-0" key={label}><strong className="capitalize">{label.replaceAll("_", " ")}:</strong> {value}</p>)}</CardContent></Card>}
        </aside>
      </div>
    </main>
  );
}
