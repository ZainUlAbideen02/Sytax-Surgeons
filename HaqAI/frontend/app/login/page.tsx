import { Suspense } from "react";
import { AuthForm } from "@/components/auth/auth-form";

export default function LoginPage() {
  return <Suspense fallback={<main className="container py-16 text-sm text-[#52606d]">Loading sign in…</main>}><AuthForm mode="login" /></Suspense>;
}
