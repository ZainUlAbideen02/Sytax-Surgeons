"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";

export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!supabase) {
      setError("Authentication is not configured. Add the Supabase URL and publishable key to the frontend environment.");
      return;
    }
    setBusy(true);
    try {
      const { error: authError } = await supabase.auth.resetPasswordForEmail(email.trim(), {
        redirectTo: `${window.location.origin}/auth/callback?next=/password-reset`,
      });
      if (authError) throw authError;
      setSent(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to send a reset email.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Reset your password" description="We’ll email you a secure link to choose a new password.">
      {!isSupabaseConfigured && <ConfigAlert />}
      {sent ? (
        <Alert variant="success">If an account matches that email, a password reset link is on its way.</Alert>
      ) : (
        <form className="space-y-4" onSubmit={submit}>
          <label htmlFor="reset-email" className="mb-1.5 block text-sm font-medium">Email</label>
          <Input id="reset-email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          {error && <Alert variant="destructive">{error}</Alert>}
          <Button className="w-full" type="submit" disabled={busy || !isSupabaseConfigured}>{busy ? "Sending…" : "Send reset link"}</Button>
        </form>
      )}
      <p className="mt-5 text-center text-sm"><Link href="/login" className="font-semibold text-[#0f766e] hover:underline">Back to sign in</Link></p>
    </AuthCard>
  );
}

export function SetNewPasswordForm() {
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [complete, setComplete] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!supabase) {
      setError("Authentication is not configured. Add the Supabase URL and publishable key to the frontend environment.");
      return;
    }
    if (password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const { error: authError } = await supabase.auth.updateUser({ password });
      if (authError) throw authError;
      setComplete(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to update your password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Choose a new password" description="Use at least 8 characters for your new password.">
      {!isSupabaseConfigured && <ConfigAlert />}
      {complete ? (
        <div className="space-y-4">
          <Alert variant="success">Your password has been updated.</Alert>
          <Button asChild className="w-full"><Link href="/login">Continue to sign in</Link></Button>
        </div>
      ) : (
        <form className="space-y-4" onSubmit={submit}>
          <div><label htmlFor="new-password" className="mb-1.5 block text-sm font-medium">New password</label><Input id="new-password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} /></div>
          <div><label htmlFor="confirm-password" className="mb-1.5 block text-sm font-medium">Confirm password</label><Input id="confirm-password" type="password" autoComplete="new-password" required minLength={8} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></div>
          {error && <Alert variant="destructive">{error}</Alert>}
          <Button className="w-full" type="submit" disabled={busy || !isSupabaseConfigured}>{busy ? "Updating…" : "Update password"}</Button>
        </form>
      )}
    </AuthCard>
  );
}

function AuthCard({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  return (
    <main className="container py-14 md:py-20">
      <Card className="mx-auto max-w-md overflow-hidden">
        <div className="h-1.5 bg-[#0f766e]" />
        <CardHeader className="space-y-2 px-7 pt-7"><div className="eyebrow">Dastak account</div><CardTitle className="text-2xl text-[#102a43]">{title}</CardTitle><CardDescription>{description}</CardDescription></CardHeader>
        <CardContent className="px-7 pb-7">{children}</CardContent>
      </Card>
    </main>
  );
}

function ConfigAlert() {
  return <Alert variant="warning" className="mb-4">Add <code>NEXT_PUBLIC_SUPABASE_URL</code> and <code>NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> to enable authentication.</Alert>;
}
