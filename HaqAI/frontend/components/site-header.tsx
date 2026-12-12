"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { LogOut, Menu, X } from "lucide-react";
import { useState } from "react";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { Button } from "@/components/ui/button";
import { WatchIntroductionButton } from "@/components/introduction-video";
import { supabase } from "@/lib/supabase";

export function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const { isLoaded, isSignedIn, user } = useSupabaseAuth();
  const router = useRouter();
  const name = [user?.user_metadata?.display_name, user?.user_metadata?.name, user?.email]
    .find((value): value is string => typeof value === "string" && value.length > 0);

  async function signOut() {
    if (!supabase) return;
    setSigningOut(true);
    setSignOutError(null);
    try {
      const { error } = await supabase.auth.signOut();
      if (error) throw error;
      setMenuOpen(false);
      router.push("/");
    } catch (cause) {
      setSignOutError(cause instanceof Error ? cause.message : "Unable to sign out.");
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <header className="sticky top-0 z-30 border-b border-[#d9e8e5] bg-[#f8f6f1]/95 backdrop-blur-md">
      <div className="container flex h-[74px] items-center justify-between gap-4">
        <Link href="/" className="flex items-center gap-2 font-extrabold text-[#0f766e]" aria-label="Dastak home">
          <span className="text-2xl">دستک</span>
          <span className="text-base tracking-[0.1em] text-[#102a43]">DASTAK</span>
        </Link>

        <nav aria-label="Main navigation" className="hidden items-center gap-5 text-sm font-medium text-[#102a43] lg:flex">
          <Link href="/ask-dastak" className="transition-colors hover:text-[#0f766e]">Ask Dastak</Link>
          <Link href="/discover" className="transition-colors hover:text-[#0f766e]">Discover schemes</Link>
          <Link href="/dashboard" className="transition-colors hover:text-[#0f766e]">Dashboard</Link>
          <Link href="/help" className="transition-colors hover:text-[#0f766e]">Help</Link>
          <WatchIntroductionButton className="font-semibold transition-colors hover:text-[#0f766e]" />
          {isLoaded && (isSignedIn ? (
            <div className="flex items-center gap-3">
              {name && <span className="max-w-36 truncate text-xs text-[#52606d]" title={name}>{name}</span>}
              <Button type="button" variant="secondary" size="sm" onClick={signOut} disabled={signingOut}>
                <LogOut className="mr-1.5 h-4 w-4" />{signingOut ? "Signing out…" : "Sign out"}
              </Button>
              {signOutError && <span role="alert" className="text-xs text-red-700">{signOutError}</span>}
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Button asChild variant="secondary" size="sm"><Link href="/login">Sign in</Link></Button>
              <Button asChild size="sm"><Link href="/register">Create account</Link></Button>
            </div>
          ))}
        </nav>

        <button
          type="button"
          className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg p-2 text-[#102a43] lg:hidden"
          aria-label={menuOpen ? "Close navigation" : "Open navigation"}
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((prev) => !prev)}
        >
          {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {menuOpen && (
        <div className="border-t border-[#d9e8e5] bg-[#f8f6f1] px-4 py-4 lg:hidden">
          <nav aria-label="Mobile navigation" className="flex flex-col gap-3 text-sm font-medium">
            <Link href="/ask-dastak" onClick={() => setMenuOpen(false)}>Ask Dastak</Link>
            <Link href="/discover" onClick={() => setMenuOpen(false)}>Discover schemes</Link>
            <Link href="/dashboard" onClick={() => setMenuOpen(false)}>Dashboard</Link>
            <Link href="/help" onClick={() => setMenuOpen(false)}>Help and contact</Link>
            <WatchIntroductionButton onClick={() => setMenuOpen(false)} className="min-h-11 self-start text-left font-semibold text-[#0f766e]" />
            {isLoaded && (isSignedIn ? (
              <div className="flex flex-col items-start gap-2 border-t border-[#d9e8e5] pt-3">
                {name && <span className="max-w-full truncate text-xs text-[#52606d]">{name}</span>}
                <Button type="button" variant="secondary" size="sm" onClick={signOut} disabled={signingOut}>
                  <LogOut className="mr-1.5 h-4 w-4" />{signingOut ? "Signing out…" : "Sign out"}
                </Button>
                {signOutError && <span role="alert" className="text-xs text-red-700">{signOutError}</span>}
              </div>
            ) : (
              <div className="flex gap-2 border-t border-[#d9e8e5] pt-3">
                <Button asChild variant="secondary" size="sm"><Link href="/login" onClick={() => setMenuOpen(false)}>Sign in</Link></Button>
                <Button asChild size="sm"><Link href="/register" onClick={() => setMenuOpen(false)}>Create account</Link></Button>
              </div>
            ))}
          </nav>
        </div>
      )}
    </header>
  );
}
