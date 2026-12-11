import { ClerkProvider } from "@clerk/nextjs";
import { QueryProvider } from "@/components/providers";
import { SiteHeader } from "@/components/site-header";
import "./globals.css";

export const metadata = {
  title: "Dastak — Public help, made clearer",
  description: "An independent public assistance information platform for Pakistan.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const publishableKey = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?.trim() || "";
  const clerkEnabled = Boolean(publishableKey);

  const shell = (
    <QueryProvider>
      <SiteHeader clerkEnabled={clerkEnabled} />
      {children}
      <footer className="mt-20 border-t border-[#d9e8e5] py-8 text-xs text-[#52606d]">
        <div className="container flex flex-wrap justify-between gap-4">
          <span>© {new Date().getFullYear()} Dastak</span>
          <span>Independent information platform · Built for public benefit</span>
        </div>
      </footer>
    </QueryProvider>
  );

  return (
    <html lang="en">
      <body>
        {clerkEnabled ? (
          <ClerkProvider
            publishableKey={publishableKey}
            signInUrl="/login"
            signUpUrl="/register"
            afterSignOutUrl="/"
          >
            {shell}
          </ClerkProvider>
        ) : (
          shell
        )}
      </body>
    </html>
  );
}
