import type { Metadata } from "next";
import { connection } from "next/server";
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
      className="h-full antialiased"
    >
      <body className="min-h-full flex flex-col font-sans bg-background text-foreground">
        <DynamicRequestContent>{children}</DynamicRequestContent>
      </body>
    </html>
  );
}
