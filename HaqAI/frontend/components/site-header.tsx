"use client";

import Link from "next/link";
import { Show, UserButton } from "@clerk/nextjs";
import { Menu, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";

export function SiteHeader({ clerkEnabled }: { clerkEnabled: boolean }) {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <header className="sticky top-0 z-30 border-b border-[#d9e8e5] bg-[#f8f6f1]/95 backdrop-blur-md">
      <div className="container flex h-[74px] items-center justify-between gap-4">
        <Link href="/" className="flex items-center gap-2 font-extrabold text-[#0f766e]">
          <span className="text-2xl">دستک</span>
          <span className="text-base tracking-[0.1em] text-[#102a43]">DASTAK</span>
        </Link>

        <nav className="hidden items-center gap-6 text-sm font-medium text-[#102a43] md:flex">
          <Link href="/ask-dastak" className="transition-colors hover:text-[#0f766e]">
            Ask Dastak
          </Link>
          <Link href="/discover" className="transition-colors hover:text-[#0f766e]">
            Discover schemes
          </Link>
          <Link href="/dashboard" className="transition-colors hover:text-[#0f766e]">
            Dashboard
          </Link>

          {clerkEnabled ? (
            <>
              <Show when="signed-out">
                <div className="flex items-center gap-2">
                  <Button asChild variant="secondary" size="sm">
                    <Link href="/login">Sign in</Link>
                  </Button>
                  <Button asChild size="sm">
                    <Link href="/register">Create account</Link>
                  </Button>
                </div>
              </Show>
              <Show when="signed-in">
                <UserButton />
              </Show>
            </>
          ) : (
            <Button asChild variant="secondary" size="sm">
              <Link href="/login">Auth setup</Link>
            </Button>
          )}
        </nav>

        <button
          type="button"
          className="inline-flex items-center justify-center rounded-lg p-2 text-[#102a43] md:hidden"
          aria-label="Toggle navigation"
          onClick={() => setMenuOpen((prev) => !prev)}
        >
          {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {menuOpen && (
        <div className="border-t border-[#d9e8e5] bg-[#f8f6f1] px-4 py-4 md:hidden">
          <div className="flex flex-col gap-3 text-sm font-medium">
            <Link href="/ask-dastak" onClick={() => setMenuOpen(false)}>
              Ask Dastak
            </Link>
            <Link href="/discover" onClick={() => setMenuOpen(false)}>
              Discover schemes
            </Link>
            <Link href="/dashboard" onClick={() => setMenuOpen(false)}>
              Dashboard
            </Link>
            {clerkEnabled ? (
              <>
                <Show when="signed-out">
                  <div className="flex gap-2 pt-2">
                    <Button asChild variant="secondary" size="sm">
                      <Link href="/login" onClick={() => setMenuOpen(false)}>
                        Sign in
                      </Link>
                    </Button>
                    <Button asChild size="sm">
                      <Link href="/register" onClick={() => setMenuOpen(false)}>
                        Create account
                      </Link>
                    </Button>
                  </div>
                </Show>
                <Show when="signed-in">
                  <div className="pt-2">
                    <UserButton />
                  </div>
                </Show>
              </>
            ) : (
              <Link href="/login" onClick={() => setMenuOpen(false)}>
                Auth setup
              </Link>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
