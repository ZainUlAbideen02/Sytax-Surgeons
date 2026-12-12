"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowRight, CirclePlay, X } from "lucide-react";
import { Button } from "@/components/ui/button";

const STORAGE_KEY = "dastak:introduction-complete:v1";
const VIDEO_PATH = "/videos/dastak-intro.mp4";
const POSTER_PATH = "/videos/dastak-intro-poster.jpg";
const CAPTIONS_PATH = "/videos/dastak-intro-en.vtt";

interface IntroContextValue {
  openIntroduction: () => void;
}

const IntroContext = createContext<IntroContextValue | null>(null);

export function IntroductionVideoProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [videoReady, setVideoReady] = useState(false);
  const [videoMissing, setVideoMissing] = useState(false);
  const [watched, setWatched] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const dialogRef = useRef<HTMLElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const firstVisitChecked = useRef(false);

  const openIntroduction = useCallback(() => {
    setVideoReady(false);
    setVideoMissing(false);
    setWatched(false);
    setOpen(true);
  }, []);

  const finishIntroduction = useCallback(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, "1");
    } catch {
      // Keep this preference local and non-sensitive; blocked storage is tolerated.
    }
    setOpen(false);
    setVideoReady(false);
    setWatched(false);
  }, []);

  useEffect(() => {
    if (!pathname || pathname.startsWith("/auth/") || firstVisitChecked.current) return;
    firstVisitChecked.current = true;
    let shouldOpen = false;
    try {
      shouldOpen = window.localStorage.getItem(STORAGE_KEY) !== "1";
    } catch {
      // A browser with blocked storage still receives onboarding for this visit.
      shouldOpen = true;
    }
    if (!shouldOpen) return;
    const timer = window.setTimeout(() => setOpen(true), 0);
    return () => window.clearTimeout(timer);
  }, [pathname]);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    const previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    document.body.style.overflow = "hidden";
    window.requestAnimationFrame(() => closeButtonRef.current?.focus());
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        finishIntroduction();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), video[controls], [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable?.length) {
        event.preventDefault();
        closeButtonRef.current?.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
      previouslyFocused?.focus();
    };
  }, [open, finishIntroduction]);

  function loadAndPlay() {
    setVideoMissing(false);
    setVideoReady(true);
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        const video = videoRef.current;
        if (!video) return;
        void video.play().catch(() => {
          // Native controls remain available; playback never starts with sound automatically.
        });
      });
    });
  }

  function replayIntroduction() {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = 0;
    setWatched(false);
    void video.play().catch(() => {
      // Native controls remain available if the browser blocks scripted playback.
    });
  }

  const context = useMemo(() => ({ openIntroduction }), [openIntroduction]);

  return (
    <IntroContext.Provider value={context}>
      {children}
      {open && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center overflow-y-auto bg-[#071a2b]/80 p-2 backdrop-blur-sm sm:p-5" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) finishIntroduction(); }}>
          <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="intro-title" aria-describedby="intro-description" className="my-auto flex max-h-[calc(100dvh-1rem)] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-white/20 bg-[#f8f6f1] shadow-2xl sm:max-h-[calc(100dvh-2.5rem)] sm:rounded-[28px]">
            <div className="flex shrink-0 justify-end bg-[#f8f6f1] px-2 pt-2">
              <button ref={closeButtonRef} type="button" onClick={finishIntroduction} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-full bg-white/95 text-[#102a43] shadow" aria-label="Close introduction">
                <X aria-hidden="true" className="h-5 w-5" />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
              <div className="grid items-center gap-0 lg:grid-cols-[1fr_0.34fr]">
              <div className="min-w-0 bg-[#0a2033]">
                {videoReady && !videoMissing ? (
                  <video
                    ref={videoRef}
                    className="block aspect-video max-h-[68vh] w-full bg-black object-contain sm:max-h-[72vh]"
                    controls
                    playsInline
                    preload="none"
                    poster={POSTER_PATH}
                    onEnded={() => setWatched(true)}
                    onError={() => setVideoMissing(true)}
                  >
                    <source src={VIDEO_PATH} type="video/mp4" />
                    <track kind="captions" src={CAPTIONS_PATH} srcLang="en" label="English captions" default />
                  </video>
                ) : (
                  <div className="relative flex aspect-video w-full items-center justify-center overflow-hidden bg-[radial-gradient(ellipse_at_82%_22%,rgba(15,118,110,.45),transparent_42%),linear-gradient(135deg,#0a2033,#123d50)] px-5 text-center text-white">
                    {!videoMissing && <Image src={POSTER_PATH} alt="Dastak introduction video preview" fill sizes="(max-width: 1024px) 100vw, 60vw" className="object-contain opacity-75" onError={() => setVideoMissing(true)} />}
                    <div className="relative z-[1] flex max-w-md flex-col items-center gap-3">
                      <CirclePlay aria-hidden="true" className="h-12 w-12 text-[#8ce2d7]" />
                      <p className="m-0 text-lg font-bold">{videoMissing ? "The introduction video is not available right now." : "See how Dastak helps with public information."}</p>
                      {!videoMissing && <Button type="button" onClick={loadAndPlay} className="min-h-12 bg-[#0f766e] px-6 text-white hover:bg-[#0d655f]">Play introduction <CirclePlay aria-hidden="true" className="h-4 w-4" /></Button>}
                    </div>
                  </div>
                )}
              </div>
              <div className="space-y-4 p-5 sm:p-7 lg:p-6">
                <div>
                  <p className="eyebrow">Welcome to Dastak</p>
                  <h2 id="intro-title" className="mb-0 mt-2 text-2xl font-bold tracking-tight text-[#102a43]">Understand the notice. Find a next step.</h2>
                  <p id="intro-description" className="mb-0 mt-2 text-sm leading-6 text-[#52606d]">Dastak explains Pakistani public-service messages and helps you find source-backed programme information.</p>
                </div>
                <ul className="m-0 list-disc space-y-2 pl-5 text-sm leading-5 text-[#334e68]">
                  <li>Paste an SMS or upload a screenshot or PDF.</li>
                  <li>Review the extracted text and OCR notes.</li>
                  <li>Read an explanation and automatic public-source research.</li>
                  <li>Check eligible programmes, official links, steps, and deadlines when confirmed.</li>
                  <li>Browse opportunities in Discover Schemes.</li>
                </ul>
                <p className="m-0 text-[11px] leading-4 text-[#7b8794]">Dastak is an independent information service. Confirm decisions and application details with the responsible department.</p>
              </div>
              </div>
            </div>
            <div className="flex shrink-0 flex-col gap-2 border-t border-[#d9e2ec] bg-[#f8f6f1] p-3 sm:flex-row sm:flex-wrap sm:justify-end">
              {watched ? (
                <>
                  <Button type="button" variant="secondary" className="min-h-11" onClick={replayIntroduction}><CirclePlay aria-hidden="true" className="h-4 w-4" />Replay video</Button>
                  <Button type="button" className="min-h-11" onClick={finishIntroduction}>Continue to Dastak <ArrowRight aria-hidden="true" className="h-4 w-4" /></Button>
                </>
              ) : (
                <Button type="button" variant="secondary" className="min-h-11" onClick={finishIntroduction}>Skip introduction</Button>
              )}
              <Button asChild variant="outline" className="min-h-11" onClick={finishIntroduction}><Link href="/register">Create account</Link></Button>
              <Button asChild variant="ghost" className="min-h-11" onClick={finishIntroduction}><Link href="/login">Sign in</Link></Button>
            </div>
          </section>
        </div>
      )}
    </IntroContext.Provider>
  );
}

export function WatchIntroductionButton({ className = "", children = "Watch Introduction", onClick }: { className?: string; children?: ReactNode; onClick?: () => void }) {
  const context = useContext(IntroContext);
  if (!context) return null;
  return <button type="button" onClick={() => { context.openIntroduction(); onClick?.(); }} className={className}>{children}</button>;
}
