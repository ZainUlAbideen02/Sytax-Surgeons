import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoPage } from "@/components/policies/info-page";

export default function PrivacyPage() {
  return (
    <InfoPage
      eyebrow="Privacy"
      title="How Dastak handles information"
      description="A plain-language draft describing the data flows implemented in this application."
      draft
    >
      <Card>
        <CardHeader><CardTitle>Information you provide</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
          <p className="m-0">Dastak uses Supabase Authentication for account sign-in. The application stores account profile details such as display name, preferred language, and location, along with conversations, messages, document records, and saved opportunities.</p>
          <p className="m-0">When you upload a PDF or image in Ask Dastak, the file is placed in a private storage bucket and its extracted text is stored so you can review it and return to your conversation. Review extracted text before submitting it for analysis.</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>External processing</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
          <p className="m-0">Ask Dastak sends submitted text for explanation through OpenRouter. The backend applies pattern-based redaction for detected Pakistani CNICs, phone numbers, emails, IBANs, and long bank account numbers. Redaction can miss information; do not submit passwords, PINs, or other secrets.</p>
          <p className="m-0">For supported Ask Dastak submissions, the backend builds a limited programme query from recognised scheme or service terms and an optional region. It applies pattern-based masking and does not send uploaded files, the full pasted message, or conversation history to Tavily. Automatic masking can miss personal information. OpenRouter receives the submitted explanation text after pattern-based masking.</p>
          <p className="m-0">When you press Listen, the displayed text is sent to this deployment&apos;s local Piper engine to generate speech. Dastak does not use a cloud TTS service. Generated audio is cached temporarily on the backend for up to 24 hours and is available only through the authenticated speech endpoint.</p>
          <p className="m-0">Search results are candidate pages. A government-domain label is a heuristic and does not confirm that the page or its information is official, current, or complete.</p>
          <p className="m-0">Supabase provides authentication, database, and private file storage for this deployment. The exact retention practices of external providers should be checked against their current terms before this draft is approved.</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Access and account controls</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-sm leading-relaxed text-[#52606d]">
          <p className="m-0">Protected API requests use your signed-in session. Document routes check account ownership, and uploaded files are not intended to be public.</p>
          <p className="m-0">You can update profile preferences in the dashboard and request account deletion there. The owner should confirm the deletion scope, any backup retention, and service-provider retention details before adopting this policy.</p>
          <p className="m-0">This draft does not publish a retention schedule. Contact details configured for this deployment appear on the <Link className="font-semibold text-[#0f766e] underline" href="/help">Help and contact page</Link>.</p>
        </CardContent>
      </Card>
    </InfoPage>
  );
}
