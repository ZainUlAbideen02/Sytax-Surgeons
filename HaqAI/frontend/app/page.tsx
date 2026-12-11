import Link from "next/link";
import { ArrowRight, ArrowUpRight, FileSearch, ShieldCheck } from "lucide-react";

const features = [
  {
    title: "Ask Dastak",
    text: "Upload an image, screenshot, or PDF, paste an SMS, or ask a question in Urdu, Pashto, or English.",
    href: "/ask-dastak",
    icon: "01",
  },
  {
    title: "Discover schemes",
    text: "Explore public opportunities by region and category without confusing jargon or unverified promises.",
    href: "/discover",
    icon: "02",
  },
];

export default function Home() {
  return (
    <main>
      <section className="bg-[linear-gradient(135deg,#e7f5f3_0%,#f8f6f1_58%)] py-16 md:py-24">
        <div className="container grid items-center gap-10 lg:grid-cols-[1.15fr_0.85fr]">
          <div>
            <div className="eyebrow">Public help, made clearer</div>
            <h1 className="my-4 text-4xl font-bold leading-[1.05] tracking-[-0.04em] text-[#102a43] sm:text-5xl lg:text-6xl">
              A simpler way to find your next step.
            </h1>
            <p className="max-w-xl text-lg leading-relaxed text-[#52606d]">
              Dastak helps people in Pakistan understand public assistance notices, SMS alerts,
              scholarships, and official documents — with clarity, privacy, and transparent AI
              explanations.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link className="btn btn-primary" href="/ask-dastak">
                Ask Dastak <ArrowRight className="ml-2 h-4 w-4" />
              </Link>
              <Link className="btn btn-secondary" href="/discover">
                Explore opportunities
              </Link>
            </div>
            <div className="mt-8 flex flex-wrap gap-5 text-sm text-[#52606d]">
              <span>● English</span>
              <span>● اردو</span>
              <span>● پښتو</span>
            </div>
          </div>

          <div className="card bg-[#102a43] p-7 text-white lg:rotate-1">
            <div className="flex items-center justify-between text-xs uppercase tracking-[0.12em] text-[#b9d6d1]">
              <span>Dastak guide</span>
              <span>Phase 2</span>
            </div>
            <div className="my-8 flex items-center gap-3 text-[#8ce2d7]">
              <FileSearch className="h-10 w-10" />
              <ShieldCheck className="h-10 w-10" />
            </div>
            <h2 className="m-0 text-2xl font-bold">Information you can act on.</h2>
            <p className="mt-3 text-sm leading-relaxed text-[#d9e8e5]">
              We extract text from your uploaded notices and explain what the document actually
              says, what details are uncertain, and what steps to verify next.
            </p>
          </div>
        </div>
      </section>

      <section className="container py-16">
        <div className="eyebrow">Start here</div>
        <h2 className="mb-8 mt-3 text-3xl font-bold text-[#102a43]">Two ways to get unstuck.</h2>
        <div className="grid gap-5 md:grid-cols-2">
          {features.map((item) => (
            <Link className="card block p-7 transition-transform hover:-translate-y-1" key={item.title} href={item.href}>
              <div className="flex justify-between font-extrabold text-[#0f766e]">
                <span>{item.icon}</span>
                <ArrowUpRight className="h-5 w-5" />
              </div>
              <h3 className="mb-2 mt-8 text-2xl font-bold text-[#102a43]">{item.title}</h3>
              <p className="m-0 text-sm leading-relaxed text-[#52606d]">{item.text}</p>
            </Link>
          ))}
        </div>
      </section>

      <section className="container pb-12">
        <div className="card flex flex-wrap items-center justify-between gap-5 p-7">
          <div>
            <div className="eyebrow">Your context matters</div>
            <h3 className="my-2 text-xl font-bold text-[#102a43]">
              Where are you exploring from?
            </h3>
            <p className="m-0 text-sm text-[#52606d]">
              Save your province or territory in your dashboard so Ask Dastak keeps your regional
              context in mind.
            </p>
          </div>
          <Link className="btn btn-secondary" href="/dashboard">
            Set region in Dashboard
          </Link>
        </div>
      </section>
    </main>
  );
}
