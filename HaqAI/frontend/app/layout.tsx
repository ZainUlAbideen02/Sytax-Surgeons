import { AuthProvider } from "@/components/auth/auth-provider";
import { QueryProvider } from "@/components/providers";
import { SiteHeader } from "@/components/site-header";
import "./globals.css";

export const metadata = {
  title: "Dastak — Public help, made clearer",
  description: "An independent public assistance information platform for Pakistan.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const shell = (
    <AuthProvider>
      <QueryProvider>
        <SiteHeader />
        {children}
      </QueryProvider>
    </AuthProvider>
  );

  return (
    <html lang="en">
      <body>
        {shell}
      </body>
    </html>
  );
}
