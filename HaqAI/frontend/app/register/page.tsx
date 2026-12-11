import { Suspense } from "react";
import { AuthForm } from "@/components/auth/auth-form";

export default function RegisterPage() {
  return <Suspense fallback={<main className="container py-16 text-sm text-[#52606d]">Loading registration…</main>}><AuthForm mode="register" /></Suspense>;
}
