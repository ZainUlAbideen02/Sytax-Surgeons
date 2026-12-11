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
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AskDastakStructuredResponse, DocumentAnalysisRead } from "@/lib/api";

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

export function StructuredResponseCards({ analysis, piiRedactedCategories = [] }: Props) {
  const data: AskDastakStructuredResponse | null = analysis.structured_response;
  if (!data) {
    return null;
  }

  const hasApplyDetails =
    Boolean(data.application_method) ||
    data.application_steps.length > 0 ||
    Boolean(data.deadline) ||
    data.official_links.length > 0;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {data.document_type && <Badge variant="default">{data.document_type}</Badge>}
        {data.department && <Badge variant="secondary">{data.department}</Badge>}
        {data.geographic_scope && <Badge variant="outline">{data.geographic_scope}</Badge>}
        {data.detected_language && (
          <Badge variant="outline">Detected: {data.detected_language}</Badge>
        )}
        {piiRedactedCategories.length > 0 && (
          <Badge variant="success">
            Privacy masked: {piiRedactedCategories.join(", ")}
          </Badge>
        )}
      </div>

      {/* 1. What is this document? */}
      <Card className="border-[#b9d6d1] shadow-sm">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Info className="h-4 w-4 text-[#0f766e]" />
            1. What is this document?
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm leading-relaxed text-[#102a43]">
          <p>{data.summary}</p>
        </CardContent>
      </Card>

      {/* 2. What does it mean? */}
      {data.what_it_means && (
        <Card className="border-[#d9e8e5] shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <Sparkles className="h-4 w-4 text-[#0f766e]" />
              2. What does it mean?
            </CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-[#334e68]">
            <p>{data.what_it_means}</p>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {/* 3. Who is it for? */}
        <ListSection
          title="3. Who is it for?"
          icon={<Users className="h-4 w-4 text-[#0f766e]" />}
          items={data.eligibility}
        />

        {/* 4. What benefits are offered? */}
        <ListSection
          title="4. What benefits are offered?"
          icon={<Gift className="h-4 w-4 text-[#0f766e]" />}
          items={data.benefits}
        />

        {/* 5. What documents are needed? */}
        <ListSection
          title="5. What documents are needed?"
          icon={<ClipboardList className="h-4 w-4 text-[#0f766e]" />}
          items={data.required_documents}
        />

        {/* 8. What should the user do next? */}
        <ListSection
          title="8. What should you do next?"
          icon={<CheckCircle2 className="h-4 w-4 text-[#0f766e]" />}
          items={data.next_steps}
        />
      </div>

      {/* 6. How can someone apply? */}
      {hasApplyDetails && (
        <div className="rounded-2xl border border-[#d9e8e5] bg-white p-4 space-y-3">
          <h4 className="flex items-center gap-2 text-sm font-bold text-[#102a43]">
            <ListChecks className="h-4 w-4 text-[#0f766e]" />
            6. How can someone apply?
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
          {data.official_links.length > 0 && (
            <div className="pt-1">
              <p className="text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                Links or references mentioned in text (verify carefully):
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
        </div>
      )}

      {/* 7. Important warnings */}
      {(data.important_warnings.length > 0 || data.uncertainties.length > 0) && (
        <div className="grid gap-4 md:grid-cols-2">
          <ListSection
            title="7. Important warnings"
            icon={<ShieldAlert className="h-4 w-4 text-amber-700" />}
            items={data.important_warnings}
            tone="warning"
          />
          <ListSection
            title="Details not stated / uncertain"
            icon={<HelpCircle className="h-4 w-4 text-slate-600" />}
            items={data.uncertainties}
            tone="muted"
          />
        </div>
      )}

      {/* Distinction: Extracted vs AI Inferred */}
      {(data.extracted_facts.length > 0 || data.ai_inferred_notes.length > 0) && (
        <div className="grid gap-4 rounded-2xl border border-[#d9e8e5] bg-[#f8f6f1] p-4 md:grid-cols-2">
          {data.extracted_facts.length > 0 && (
            <div>
              <h5 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#0f766e]">
                <FileCheck2 className="h-3.5 w-3.5" />
                Directly stated in supplied text
              </h5>
              <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#334e68]">
                {data.extracted_facts.map((fact, idx) => (
                  <li key={`fact-${idx}`}>{fact}</li>
                ))}
              </ul>
            </div>
          )}
          {data.ai_inferred_notes.length > 0 && (
            <div>
              <h5 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#52606d]">
                <AlertTriangle className="h-3.5 w-3.5" />
                AI explanation / general context (unverified)
              </h5>
              <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#52606d]">
                {data.ai_inferred_notes.map((note, idx) => (
                  <li key={`note-${idx}`}>{note}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#7b8794]">
        {analysis.model_name && <span>Model: {analysis.model_name}</span>}
        {analysis.total_tokens !== null && <span>Tokens: {analysis.total_tokens}</span>}
        <span>
          Phase 2 explains your provided text only and does not perform live online verification.
        </span>
      </div>
    </div>
  );
}
