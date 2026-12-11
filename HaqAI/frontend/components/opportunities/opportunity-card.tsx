import Link from "next/link";
import { Bookmark, CalendarDays, MapPin } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Opportunity } from "@/lib/opportunities-api";

function formatDate(value: string | null) {
  if (!value) return null;
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("en-PK", { day: "numeric", month: "short", year: "numeric" })
    .format(new Date(year, month - 1, day));
}

export function OpportunityCard({
  opportunity,
  isSaved,
  onToggleSave,
  savePending = false,
  showSave = false,
}: {
  opportunity: Opportunity;
  isSaved?: boolean;
  onToggleSave?: (opportunity: Opportunity) => void;
  savePending?: boolean;
  showSave?: boolean;
}) {
  const deadline = formatDate(opportunity.deadline);
  const statusLabel = {
    active: "Active",
    closed: "Closed",
    expired: "Expired",
    unknown: "Unconfirmed",
  }[opportunity.status];
  return (
    <Card className="flex h-full flex-col transition-all hover:-translate-y-0.5 hover:shadow-lg">
      <CardHeader className="pb-3">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{opportunity.category.name}</Badge>
          <Badge variant="success">Verified</Badge>
          <Badge variant={opportunity.status === "active" ? "outline" : "warning"}>{statusLabel}</Badge>
        </div>
        <div className="flex items-start justify-between gap-3">
          <CardTitle className="text-lg leading-snug text-[#102a43]">
            <Link className="hover:text-[#0f766e]" href={`/discover/${opportunity.id}`}>
              {opportunity.title}
            </Link>
          </CardTitle>
          {showSave && onToggleSave && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={isSaved ? `Remove ${opportunity.title} from saved opportunities` : `Save ${opportunity.title}`}
              title={isSaved ? "Remove from saved" : "Save opportunity"}
              disabled={savePending}
              onClick={() => onToggleSave(opportunity)}
            >
              <Bookmark className={`h-4 w-4 ${isSaved ? "fill-current text-[#0f766e]" : ""}`} />
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-4 pt-0">
        <p className="line-clamp-3 text-sm leading-relaxed text-[#52606d]">{opportunity.description}</p>
        <div className="flex flex-wrap gap-3 text-xs text-[#52606d]">
          {opportunity.region_names.length > 0 && (
            <span className="flex items-center gap-1"><MapPin className="h-3.5 w-3.5 text-[#0f766e]" />{opportunity.region_names.join(", ")}</span>
          )}
          {deadline && (
            <span className="flex items-center gap-1"><CalendarDays className="h-3.5 w-3.5 text-[#0f766e]" />Deadline {deadline}</span>
          )}
          {!deadline && opportunity.status === "unknown" && <span>Application status not confirmed</span>}
        </div>
        <div className="mt-auto flex items-center justify-between gap-3 border-t border-[#e7efed] pt-3">
          <span className="text-xs text-[#52606d]">
            {opportunity.last_verified_at
              ? `Last checked ${new Intl.DateTimeFormat("en-PK", { dateStyle: "medium" }).format(new Date(opportunity.last_verified_at))}`
              : "Verified opportunity"}
          </span>
          <Link className="text-sm font-semibold text-[#0f766e] hover:underline" href={`/discover/${opportunity.id}`}>
            View details
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
