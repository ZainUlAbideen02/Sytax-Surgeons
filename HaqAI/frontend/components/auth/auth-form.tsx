"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isRegister = mode === "register";
  const googleOAuthEnabled = process.env.NEXT_PUBLIC_SUPABASE_GOOGLE_ENABLED === "true";

  function safeNextPath() {
    const requestedNext = searchParams.get("next");
    return requestedNext?.startsWith("/") && !requestedNext.startsWith("//")
      ? requestedNext
      : "/dashboard";
  }

  function authCallbackUrl(next: string) {
    const callback = new URL("/auth/callback", window.location.origin);
    callback.searchParams.set("next", next);
    return callback.toString();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    if (!supabase) {
      setError("Authentication is not configured. Add the Supabase URL and publishable key to the frontend environment.");
      return;
    }

    setBusy(true);
    try {
      if (isRegister) {
        const { data, error: authError } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            emailRedirectTo: authCallbackUrl(safeNextPath()),
            data: { display_name: displayName.trim() || null },
          },
        });
        if (authError) throw authError;
        if (data.session) {
          router.replace("/dashboard");
        } else {
          setNotice("Your account is ready. Check your email to confirm your address, then sign in.");
        }
      } else {
        const { error: authError } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (authError) throw authError;
        router.replace(safeNextPath());
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to complete authentication.");
    } finally {
      setBusy(false);
    }
  }

  async function continueWithGoogle() {
    setError(null);
    setNotice(null);
    if (!supabase) {
      setError("Authentication is not configured. Add the Supabase URL and publishable key before using Google sign-in.");
      return;
    }
    setBusy(true);
    try {
      const { error: authError } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: authCallbackUrl(safeNextPath()) },
      });
      if (authError) throw authError;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to start Google sign-in.");
      setBusy(false);
    }
  }

  return (
    <main className="container py-14 md:py-20">
      <Card className="mx-auto max-w-md overflow-hidden">
        <div className="h-1.5 bg-[#0f766e]" />
        <CardHeader className="space-y-2 px-7 pt-7">
          <div className="eyebrow">Dastak account</div>
          <CardTitle className="text-2xl text-[#102a43]">{isRegister ? "Create your account" : "Welcome back"}</CardTitle>
          <CardDescription>
            {isRegister
              ? "Save your conversations and keep useful opportunities close."
              : "Sign in to continue to your private Dastak workspace."}
          </CardDescription>
        </CardHeader>
        <CardContent className="px-7 pb-7">
          {!isSupabaseConfigured && (
            <Alert variant="warning" className="mb-4">
              Add <code>NEXT_PUBLIC_SUPABASE_URL</code> and <code>NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> to enable authentication.
            </Alert>
          )}
          <form className="space-y-4" onSubmit={submit}>
            {isRegister && (
              <div>
                <label htmlFor="display-name" className="mb-1.5 block text-sm font-medium">Name (optional)</label>
                <Input id="display-name" autoComplete="name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={120} />
              </div>
            )}
            <div>
              <label htmlFor="email" className="mb-1.5 block text-sm font-medium">Email</label>
              <Input id="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
            </div>
            <div>
              <label htmlFor="password" className="mb-1.5 block text-sm font-medium">Password</label>
              <Input id="password" type="password" autoComplete={isRegister ? "new-password" : "current-password"} required minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} />
            </div>
            {error && <Alert variant="destructive">{error}</Alert>}
            {notice && <Alert variant="success">{notice}</Alert>}
            <Button className="w-full" type="submit" disabled={busy || !isSupabaseConfigured}>
              {busy ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
            </Button>
          </form>
          {googleOAuthEnabled && (
            <>
              <div className="my-5 flex items-center gap-3 text-xs text-[#7b8794]" aria-hidden="true"><span className="h-px flex-1 bg-[#d9e8e5]" /><span>or continue with</span><span className="h-px flex-1 bg-[#d9e8e5]" /></div>
              <Button type="button" variant="outline" className="w-full" disabled={busy || !isSupabaseConfigured} onClick={continueWithGoogle}>
                <span aria-hidden="true" className="font-bold text-base text-[#4285f4]">G</span>
                Continue with Google
              </Button>
            </>
          )}
          {!isRegister && (
            <p className="mt-4 text-right text-sm">
              <Link href="/forgot-password" className="font-semibold text-[#0f766e] hover:underline">Forgot password?</Link>
            </p>
          )}
          <p className="mt-5 text-center text-sm text-[#52606d]">
            {isRegister ? "Already have an account? " : "New to Dastak? "}
            <Link href={isRegister ? "/login" : "/register"} className="font-semibold text-[#0f766e] hover:underline">
              {isRegister ? "Sign in" : "Create an account"}
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
