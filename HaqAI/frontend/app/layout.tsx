import { AuthProvider } from "@/components/auth/auth-provider";
import { QueryProvider } from "@/components/providers";
import { SiteHeader } from "@/components/site-header";
import { IntroductionVideoProvider } from "@/components/introduction-video";
import "./globals.css";

export const metadata = {
  title: "Dastak — Public help, made clearer",
  description: "An independent public assistance information platform for Pakistan.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const shell = (
    <AuthProvider>
      <QueryProvider>
        <IntroductionVideoProvider>
          <SiteHeader />
          {children}
        </IntroductionVideoProvider>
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
