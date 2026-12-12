import Link from "next/link";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpenText,
  Check,
  CirclePlay,
  Compass,
  FileText,
  Globe2,
  Languages,
  LockKeyhole,
  MessageSquareText,
  ScanText,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { WatchIntroductionButton } from "@/components/introduction-video";

const steps = [
  {
    number: "01",
    title: "Bring the information",
    description:
      "Paste an SMS or announcement, or add a screenshot, image, or PDF that you want help understanding.",
    icon: MessageSquareText,
  },
  {
    number: "02",
    title: "Review what was read",
    description:
      "Check extracted text and correct it before asking Dastak to explain the details that matter to you.",
    icon: ScanText,
  },
  {
    number: "03",
    title: "Choose a next step",
    description:
      "See the key points, missing details, and references when available. Confirm important information with its source.",
    icon: Compass,
  },
];

const principles = [
  {
    title: "Clear about uncertainty",
    description:
      "An explanation should separate what a notice says from what still needs checking. Missing details should stay visible.",
    icon: ShieldCheck,
  },
  {
    title: "Careful with personal documents",
    description:
      "Uploads can contain sensitive information. Dastak is designed for private document handling, and common personal identifiers are masked before AI analysis when detected.",
    icon: LockKeyhole,
  },
  {
    title: "Independent by design",
    description:
      "Dastak is a citizen-assistance platform, not a government department. Always confirm eligibility, deadlines, and application steps with the issuing organization.",
    icon: Globe2,
  },
];

