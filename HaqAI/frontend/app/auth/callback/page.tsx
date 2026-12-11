"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import Link from "next/link";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";
import type { EmailOtpType } from "@supabase/supabase-js";

const emailOtpTypes: EmailOtpType[] = ["signup", "invite", "magiclink", "recovery", "email_change", "email"];

function CallbackContent() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const [processing, setProcessing] = useState(true);

  useEffect(() => {
    let active = true;
    async function completeAuth() {
      if (!supabase) {
        setError("Authentication is not configured. Add the Supabase URL and publishable key to the frontend environment.");
        setProcessing(false);
        return;
      }

      const requestedNext = params.get("next");
      const next = requestedNext?.startsWith("/") && !requestedNext.startsWith("//")
        ? requestedNext
        : "/dashboard";
      const code = params.get("code");
      const tokenHash = params.get("token_hash");
      const type = params.get("type");

      try {
        let authError: Error | null = null;
        if (code) {
          const result = await supabase.auth.exchangeCodeForSession(code);
          authError = result.error;
        } else if (tokenHash && type && emailOtpTypes.includes(type as EmailOtpType)) {
          const result = await supabase.auth.verifyOtp({
            token_hash: tokenHash,
            type: type as EmailOtpType,
          });
          authError = result.error;
        } else {
          const urlError = params.get("error_description") || params.get("error");
          if (urlError) authError = new Error(urlError.replaceAll("+", " "));
          else {
            const { data, error: sessionError } = await supabase.auth.getSession();
            authError = sessionError;
            if (!authError && !data.session) authError = new Error("This sign-in link is invalid or has expired. Request a new one and try again.");
          }
        }

        if (authError) throw authError;
        if (!active) return;
        if (type === "recovery" || next === "/password-reset") router.replace("/password-reset");
        else router.replace(next);
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : "Unable to verify this link.");
          setProcessing(false);
        }
      }
    }

    void completeAuth();
    return () => { active = false; };
  }, [params, router]);

  return (
    <main className="container py-14 md:py-20">
      <Card className="mx-auto max-w-lg overflow-hidden">
        <div className="h-1.5 bg-[#0f766e]" />
        <CardHeader className="px-7 pt-7"><div className="eyebrow">Email verification</div><CardTitle className="text-2xl text-[#102a43]">{error ? "Link could not be verified" : "Confirming your email"}</CardTitle></CardHeader>
        <CardContent className="space-y-4 px-7 pb-7">
          {!isSupabaseConfigured && <Alert variant="warning">Supabase authentication is not configured.</Alert>}
          {error ? <Alert variant="destructive">{error}</Alert> : <p className="text-sm text-[#52606d]">{processing ? "Please wait while Dastak verifies your secure link…" : "Your link has been verified."}</p>}
          {error && <div className="flex gap-3"><Button asChild><Link href="/login">Sign in</Link></Button><Button asChild variant="secondary"><Link href="/register">Create account</Link></Button></div>}
        </CardContent>
      </Card>
    </main>
  );
}

export default function AuthCallbackPage() {
  return <Suspense fallback={<main className="container py-16 text-sm text-[#52606d]">Verifying your email…</main>}><CallbackContent /></Suspense>;
}
