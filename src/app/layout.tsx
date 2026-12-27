import type { Metadata } from "next";
import { connection } from "next/server";
import { Inter, Newsreader } from "next/font/google";
import "./globals.css";
// The nonce CSP blocks the inline styles Sonner injects, so serve its stylesheet from this origin.
import "sonner/dist/styles.css";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { AuthModal } from "@/components/auth/AuthModal";
import { AuthSessionBootstrap } from "@/components/auth/AuthSessionBootstrap";
import { OnboardingModal } from "@/components/auth/OnboardingModal";
import { TransferSessionModal } from "@/components/auth/TransferSessionModal";
import { EvidenceViewerModal } from "@/components/legal/EvidenceViewerModal";
import { CaseFileModal } from "@/components/legal/CaseFileModal";
import { Toaster } from "sonner";

// Self-hosted at build time by next/font (served from this origin), so the
// nonce CSP's `font-src 'self'` is satisfied with no external runtime request.
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});
const newsreader = Newsreader({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  style: ["normal", "italic"],
  variable: "--font-newsreader",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Courtly — Practice law before you practice law",
  description: "AI-Powered Virtual Legal Practice Environment for law students, aspiring advocates, and legal educators. Voice simulations, judicial rubrics, and statutory research.",
};

async function DynamicRequestContent({ children }: { children: React.ReactNode }) {
  await connection();
  return (
    <>
      <AuthSessionBootstrap />
      <Navbar />
      <div className="flex-1 flex flex-col">{children}</div>
      <Footer />

      {/* Global Modals & Notifications */}
      <AuthModal />
      <OnboardingModal />
      <TransferSessionModal />
      <EvidenceViewerModal />
      <CaseFileModal />

      <Toaster position="top-right" richColors />
    </>
  );
}

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  await connection();
  return (
    <html
      lang="en"
      className={`h-full antialiased ${inter.variable} ${newsreader.variable}`}
    >
      <body className="min-h-full flex flex-col font-sans bg-background text-foreground">
        <DynamicRequestContent>{children}</DynamicRequestContent>
      </body>
    </html>
  );
}