export default function Home() {
  return (
    <main className="overflow-hidden bg-[#f8f6f1] text-[#102a43]">
      <section
        aria-labelledby="hero-title"
        className="relative isolate border-b border-[#d9e8e5] bg-[radial-gradient(ellipse_at_84%_24%,rgba(15,118,110,0.12),transparent_34%),linear-gradient(135deg,#eef7f4_0%,#f8f6f1_62%)] py-14 sm:py-20 lg:py-24"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-20 top-1/4 h-80 w-80 rounded-full border border-[#b9d6d1]/60 sm:right-[-5rem] sm:h-[27rem] sm:w-[27rem]"
        />
        <div className="container relative grid items-center gap-12 lg:grid-cols-[0.94fr_1.06fr] lg:gap-10">
          <div className="max-w-2xl">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-[#b9d6d1] bg-white/80 px-3.5 py-2 text-xs font-bold tracking-wide text-[#0f766e] shadow-sm">
              <Sparkles aria-hidden="true" className="h-4 w-4" />
              INDEPENDENT CITIZEN ASSISTANCE
            </div>
            <h1
              id="hero-title"
              className="max-w-[13ch] text-4xl font-bold leading-[1.07] tracking-[-0.045em] text-[#102a43] sm:text-5xl lg:text-[3.65rem]"
            >
              Understand public information.
              <span className="mt-1 block text-[#0f766e]">Find your next step.</span>
            </h1>
            <p className="mt-6 max-w-xl text-base leading-7 text-[#52606d] sm:text-lg sm:leading-8">
              Dastak helps people in Pakistan make sense of public notices, SMS messages, and
              documents, then explore assistance opportunities with more clarity.
            </p>

            <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
              <Button asChild size="lg" className="h-12 px-6">
                <Link href="/ask-dastak">
                  Ask Dastak <ArrowRight aria-hidden="true" className="h-4 w-4" />
                </Link>
              </Button>
              <Button asChild variant="secondary" size="lg" className="h-12 px-6">
                <Link href="/discover">
                  Discover opportunities <ArrowUpRight aria-hidden="true" className="h-4 w-4" />
                </Link>
              </Button>
              <WatchIntroductionButton className="inline-flex min-h-12 items-center justify-center gap-2 rounded-md border border-[#b9d6d1] bg-white px-6 text-sm font-semibold text-[#0f766e] shadow-sm transition-colors hover:bg-[#eef7f4]">
                <CirclePlay aria-hidden="true" className="h-4 w-4" />
                Watch Introduction
              </WatchIntroductionButton>
            </div>

            <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs font-medium text-[#52606d] sm:text-sm">
              <span className="inline-flex items-center gap-2">
                <Check aria-hidden="true" className="h-4 w-4 text-[#0f766e]" />
                Explanations that show what is unknown
              </span>
              <span className="inline-flex items-center gap-2">
                <Check aria-hidden="true" className="h-4 w-4 text-[#0f766e]" />
                Explore by region
              </span>
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-[650px] lg:ml-auto">
            <div
              aria-hidden="true"
              className="absolute -inset-3 -rotate-2 rounded-[2rem] bg-[#dceee9] sm:-inset-5"
            />
            <div
              aria-label="Illustrative preview of the Ask Dastak workspace"
              className="relative overflow-hidden rounded-[1.6rem] border border-[#d9e8e5] bg-white shadow-[0_28px_80px_rgba(16,42,67,0.14)] sm:rounded-[2rem]"
            >
              <div className="flex items-center justify-between border-b border-[#e3eeeb] bg-white px-4 py-3.5 sm:px-6">
                <div className="flex items-center gap-2.5">
                  <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#e7f5f3] text-[#0f766e]">
                    <MessageSquareText aria-hidden="true" className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="m-0 text-sm font-bold text-[#102a43]">Ask Dastak</p>
                    <p className="m-0 text-[11px] text-[#667784]">Illustrative workspace preview</p>
                  </div>
                </div>
                <span className="rounded-full border border-[#d9e8e5] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#667784]">
                  New inquiry
                </span>
              </div>

              <div className="grid min-h-[320px] sm:grid-cols-[148px_1fr] sm:min-h-[370px]">
                <aside className="hidden border-r border-[#e3eeeb] bg-[#fbfcfb] p-4 sm:block">
                  <p className="mb-3 text-[10px] font-bold uppercase tracking-[0.13em] text-[#80909b]">
                    Workspace
                  </p>
                  <div className="flex items-center gap-2 rounded-xl bg-[#e7f5f3] px-2.5 py-2 text-xs font-semibold text-[#0f766e]">
                    <MessageSquareText aria-hidden="true" className="h-3.5 w-3.5" />
                    Ask Dastak
                  </div>
                  <p className="mb-1 mt-7 text-[10px] font-bold uppercase tracking-[0.13em] text-[#80909b]">
                    Conversations
                  </p>
                  <p className="text-[11px] leading-5 text-[#8a98a2]">
                    Your conversations appear here.
                  </p>
                </aside>

                <div className="flex min-w-0 flex-col p-4 sm:p-5">
                  <div className="mb-4 flex items-start justify-between gap-3">
                    <div>
                      <p className="m-0 text-sm font-bold text-[#102a43]">Start with a notice or a question</p>
                      <p className="mb-0 mt-1 text-xs text-[#667784]">Choose what you want help understanding.</p>
                    </div>
                    <span className="rounded-full bg-[#edf7f4] px-2.5 py-1 text-[10px] font-semibold text-[#0f766e]">
                      EN · اردو · پښتو
                    </span>
                  </div>

                  <div className="flex flex-1 flex-col justify-center rounded-2xl border border-dashed border-[#b9d6d1] bg-[#fbfdfc] p-5 text-center sm:p-7">
                    <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-[#e7f5f3] text-[#0f766e]">
                      <FileText aria-hidden="true" className="h-5 w-5" />
                    </span>
                    <p className="mb-0 mt-3 text-sm font-bold text-[#102a43]">Your source goes here</p>
                    <p className="mx-auto mb-0 mt-1 max-w-xs text-xs leading-5 text-[#667784]">
                      Paste a message or add a screenshot, image, or PDF. Review extracted text before analysis.
                    </p>
                    <div className="mx-auto mt-4 inline-flex items-center gap-2 rounded-full border border-[#d9e8e5] bg-white px-3 py-2 text-[11px] font-semibold text-[#52606d]">
                      <Upload aria-hidden="true" className="h-3.5 w-3.5 text-[#0f766e]" />
                      Add a document or paste text
                    </div>
                  </div>

                  <div className="mt-3 grid gap-3 sm:grid-cols-2">
                    <div className="rounded-xl bg-[#f5f8f7] p-3">
                      <p className="mb-1 text-[10px] font-bold uppercase tracking-[0.12em] text-[#80909b]">Explanation</p>
                      <p className="m-0 text-[11px] leading-4 text-[#667784]">Key details appear after you submit your source.</p>
                    </div>
                    <div className="rounded-xl bg-[#f5f8f7] p-3">
                      <p className="mb-1 text-[10px] font-bold uppercase tracking-[0.12em] text-[#80909b]">Sources</p>
                      <p className="m-0 text-[11px] leading-4 text-[#667784]">References are shown when available.</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div className="relative mt-4 flex items-center gap-2 text-xs text-[#52606d] sm:mt-5 sm:justify-end">
              <ShieldCheck aria-hidden="true" className="h-4 w-4 text-[#0f766e]" />
              <span>Designed for careful, source-aware explanations</span>
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="how-title" className="container py-16 sm:py-20">
        <div className="max-w-2xl">
          <p className="eyebrow">How Dastak works</p>
          <h2 id="how-title" className="mb-0 mt-3 text-3xl font-bold leading-tight tracking-[-0.035em] text-[#102a43] sm:text-4xl">
            From a confusing message to a clearer next step.
          </h2>
          <p className="mb-0 mt-4 text-base leading-7 text-[#52606d]">
            Keep the source in view. Dastak helps organize the information so you can decide what to check next.
          </p>
        </div>

        <ol className="mt-10 grid gap-4 md:grid-cols-3">
          {steps.map((step) => {
            const Icon = step.icon;
            return (
              <li key={step.number} className="rounded-[22px] border border-[#d9e8e5] bg-white p-6 shadow-[0_12px_36px_rgba(16,42,67,0.045)]">
                <div className="flex items-center justify-between">
                  <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#e7f5f3] text-[#0f766e]">
                    <Icon aria-hidden="true" className="h-5 w-5" />
                  </span>
                  <span className="text-xs font-bold tracking-[0.14em] text-[#94a4ad]">{step.number}</span>
                </div>
                <h3 className="mb-0 mt-6 text-lg font-bold text-[#102a43]">{step.title}</h3>
                <p className="mb-0 mt-2 text-sm leading-6 text-[#52606d]">{step.description}</p>
              </li>
            );
          })}
        </ol>
      </section>

      <section aria-labelledby="trust-title" className="border-y border-[#d9e8e5] bg-white py-16 sm:py-20">
        <div className="container grid gap-10 lg:grid-cols-[0.72fr_1.28fr] lg:gap-16">
          <div>
            <p className="eyebrow">Clarity with boundaries</p>
            <h2 id="trust-title" className="mb-0 mt-3 max-w-md text-3xl font-bold leading-tight tracking-[-0.035em] text-[#102a43] sm:text-4xl">
              Useful guidance should be honest about its limits.
            </h2>
            <p className="mb-0 mt-4 max-w-md text-sm leading-6 text-[#52606d]">
              Public assistance decisions matter. Dastak is built to explain information without pretending to make the decision for you.
            </p>
          </div>

          <div className="divide-y divide-[#e3eeeb]">
            {principles.map((principle) => {
              const Icon = principle.icon;
              return (
                <article key={principle.title} className="flex gap-4 py-5 first:pt-0 last:pb-0">
                  <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#edf7f4] text-[#0f766e]">
                    <Icon aria-hidden="true" className="h-5 w-5" />
                  </span>
                  <div>
                    <h3 className="mb-0 text-base font-bold text-[#102a43]">{principle.title}</h3>
                    <p className="mb-0 mt-1.5 text-sm leading-6 text-[#52606d]">{principle.description}</p>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      <section aria-labelledby="language-title" className="container py-16 sm:py-20">
        <div className="overflow-hidden rounded-[28px] border border-[#cfe3de] bg-[#eaf5f2] p-6 sm:p-9 lg:p-11">
          <div className="grid items-center gap-8 md:grid-cols-[1fr_auto]">
            <div className="max-w-2xl">
              <p className="eyebrow">Made for Pakistan</p>
              <h2 id="language-title" className="mb-0 mt-3 text-3xl font-bold leading-tight tracking-[-0.035em] text-[#102a43] sm:text-4xl">
                Public information should feel easier to read.
              </h2>
              <p className="mb-0 mt-4 text-sm leading-6 text-[#52606d] sm:text-base sm:leading-7">
                Dastak is designed for English, Urdu, and Pashto, with language choice and right-to-left reading in mind. Choose the language that helps you understand the information best.
              </p>
            </div>
            <div className="flex flex-wrap gap-2 md:max-w-[230px] md:justify-end" aria-label="Languages: English, Urdu, and Pashto">
              <span lang="en" className="rounded-full border border-[#b9d6d1] bg-white px-4 py-2.5 text-sm font-semibold text-[#102a43]">English</span>
              <span lang="ur" dir="rtl" className="rounded-full border border-[#b9d6d1] bg-white px-4 py-2.5 text-sm font-semibold text-[#102a43]">اردو</span>
              <span lang="ps" dir="rtl" className="rounded-full border border-[#b9d6d1] bg-white px-4 py-2.5 text-sm font-semibold text-[#102a43]">پښتو</span>
              <span className="inline-flex items-center gap-2 rounded-full bg-[#d5eae4] px-4 py-2.5 text-xs font-semibold text-[#0f766e]">
                <Languages aria-hidden="true" className="h-4 w-4" />
                Language-aware help
              </span>
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="discover-title" className="container pb-16 sm:pb-20">
        <div className="relative overflow-hidden rounded-[28px] bg-[#102a43] px-6 py-9 text-white sm:px-10 sm:py-11 lg:px-12">
          <div aria-hidden="true" className="absolute -right-14 -top-20 h-64 w-64 rounded-full border border-white/10 sm:-right-5 sm:h-80 sm:w-80" />
          <div className="relative flex flex-col gap-7 md:flex-row md:items-end md:justify-between">
            <div className="max-w-2xl">
              <p className="mb-0 text-xs font-bold uppercase tracking-[0.16em] text-[#8ce2d7]">A clearer starting point</p>
              <h2 id="discover-title" className="mb-0 mt-3 text-3xl font-bold leading-tight tracking-[-0.035em] sm:text-4xl">
                Bring a question. Leave with a better-informed next step.
              </h2>
              <p className="mb-0 mt-3 max-w-xl text-sm leading-6 text-[#d5e2e9]">
                Start with the notice you received, or browse opportunities that may be relevant to your region.
              </p>
            </div>
            <div className="flex shrink-0 flex-col gap-3 sm:flex-row">
              <Button asChild size="lg" className="h-12 bg-white px-5 text-[#102a43] hover:bg-[#eaf5f2]">
                <Link href="/ask-dastak">Ask Dastak <ArrowRight aria-hidden="true" className="h-4 w-4" /></Link>
              </Button>
              <Button asChild variant="outline" size="lg" className="h-12 border-white/30 px-5 text-white hover:bg-white/10">
                <Link href="/discover">Explore opportunities <BookOpenText aria-hidden="true" className="h-4 w-4" /></Link>
              </Button>
            </div>
          </div>
        </div>
      </section>

      <footer className="border-t border-[#d9e8e5] bg-[#f3f3ed]">
        <div className="container flex flex-col gap-5 py-7 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <Link href="/" className="inline-flex items-center gap-2 font-extrabold text-[#0f766e]" aria-label="Dastak home">
              <span className="text-xl" lang="ur" dir="rtl">دستک</span>
              <span className="text-sm tracking-[0.12em] text-[#102a43]">DASTAK</span>
            </Link>
            <p className="mb-0 mt-1 text-xs text-[#667784]">Independent citizen assistance for clearer public information.</p>
          </div>
          <nav aria-label="Footer navigation" className="flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium text-[#52606d]">
            <Link href="/ask-dastak" className="transition-colors hover:text-[#0f766e]">Ask Dastak</Link>
            <Link href="/discover" className="transition-colors hover:text-[#0f766e]">Discover opportunities</Link>
            <Link href="/dashboard" className="transition-colors hover:text-[#0f766e]">Dashboard</Link>
            <Link href="/help" className="transition-colors hover:text-[#0f766e]">Help</Link>
            <Link href="/privacy" className="transition-colors hover:text-[#0f766e]">Privacy</Link>
            <Link href="/terms" className="transition-colors hover:text-[#0f766e]">Terms</Link>
          </nav>
        </div>
      </footer>
    </main>
  );
}
