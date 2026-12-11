"use client";

import { useState, type FormEvent } from "react";
import { ExternalLink, Loader2, Search, ShieldAlert } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { searchCitizenSources } from "@/lib/opportunities-api";

export function SourceSearchPanel() {
  const { getToken } = useSupabaseAuth();
  const [query, setQuery] = useState("");
  const search = useMutation({
    mutationFn: async (manualQuery: string) => {
      const token = await getToken();
      if (!token) throw new Error("Your session expired. Sign in again before searching.");
      return searchCitizenSources(token, manualQuery);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const manualQuery = query.trim();
    if (!manualQuery) return;
    search.mutate(manualQuery);
  }

  return (
    <Card className="border-[#b9d6d1] shadow-sm">
      <CardHeader>
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#e7f5f3] text-[#0f766e]"><Search className="h-5 w-5" /></div>
          <div>
            <CardTitle className="text-lg">Search public sources</CardTitle>
            <CardDescription className="mt-1">Search with a question you type. Dastak sends only this query to web research; your uploaded documents and conversation are not included.</CardDescription>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            maxLength={300}
            placeholder="e.g. Official scholarship application deadline in Punjab"
            aria-label="Manual public source search query"
            required
          />
          <Button type="submit" disabled={search.isPending || !query.trim()}>
            {search.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            {search.isPending ? "Searching…" : "Search sources"}
          </Button>
        </form>
        <div className="flex items-start gap-2 rounded-xl bg-[#f8f6f1] p-3 text-xs leading-relaxed text-[#52606d]">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
          <p className="m-0">Search results are research candidates, not verified advice. Don’t include CNIC numbers, phone numbers, passwords, or private document text in your query.</p>
        </div>
        {search.isError && <Alert variant="destructive">Source search failed: {(search.error as Error).message}</Alert>}
        {search.isSuccess && search.data.items.length === 0 && <p className="m-0 rounded-xl border border-dashed border-[#d9e8e5] p-4 text-sm text-[#52606d]">No sources were returned for this query. Try a more specific public search phrase.</p>}
        {search.data?.items.length ? (
          <div className="space-y-3" aria-live="polite">
            <p className="m-0 text-xs text-[#52606d]">{search.data.items.length} research {search.data.items.length === 1 ? "candidate" : "candidates"} for “{search.data.query}” · retrieved {new Intl.DateTimeFormat("en-PK", { dateStyle: "medium", timeStyle: "short" }).format(new Date(search.data.retrieved_at))}</p>
            {search.data.items.map((candidate, index) => (
              <article key={candidate.candidate_id ?? candidate.url} className="rounded-xl border border-[#d9e8e5] bg-white p-4">
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <Badge variant="warning">Unverified research candidate</Badge>
                  {candidate.official_domain_candidate && <Badge variant="outline">Possible official domain; check manually</Badge>}
                  {candidate.potential_conflicts.length > 0 && <Badge variant="destructive">Conflicting results</Badge>}
                </div>
                <h3 className="mb-1 mt-0 text-base font-semibold text-[#102a43]">{candidate.title}</h3>
                <a href={candidate.url} target="_blank" rel="noreferrer" className="inline-flex max-w-full items-start gap-1.5 break-all text-sm font-semibold text-[#0f766e] hover:underline">
                  <span>{candidate.domain}</span><ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                </a>
                {candidate.content && <p className="mb-0 mt-2 line-clamp-4 text-sm leading-relaxed text-[#52606d]">{candidate.content}</p>}
                {candidate.potential_conflicts.length > 0 && <div className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900"><strong>Check possible conflicts:</strong><ul className="mb-0 mt-1 list-disc pl-4">{candidate.potential_conflicts.map((conflict, itemIndex) => <li key={`${index}-${itemIndex}`}>{conflict}</li>)}</ul></div>}
              </article>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
