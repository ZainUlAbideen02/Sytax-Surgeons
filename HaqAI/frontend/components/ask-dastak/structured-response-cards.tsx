"use client";

import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  ExternalLink,
  FileCheck2,
  Gift,
  HelpCircle,
  Info,
  ListChecks,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Users,
} from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PiperSpeakerButton } from "@/components/ask-dastak/piper-speaker-button";
import { retryAssistantResearch, type AskDastakStructuredResponse, type DocumentAnalysisRead, type LanguageCode } from "@/lib/api";

interface Props {
  analysis: DocumentAnalysisRead;
  piiRedactedCategories?: string[];
}

function ListSection({
  title,
  icon,
  items,
  tone = "default",
}: {
  title: string;
  icon: React.ReactNode;
  items: string[];
  tone?: "default" | "warning" | "muted";
}) {
  if (!items || items.length === 0) return null;

  const boxClass =
    tone === "warning"
      ? "border-amber-200 bg-amber-50/70"
      : tone === "muted"
        ? "border-slate-200 bg-slate-50/80"
        : "border-[#d9e8e5] bg-white";

  return (
    <div className={`rounded-2xl border p-4 ${boxClass}`}>
      <h4 className="mb-2.5 flex items-center gap-2 text-sm font-bold text-[#102a43]">
        {icon}
        {title}
      </h4>
      <ul className="space-y-1.5 pl-4 text-sm leading-relaxed text-[#334e68] list-disc">
        {items.map((item, idx) => (
          <li key={`${title}-${idx}`}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function SourceReferenceLinks({ ids, sources }: { ids: string[]; sources: AskDastakStructuredResponse["online_sources"] }) {
  if (ids.length === 0) return null;
  const sourceById = new Map(sources.map((source) => [source.id, source]));
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {ids.map((id) => {
        const source = sourceById.get(id);
        return source
          ? <a key={id} href={source.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-[#0f766e] underline">{source.title || id}</a>
          : <span key={id} className="font-semibold text-[#0f766e]">{id}</span>;
      })}
    </span>
  );
}

export function StructuredResponseCards({ analysis, piiRedactedCategories = [] }: Props) {
  const { getToken } = useSupabaseAuth();
  const [updatedAnalysis, setUpdatedAnalysis] = useState<DocumentAnalysisRead | null>(null);
  const activeAnalysis = updatedAnalysis || analysis;
  const data: AskDastakStructuredResponse | null = activeAnalysis.structured_response;
  const retryMutation = useMutation({
    mutationFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Sign in again to retry research.");
      const current = data;
      const query = [current?.programme_name, current?.department, current?.summary].filter(Boolean).join(" ").slice(0, 300);
      return retryAssistantResearch(token, activeAnalysis.id, query);
    },
    onSuccess: setUpdatedAnalysis,
  });
  if (!data) {
    return null;
  }
  const sourceById = new Map(data.online_sources.map((source) => [source.id, source]));

  const speechLanguage: LanguageCode | "auto" | "mixed" =
    data.detected_language === "ur" || data.detected_language === "ps" || data.detected_language === "en" || data.detected_language === "mixed"
      ? data.detected_language
      : activeAnalysis.response_language === "ur" || activeAnalysis.response_language === "ps" || activeAnalysis.response_language === "en"
        ? activeAnalysis.response_language
        : "auto";
  const explanationSpeech = [
    data.document_type,
    data.summary,
    data.what_it_means,
    data.department ? `Department: ${data.department}` : null,
    data.geographic_scope ? `Region: ${data.geographic_scope}` : null,
    ...data.benefits.map((item) => `Benefit: ${item}`),
    ...data.eligibility.map((item) => `Eligibility: ${item}`),
    data.deadline ? `Deadline mentioned in submitted content: ${data.deadline}` : null,
    ...data.important_warnings.map((item) => `Warning: ${item}`),
    ...data.uncertainties.map((item) => `Not confirmed: ${item}`),
    ...data.next_steps.map((item) => `Next step: ${item}`),
  ].filter(Boolean).join("\n");
  const applicationSpeech = [
    data.application_method,
    ...data.application_steps,
    ...data.officially_required_documents.map((item) => `Officially required document: ${item}`),
    ...data.mentioned_unconfirmed_documents.map((item) => `Document mentioned but not confirmed: ${item}`),
    data.opening_date ? `Opening date: ${data.opening_date}` : null,
    data.application_deadline ? `Official application deadline: ${data.application_deadline}` : null,
    data.application_url ? `Apply on the official website: ${data.application_url}` : "Official application link could not be confirmed.",
    ...data.important_warnings,
  ].filter(Boolean).join("\n");
  const completeSpeech = [data.submitted_text, explanationSpeech, applicationSpeech,
    ...data.online_facts.map((fact) => fact.fact),
  ].filter(Boolean).join("\n");
  const statusLabel: Record<AskDastakStructuredResponse["application_status"], string> = {
    open: "Open (source-reported)",
    upcoming: "Upcoming",
    closing_soon: "Closing soon",
    closed: "Closed",
    ongoing_registration: "Ongoing registration",
    no_fixed_deadline: "No fixed deadline stated",
    temporarily_paused: "Temporarily paused",
    unable_to_verify: "Unable to verify",
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {data.document_type && <Badge variant="default">{data.document_type}</Badge>}
        {data.department && <Badge variant="secondary">{data.department}</Badge>}
        {data.geographic_scope && <Badge variant="outline">{data.geographic_scope}</Badge>}
        {data.detected_language && (
          <Badge variant="outline">Detected: {data.detected_language}</Badge>
        )}
        {data.domain_classification && <Badge variant={data.domain_classification.is_supported ? "secondary" : "warning"}>{data.domain_classification.is_supported ? data.domain_classification.detected_category.replaceAll("_", " ") : data.domain_classification.requires_clarification ? "Clarification needed" : "Outside Dastak topics"}</Badge>}
        {piiRedactedCategories.length > 0 && (
          <Badge variant="success">
            Privacy masked: {piiRedactedCategories.join(", ")}
          </Badge>
        )}
      </div>

      {completeSpeech && <PiperSpeakerButton text={completeSpeech} language={speechLanguage} label="Listen to full result" />}

      {/* 1. Submitted source text and OCR state */}
      <Card className="border-[#b9d6d1] shadow-sm">
        <CardHeader className="pb-2">
          <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
            <span>1. Submitted Content</span>
            <span className="text-xs font-normal text-[#52606d]">{data.detected_language ? `Detected language: ${data.detected_language}` : "Language unavailable"}</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {data.ocr_status && data.ocr_status !== "not_applicable" && (
            <div className="flex flex-wrap items-center gap-2 text-xs text-[#52606d]">
              <Badge variant={data.ocr_status === "completed" ? "success" : "warning"}>OCR: {data.ocr_status}</Badge>
              {data.ocr_engine && <Badge variant="outline">{data.ocr_engine}</Badge>}
              {data.ocr_confidence !== null && <Badge variant="outline">Confidence {Math.round(data.ocr_confidence * 100)}%</Badge>}
            </div>
          )}
          <p className="m-0 max-h-72 overflow-y-auto whitespace-pre-wrap break-words rounded-xl bg-[#f8f6f1] p-3 text-sm leading-relaxed text-[#334e68]" dir={speechLanguage === "ur" || speechLanguage === "ps" ? "rtl" : "auto"}>
            {data.submitted_text || "Submitted text is not available in this saved result."}
          </p>
          <p className="m-0 text-xs text-[#7b8794]">Personal identifiers are masked in the saved result. Compare OCR text with the original before relying on it.</p>
          {data.ocr_warnings.length > 0 && <ListSection title="OCR review notes" icon={<AlertTriangle className="h-4 w-4 text-amber-700" />} items={data.ocr_warnings} tone="warning" />}
          {data.submitted_text && <PiperSpeakerButton text={data.submitted_text} language={speechLanguage} label="Read submitted text" />}
        </CardContent>
      </Card>

      {/* 2. Understanding your message */}
      <Card className="border-[#b9d6d1] shadow-sm">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Info className="h-4 w-4 text-[#0f766e]" />
            2. Understanding Your Message
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm leading-relaxed text-[#102a43]">
          <p className="m-0">{data.summary}</p>
          {data.what_it_means && <p className="m-0 text-[#334e68]">{data.what_it_means}</p>}
          <ListSection title="Benefits stated in the available information" icon={<Gift className="h-4 w-4 text-[#0f766e]" />} items={data.benefits} />
          <ListSection title="Suggested next steps" icon={<CheckCircle2 className="h-4 w-4 text-[#0f766e]" />} items={data.next_steps} />
          {(data.extracted_facts.length > 0 || data.ai_inferred_notes.length > 0) && (
            <div className="grid gap-4 rounded-xl border border-[#d9e8e5] bg-[#f8f6f1] p-3 md:grid-cols-2">
              {data.extracted_facts.length > 0 && <div><h5 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#0f766e]"><FileCheck2 className="h-3.5 w-3.5" />Directly stated in supplied text</h5><ul className="m-0 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#334e68]">{data.extracted_facts.map((fact, idx) => <li key={`fact-${idx}`}>{fact}</li>)}</ul></div>}
              {data.ai_inferred_notes.length > 0 && <div><h5 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#52606d]"><AlertTriangle className="h-3.5 w-3.5" />AI explanation / general context (unverified)</h5><ul className="m-0 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#52606d]">{data.ai_inferred_notes.map((note, idx) => <li key={`note-${idx}`}>{note}</li>)}</ul></div>}
            </div>
          )}
          <PiperSpeakerButton text={explanationSpeech} language={speechLanguage} label="Listen to explanation" />
        </CardContent>
      </Card>

      {/* 3. Programme information researched online */}
      {data.online_research_status !== "not_requested" && (
        <Card className="border-[#b9d6d1] shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
              <span>3. Programme Found Online</span>
              <Badge variant={data.verification_status === "government_domain_candidate" ? "secondary" : data.verification_status === "conflicting_sources" ? "warning" : "outline"}>
                {data.verification_status.replaceAll("_", " ")}
              </Badge>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm leading-relaxed text-[#334e68]">
            <p className="m-0"><strong>Programme:</strong> {data.programme_name || "No exact programme match confirmed"}</p>
            {data.department && <p className="m-0"><strong>Department:</strong> {data.department}</p>}
            <p className="m-0"><strong>Application status:</strong> {statusLabel[data.application_status]}</p>
            {data.last_verified_at && <p className="m-0 text-xs text-[#7b8794]">Checked {new Intl.DateTimeFormat("en-PK", { dateStyle: "medium", timeStyle: "short" }).format(new Date(data.last_verified_at))}</p>}
            {data.official_information_url && <a href={data.official_information_url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 max-w-full items-center gap-2 break-all font-semibold text-[#0f766e] underline">Official programme information <ExternalLink className="h-4 w-4 shrink-0" /></a>}
            <p className="m-0 rounded-xl bg-[#f8f6f1] p-3 text-xs">A government or education domain is a source candidate. Check that the programme and details match your message before acting.</p>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {/* 4. Eligibility */}
        <ListSection
          title="4. Eligibility"
          icon={<Users className="h-4 w-4 text-[#0f766e]" />}
          items={data.eligibility}
        />

        {/* 5. Documents are separated by confirmation status. */}
        <ListSection
          title="5. Officially required documents"
          icon={<ClipboardList className="h-4 w-4 text-[#0f766e]" />}
          items={data.officially_required_documents.length ? data.officially_required_documents : ["Not specified in inspected official information."]}
        />

        <ListSection
          title="Mentioned but not confirmed"
          icon={<HelpCircle className="h-4 w-4 text-amber-700" />}
          items={data.mentioned_unconfirmed_documents}
          tone="warning"
        />

      </div>

      {/* 6. How can someone apply? */}
      {
        <div className="rounded-2xl border border-[#d9e8e5] bg-white p-4 space-y-3">
          <h4 className="flex items-center gap-2 text-sm font-bold text-[#102a43]">
            <ListChecks className="h-4 w-4 text-[#0f766e]" />
            6. How to Apply
          </h4>
          {data.application_method && (
            <p className="text-sm text-[#334e68]">
              <span className="font-semibold text-[#102a43]">Method: </span>
              {data.application_method}
            </p>
          )}
          {data.deadline && (
            <p className="text-sm text-[#334e68]">
              <span className="font-semibold text-[#102a43]">Deadline mentioned: </span>
              {data.deadline}
            </p>
          )}
          {data.application_steps.length > 0 && (
            <ol className="list-decimal space-y-1.5 pl-5 text-sm text-[#334e68]">
              {data.application_steps.map((step, idx) => (
                <li key={`step-${idx}`}>{step}</li>
              ))}
            </ol>
          )}
          {data.application_steps.length === 0 && <p className="m-0 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Programme-specific application steps could not be confirmed from inspected official information. Do not rely on generic steps for this scheme.</p>}
          {data.application_step_source_ids.length > 0 && <p className="m-0 text-xs text-[#52606d]">Steps based on: <SourceReferenceLinks ids={data.application_step_source_ids} sources={data.online_sources} /></p>}
          {data.application_url ? (
            <Button asChild size="sm" className="min-h-11 max-w-full whitespace-normal">
              <a href={data.application_url} target="_blank" rel="noopener noreferrer">Apply on Official Website <ExternalLink className="h-4 w-4 shrink-0" /></a>
            </Button>
          ) : <p className="m-0 text-sm font-semibold text-amber-800">Official application link could not be confirmed.</p>}
          {data.application_url && <p className="m-0 break-all text-xs text-[#52606d]">Application portal: {data.application_url}</p>}
          {data.official_links.length > 0 && (
            <div className="pt-1">
              <p className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                Links from the submitted message (not authenticated):
              </p>
              <ul className="mt-1 space-y-1 text-sm text-[#0f766e]">
                {data.official_links.map((link, idx) => (
                  <li key={`link-${idx}`} className="flex items-center gap-1.5 break-all">
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                    <span>{link}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <PiperSpeakerButton text={applicationSpeech} language={speechLanguage} label="Listen to application guidance" />
        </div>
      }

      {/* 7. Deadline and current application status */}
      <Card className="border-[#d9e8e5] shadow-sm">
        <CardHeader className="pb-2"><CardTitle className="text-base">7. Deadline and Application Status</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm text-[#334e68]">
          <p className="m-0"><strong>Current status:</strong> {statusLabel[data.application_status]}</p>
          {data.opening_date && <p className="m-0"><strong>Opening date:</strong> {data.opening_date}</p>}
          {data.application_deadline && <p className="m-0"><strong>Official deadline:</strong> {data.application_deadline}</p>}
          {!data.application_deadline && data.deadline && <p className="m-0"><strong>Date in submitted message (not independently confirmed):</strong> {data.deadline}</p>}
          {data.application_status_source_ids.length > 0 && <p className="m-0 text-xs">Status evidence: <SourceReferenceLinks ids={data.application_status_source_ids} sources={data.online_sources} /></p>}
          {data.required_document_source_ids.length > 0 && <p className="m-0 text-xs">Document requirements: <SourceReferenceLinks ids={data.required_document_source_ids} sources={data.online_sources} /></p>}
        </CardContent>
      </Card>

      {data.online_research_status !== "not_requested" && (
        <Card className="border-[#b9d6d1] shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
              <span className="inline-flex items-center gap-2"><ExternalLink className="h-4 w-4 text-[#0f766e]" />8. Official Sources and Search Results</span>
              <Button type="button" size="sm" variant="secondary" className="min-h-11" onClick={() => retryMutation.mutate()} disabled={retryMutation.isPending}>
                {retryMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                {retryMutation.isPending ? "Retrying…" : "Retry research"}
              </Button>
            </CardTitle>
            <p className="mb-0 text-xs leading-relaxed text-[#52606d]">
              Dastak searched automatically after the domain check. Retrieved pages remain evidence candidates; check the linked publisher page and confirm current details with the responsible department.
            </p>
          </CardHeader>
          <CardContent className="space-y-4">
            {data.online_research_status === "not_run_missing_question" && (
              <p className="m-0 text-sm text-[#52606d]">The text did not include enough identifying information for a focused search.</p>
            )}
            {data.online_research_status === "no_results" && (
              <p className="m-0 text-sm text-[#52606d]">No matching pages were returned. The explanation above still uses the submitted content; the application steps and link remain unconfirmed.</p>
            )}
            {data.online_research_status === "unavailable" && (
              <p className="m-0 text-sm text-[#52606d]">Online verification could not be completed. The explanation remains available; application details have not been invented.</p>
            )}
            {retryMutation.isError && <p role="alert" className="m-0 text-sm text-red-700">Research retry failed: {(retryMutation.error as Error).message}</p>}
            {data.online_facts.length > 0 && (
              <div className="rounded-xl border border-[#d9e8e5] bg-[#f8f6f1] p-3">
                <h4 className="mb-2 text-sm font-bold text-[#102a43]">Points drawn from retrieved pages</h4>
                <ul className="m-0 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-[#334e68]">
                  {data.online_facts.map((item, index) => (
                    <li key={`online-fact-${index}`}>
                      {item.fact}{" "}
                      {item.source_ids.map((sourceId, sourceIndex) => {
                        const source = sourceById.get(sourceId);
                        return source
                          ? <a key={`${sourceId}-${sourceIndex}`} href={source.url} target="_blank" rel="noopener noreferrer" className="ml-1 font-semibold text-[#0f766e] underline">{source.title || sourceId}</a>
                          : <span key={`${sourceId}-${sourceIndex}`} className="ml-1 font-semibold text-[#0f766e]">{sourceId}</span>;
                      })}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {data.online_sources.length > 0 && (
              <ul className="m-0 space-y-3 p-0">
                {data.online_sources.map((source) => (
                  <li key={source.id} className="list-none rounded-xl border border-[#d9e8e5] p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline">{source.id}</Badge>
                      <Badge variant={source.official_domain_candidate ? "secondary" : "outline"}>
                        {source.page_inspected && source.official_domain_candidate ? (source.programme_relevant ? "Official-domain page inspected · programme match" : "Official-domain page inspected · no clear programme match") : source.official_domain_candidate ? "Government/education domain candidate" : "Secondary source"}
                      </Badge>
                      <span className="text-xs text-[#7b8794]">Retrieved {new Date(source.retrieved_at).toLocaleString()}</span>
                    </div>
                    <a href={source.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-[#0f766e] underline">
                      {source.title || source.domain}<ExternalLink className="h-3.5 w-3.5" />
                    </a>
                    <p className="mb-0 mt-1 text-xs text-[#7b8794]">{source.domain}</p>
                    {source.snippet && <p className="mb-0 mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[#52606d]">{source.snippet}</p>}
                    {source.potential_conflicts.length > 0 && <p className="mb-0 mt-2 text-xs text-amber-800">Potentially conflicting pages: {source.potential_conflicts.map((url, index) => <a key={url} href={url} target="_blank" rel="noopener noreferrer" className="ml-1 break-all font-semibold underline">{`Source ${index + 1}`}</a>)}</p>}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}

      {/* 9. Important notice: warnings are deliberately the final result section. */}
      {(data.important_warnings.length > 0 || data.uncertainties.length > 0) && (
        <div className="grid gap-4 md:grid-cols-2">
          <ListSection title="9. Important Notice — warnings" icon={<ShieldAlert className="h-4 w-4 text-amber-700" />} items={data.important_warnings} tone="warning" />
          <ListSection title="Not yet confirmed" icon={<HelpCircle className="h-4 w-4 text-slate-600" />} items={data.uncertainties} tone="muted" />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#7b8794]">
        {activeAnalysis.model_name && <span>Model: {activeAnalysis.model_name}</span>}
        {activeAnalysis.total_tokens !== null && <span>Tokens: {activeAnalysis.total_tokens}</span>}
        <span>
          Search results do not by themselves authenticate a message or application portal.
        </span>
      </div>
    </div>
  );
}
