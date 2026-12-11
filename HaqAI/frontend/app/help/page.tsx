import Link from "next/link";
import { ArrowUpRight, FileSearch, MessageSquareText, Search, ShieldCheck } from "lucide-react";
import { InfoPage } from "@/components/policies/info-page";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

function configuredSupportEmail() {
  const candidate = process.env.NEXT_PUBLIC_SUPPORT_EMAIL?.trim();
  return candidate && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(candidate) ? candidate : null;
}

export default function HelpPage() {
  const supportEmail = configuredSupportEmail();
  return (
    <InfoPage
      eyebrow="Help and contact"
      title="A hand with using Dastak"
      description="Find the basics for Ask Dastak, source search, and the opportunity directory."
    >
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><MessageSquareText className="h-5 w-5 text-[#0f766e]" />Ask Dastak</CardTitle><CardDescription>Bring a notice or question you want help understanding.</CardDescription></CardHeader>
          <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
            <p className="m-0">Paste text or upload a PDF or image. Review and edit extracted text before submitting it for an explanation.</p>
            <Button asChild size="sm"><Link href="/ask-dastak">Open Ask Dastak<ArrowUpRight className="h-4 w-4" /></Link></Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><FileSearch className="h-5 w-5 text-[#0f766e]" />Document text looks wrong?</CardTitle><CardDescription>OCR can miss or misread text, especially in low-quality scans.</CardDescription></CardHeader>
          <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
            <p className="m-0">Check the preview against the extracted text, correct mistakes, and save your edits before asking for an explanation.</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><Search className="h-5 w-5 text-[#0f766e]" />Search public sources</CardTitle><CardDescription>Use a query that you type yourself.</CardDescription></CardHeader>
          <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
            <p className="m-0">The search request contains your query only. Results are candidates; check the original page and do not treat a possible official-domain label as verification.</p>
            <Button asChild size="sm" variant="secondary"><Link href="/discover">Browse opportunities<ArrowUpRight className="h-4 w-4" /></Link></Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><ShieldCheck className="h-5 w-5 text-[#0f766e]" />Account and privacy</CardTitle><CardDescription>Manage saved details and account access.</CardDescription></CardHeader>
          <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
            <p className="m-0">Sign in to update your profile, region, language, saved opportunities, and account settings.</p>
            <Button asChild size="sm" variant="secondary"><Link href="/dashboard">Open dashboard<ArrowUpRight className="h-4 w-4" /></Link></Button>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Contact</CardTitle><CardDescription>Use the support contact configured for this Dastak deployment.</CardDescription></CardHeader>
        <CardContent className="text-sm text-[#52606d]">
          {supportEmail
            ? <p className="m-0">Email <a className="font-semibold text-[#0f766e] underline" href={`mailto:${supportEmail}`}>{supportEmail}</a>.</p>
            : <p className="m-0">No support email has been configured for this deployment yet. Contact details will appear here when the site owner adds one.</p>}
        </CardContent>
      </Card>
    </InfoPage>
  );
}
