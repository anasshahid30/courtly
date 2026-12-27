'use client';

import React from 'react';
import Link from 'next/link';

export function Footer() {
  return (
    <footer className="w-full border-t border-[#E5E7E9] bg-[#FAFAF9] font-ui text-[#59636A]">
      <div className="mx-auto max-w-[1280px] px-5 py-12 sm:px-8">

        {/* Top row */}
        <div className="flex flex-col gap-8 border-b border-[#E5E7E9] pb-8 md:flex-row md:items-start md:justify-between">
          <div className="max-w-sm space-y-3">
            <Link href="/" className="flex items-center gap-2.5" aria-label="Courtly home">
              <span className="flex h-7 w-7 items-center justify-center rounded-[6px] bg-[#142A33] text-white">
                <span className="flex h-3 w-3 items-center justify-center rounded-[2px] border-[1.5px] border-white/90">
                  <span className="h-[3px] w-[3px] rounded-[1px] bg-white/90" />
                </span>
              </span>
              <span className="font-editorial text-[19px] font-semibold tracking-tight text-[#141719]">
                courtly<span className="text-[#47765E]">.</span>
              </span>
            </Link>
            <p className="text-[13px] leading-relaxed text-[#59636A]">
              A virtual legal practice environment for Pakistan&apos;s business law, where students
              build advocacy skills through realistic AI-powered courtroom simulations.
            </p>
          </div>

          <nav className="grid grid-cols-2 gap-x-12 gap-y-2.5 text-[13px] sm:grid-cols-3">
            <Link href="/" className="transition-colors hover:text-[#141719]">Home</Link>
            <Link href="/#about" className="transition-colors hover:text-[#141719]">About Us</Link>
            <Link href="/#contact" className="transition-colors hover:text-[#141719]">Contact</Link>
            <Link href="/subscription" className="transition-colors hover:text-[#141719]">Subscription</Link>
            <Link href="/dashboard" className="transition-colors hover:text-[#141719]">Dashboard</Link>
            <Link href="/courtroom" className="transition-colors hover:text-[#141719]">Courtroom</Link>
          </nav>
        </div>

        {/* Legal row */}
        <div className="flex flex-col gap-4 pt-6 text-[12px] md:flex-row md:items-center md:justify-between">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
            <Link href="/#" className="transition-colors hover:text-[#141719]">Privacy Policy</Link>
            <span className="text-[#E5E7E9]">|</span>
            <Link href="/#" className="transition-colors hover:text-[#141719]">Terms of Service</Link>
            <span className="text-[#E5E7E9]">|</span>
            <Link href="/#" className="transition-colors hover:text-[#141719]">Academic Integrity</Link>
          </div>
          <p className="text-[12px] text-[#59636A]">© 2026 Courtly. All rights reserved.</p>
        </div>

        <p className="mt-4 text-[12px] leading-relaxed text-[#59636A]/80">
          Educational simulation with fictional cases. Courtly is a training platform and does not
          provide legal advice or representation. Apply jurisdiction-specific rules only from
          verified legal sources.
        </p>
      </div>
    </footer>
  );
}
