import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoPage } from "@/components/policies/info-page";

export default function TermsPage() {
  return (
    <InfoPage
      eyebrow="Terms"
      title="Using Dastak"
      description="These draft service notes explain the role and limits of the current Dastak application."
      draft
    >
      <Card>
        <CardHeader><CardTitle>An independent information service</CardTitle></CardHeader>
        <CardContent className="text-sm leading-relaxed text-[#52606d]">
          <p className="m-0">Dastak is an independent citizen-assistance platform. It is not a government department and does not make application, eligibility, or benefit decisions for public agencies.</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Explanations and opportunity listings</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
          <p className="m-0">Ask Dastak uses automated text analysis and can misread, omit, or misunderstand information. Check the original notice and the linked source before taking action.</p>
          <p className="m-0">A Dastak verification label records a review of listed sources. It does not guarantee that an opportunity is still open, that you qualify, or that an application will be accepted. Confirm deadlines and instructions with the responsible organization.</p>
          <p className="m-0">External source pages are controlled by their publishers and may change. Dastak does not create an application on your behalf.</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Your submissions and account</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
          <p className="m-0">Only upload material you are comfortable submitting for the requested explanation. Review OCR text before sending it for analysis. The <Link className="font-semibold text-[#0f766e] underline" href="/privacy">Privacy draft</Link> describes the current application data flows.</p>
          <p className="m-0">You can update profile preferences or request account deletion from the dashboard. These draft terms need owner review before they are adopted as formal terms.</p>
        </CardContent>
      </Card>
    </InfoPage>
  );
}
