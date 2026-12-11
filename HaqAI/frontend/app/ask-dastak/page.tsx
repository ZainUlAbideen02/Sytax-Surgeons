"use client";

import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";
import { AskDastakWorkspace } from "@/components/ask-dastak/ask-dastak-workspace";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { isSupabaseConfigured } from "@/lib/supabase";

function ProtectedAskDastak() {
  const { isLoaded, isSignedIn } = useSupabaseAuth();

  if (!isLoaded) {
    return (
      <main className="container py-16">
        <div className="flex items-center gap-2 text-sm text-[#52606d]">
          <Loader2 className="h-4 w-4 animate-spin" /> Checking authentication...
        </div>
      </main>
    );
  }

  if (!isSignedIn) {
    return (
      <main className="container py-16">
        <Card className="mx-auto max-w-lg">
          <CardHeader>
            <CardTitle>{isSupabaseConfigured ? "Sign in to use Ask Dastak" : "Authentication setup required"}</CardTitle>
            <CardDescription>
              {isSupabaseConfigured
                ? "Your uploaded documents and conversation history are isolated to your verified account."
                : "Add the Supabase URL and publishable key to enable protected document and conversation access."}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex gap-3">
            <Button asChild>
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild variant="secondary">
              <Link href="/register">Create account</Link>
            </Button>
          </CardContent>
        </Card>
      </main>
    );
  }

  return (
    <Suspense
      fallback={
        <main className="container py-16 text-sm text-[#52606d]">Loading Ask Dastak...</main>
      }
    >
      <AskDastakWorkspace />
    </Suspense>
  );
}

export default function AskDastakPage() {
  return <ProtectedAskDastak />;
}
