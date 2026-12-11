"use client";

import { useAuth } from "@clerk/nextjs";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";
import { AskDastakWorkspace } from "@/components/ask-dastak/ask-dastak-workspace";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

function ProtectedAskDastak() {
  const { isLoaded, isSignedIn } = useAuth();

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
            <CardTitle>Sign in to use Ask Dastak</CardTitle>
            <CardDescription>
              Your uploaded documents and conversation history are isolated to your verified
              account.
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
  const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?.trim());
  if (!clerkEnabled) {
    return (
      <main className="container py-16">
        <Alert variant="warning">
          Clerk authentication is not configured. Set{" "}
          <code>NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY</code> and <code>CLERK_SECRET_KEY</code> to
          enable Ask Dastak.
        </Alert>
      </main>
    );
  }
  return <ProtectedAskDastak />;
}
