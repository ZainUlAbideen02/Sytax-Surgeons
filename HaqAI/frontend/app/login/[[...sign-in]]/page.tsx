import { SignIn } from "@clerk/nextjs";
import Link from "next/link";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function LoginPage() {
  const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?.trim());

  return (
    <main className="container flex min-h-[70vh] flex-col items-center justify-center py-12">
      <div className="mb-6 text-center">
        <div className="eyebrow">Dastak account</div>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-[#102a43]">
          Sign in to Dastak
        </h1>
        <p className="mt-2 text-sm text-[#52606d]">
          Access Ask Dastak, upload citizen documents securely, and manage your preferences.
        </p>
      </div>

      {clerkEnabled ? (
        <SignIn
          path="/login"
          routing="path"
          signUpUrl="/register"
          fallbackRedirectUrl="/ask-dastak"
        />
      ) : (
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle>Clerk authentication required</CardTitle>
            <CardDescription>
              Authentication is managed by Clerk. No local password login is used.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Alert variant="warning">
              Set <code>NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY</code> and{" "}
              <code>CLERK_SECRET_KEY</code> in your frontend environment variables to enable sign
              in.
            </Alert>
            <Link href="/" className="text-sm font-semibold text-[#0f766e] hover:underline">
              ← Back to home
            </Link>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
