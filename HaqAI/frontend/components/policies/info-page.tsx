import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

export function InfoPage({
  eyebrow,
  title,
  description,
  draft = false,
  children,
}: {
  eyebrow: string;
  title: string;
  description: string;
  draft?: boolean;
  children: ReactNode;
}) {
  return (
    <main className="container max-w-4xl space-y-7 py-10 md:py-14">
      <Button asChild variant="ghost" size="sm"><Link href="/"><ArrowLeft className="h-4 w-4" />Dastak home</Link></Button>
      <header className="rounded-[26px] bg-[#102a43] px-6 py-8 text-white md:px-9 md:py-10">
        <p className="mb-2 text-xs font-bold uppercase tracking-[0.14em] text-[#8ce2d7]">{eyebrow}</p>
        <h1 className="mb-0 mt-0 text-3xl font-bold tracking-tight md:text-4xl">{title}</h1>
        <p className="mb-0 mt-3 max-w-3xl text-sm leading-relaxed text-[#d9e8e5] md:text-base">{description}</p>
      </header>
      {draft && (
        <Alert variant="warning">
          Draft policy text — the Dastak owner should review and approve it before publication.
        </Alert>
      )}
      <div className="space-y-5">{children}</div>
    </main>
  );
}
