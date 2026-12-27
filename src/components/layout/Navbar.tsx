'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  UserRound,
  Menu,
  X,
  LogOut,
  LayoutDashboard,
  Mic,
  BookOpen,
  BarChart3,
  ShieldCheck,
  UserPlus,
  LogIn,
  Layers,
} from 'lucide-react';
import { useAppStore } from '@/lib/store';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { setAuthToken } from '@/services/http/client';
import { httpAuthService } from '@/services/http/auth';
import { toast } from 'sonner';
import { IS_MOCK_MODE } from '@/lib/runtime-mode';

const SECTION_LINKS = [
  { id: 'home', label: 'Home', href: '/' },
  { id: 'about', label: 'About Us', href: '/#about' },
  { id: 'contact', label: 'Contact Us', href: '/#contact' },
] as const;

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeSection, setActiveSection] = useState<string>('home');
  const onHome = pathname === '/';
  const {
    currentUser,
    isAuthenticated,
    openAuthModal,
    loginAsGuest,
    clearAuthSession,
  } = useAppStore();

  // Scroll-spy: highlight the public section currently under the sticky header.
  useEffect(() => {
    if (!onHome) return;
    const ids = ['home', 'about', 'contact'];
    const sections = ids
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => el !== null);
    if (sections.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]) setActiveSection(visible[0].target.id);
      },
      { rootMargin: '-45% 0px -50% 0px', threshold: [0, 0.25, 0.5, 1] },
    );
    sections.forEach((s) => observer.observe(s));
    return () => observer.disconnect();
  }, [onHome]);

  const handleTryCourtly = () => {
    if (IS_MOCK_MODE) loginAsGuest();
    router.push('/dashboard');
    setMobileMenuOpen(false);
  };

  const handleOpenAuth = (mode: 'login' | 'register' | 'admin') => {
    openAuthModal(mode);
    setMobileMenuOpen(false);
  };

  const handleSignOut = () => {
    const finish = () => {
      setAuthToken(null);
      clearAuthSession();
      if (IS_MOCK_MODE) loginAsGuest();
      router.push('/');
    };
    if (IS_MOCK_MODE) {
      finish();
      return;
    }
    void httpAuthService.logout().then(finish).catch((error: unknown) => {
      toast.error(error instanceof Error ? error.message : 'Unable to end the server session. Please retry.');
    });
  };

  // Smooth in-page scroll for section anchors while on the home route.
  const handleSectionNav = useCallback(
    (event: React.MouseEvent, link: (typeof SECTION_LINKS)[number]) => {
      setMobileMenuOpen(false);
      if (!onHome) return; // let the <Link> navigate to /#id
      event.preventDefault();
      const target =
        link.id === 'home' ? document.body : document.getElementById(link.id);
      if (link.id === 'home') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else {
        target?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
      setActiveSection(link.id);
    },
    [onHome],
  );

  const isSectionActive = (id: string) =>
    onHome && activeSection === id;

  return (
    <header className={`sticky top-0 z-40 w-full border-b border-[#F1F2F3] bg-white/90 backdrop-blur-md font-ui ${onHome ? 'marketing-nav' : ''}`}>
      <div className="marketing-nav-inner mx-auto flex h-[72px] max-w-[1280px] items-center justify-between px-5 sm:px-8">

        {/* ── Left: Logo & Wordmark ── */}
        <div className="marketing-nav-brand flex items-center gap-10">
          <Link href="/" className="group flex items-center gap-2.5 lg:relative lg:left-3" aria-label="Courtly home">
            <span className="marketing-nav-mark flex h-8 w-8 items-center justify-center rounded-[7px] bg-[#142A33] text-white transition-colors group-hover:bg-[#203D47]">
              <span className="flex h-4 w-4 items-center justify-center rounded-[4px] border-[1.5px] border-white/90">
                <span className="h-1.5 w-1.5 rounded-[1.5px] border-[1.5px] border-white/90" />
              </span>
            </span>
            <span className="marketing-nav-wordmark font-editorial text-[24px] font-semibold leading-none tracking-tight text-[#141719]">
              courtly<span className="text-[#47765E]">.</span>
            </span>
          </Link>

          {/* ── Centre navigation ── */}
          <nav className="marketing-nav-links hidden items-center gap-7 md:flex">
            {SECTION_LINKS.map((link) => (
              <Link
                key={link.id}
                href={link.href}
                onClick={(e) => handleSectionNav(e, link)}
                aria-current={isSectionActive(link.id) ? 'true' : undefined}
                className="marketing-nav-link py-1 text-[15px] transition-colors"
              >
                <span
                  className={
                    isSectionActive(link.id)
                      ? 'font-medium text-[#141719]'
                      : 'text-[#59636A] hover:text-[#141719]'
                  }
                >
                  {link.label}
                </span>
              </Link>
            ))}
            <Link
              href="/subscription"
              onClick={() => setMobileMenuOpen(false)}
              className="marketing-nav-link py-1 text-[15px] transition-colors"
            >
              <span
                className={
                  pathname === '/subscription'
                    ? 'font-medium text-[#141719]'
                    : 'text-[#59636A] hover:text-[#141719]'
                }
              >
                Subscription
              </span>
            </Link>
          </nav>
        </div>

        {/* ── Right Side Controls ── */}
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={handleTryCourtly}
            className="marketing-nav-cta hidden items-center justify-center rounded-[7px] bg-[#142A33] px-4 py-2 text-center text-[14px] font-medium text-white transition-colors duration-200 hover:bg-[#203D47] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#142A33]/30 focus-visible:ring-offset-2 sm:inline-flex"
          >
            Try Courtly
          </button>

          {/* Account Menu Dropdown (preserved behaviour) */}
          <div className="marketing-nav-account">
          <DropdownMenu>
            <DropdownMenuTrigger
              className="inline-flex items-center justify-center rounded-[7px] border border-[#E5E7E9] p-2 text-[#59636A] transition-colors hover:bg-[#FAFAF9] hover:text-[#141719] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#142A33]/20"
              aria-label="Account menu"
            >
              {isAuthenticated && currentUser ? (
                <div className="flex items-center gap-2">
                  <Avatar className="h-6 w-6 border border-[#E5E7E9]">
                    <AvatarFallback className="bg-[#FAFAF9] text-[10px] font-semibold text-[#142A33]">
                      {currentUser.fullName
                        .split(' ')
                        .map((n) => n[0])
                        .join('')
                        .toUpperCase()}
                    </AvatarFallback>
                  </Avatar>
                  <span className="hidden max-w-[100px] truncate text-xs font-medium text-[#141719] lg:inline-block">
                    {currentUser.fullName.split(' ')[0]}
                  </span>
                </div>
              ) : (
                <UserRound className="h-4 w-4" />
              )}
            </DropdownMenuTrigger>

            <DropdownMenuContent align="end" className="w-56 border border-[#E5E7E9] bg-white p-1.5 shadow-lg">
              {isAuthenticated && currentUser ? (
                <>
                  <DropdownMenuLabel className="px-2.5 py-2">
                    <div className="flex flex-col space-y-0.5">
                      <p className="truncate text-xs font-semibold text-[#141719]">{currentUser.fullName}</p>
                      <p className="truncate text-[11px] text-[#59636A]">{currentUser.email}</p>
                      <span className="mt-1 inline-block text-[10px] font-medium uppercase tracking-wider text-[#47765E]">
                        {currentUser.role === 'administrator' ? 'Administrator' : currentUser.levelTitle || 'Not available yet'}
                      </span>
                    </div>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator className="my-1 bg-[#E5E7E9]" />
                  <DropdownMenuItem onClick={() => router.push('/dashboard')} className="cursor-pointer py-2 text-xs">
                    <LayoutDashboard className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Dashboard
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/courtroom')} className="cursor-pointer py-2 text-xs">
                    <Mic className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Virtual Courtroom
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/workspace')} className="cursor-pointer py-2 text-xs">
                    <BookOpen className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Legal Workspace
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/performance')} className="cursor-pointer py-2 text-xs">
                    <BarChart3 className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    My Performance
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/history')} className="cursor-pointer py-2 text-xs">
                    <Layers className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Hearing History
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/progress')} className="cursor-pointer py-2 text-xs">
                    <BarChart3 className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Learning Progress
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/certificates')} className="cursor-pointer py-2 text-xs">
                    <ShieldCheck className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Certificates
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push('/profile')} className="cursor-pointer py-2 text-xs">
                    <UserRound className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Profile &amp; Settings
                  </DropdownMenuItem>
                  {currentUser.role === 'administrator' && <DropdownMenuItem onClick={() => router.push('/admin')} className="cursor-pointer py-2 text-xs text-[#47765E]"><ShieldCheck className="mr-2 h-3.5 w-3.5" />Admin Dashboard</DropdownMenuItem>}
                  <DropdownMenuSeparator className="my-1 bg-[#E5E7E9]" />
                  <DropdownMenuItem onClick={handleSignOut} className="cursor-pointer py-2 text-xs text-destructive focus:text-destructive">
                    <LogOut className="mr-2 h-3.5 w-3.5" />
                    Log Out
                  </DropdownMenuItem>
                </>
              ) : (
                <>
                  <DropdownMenuLabel className="px-2.5 py-1.5 text-xs font-normal text-[#59636A]">
                    Account Access
                  </DropdownMenuLabel>
                  <DropdownMenuItem onClick={() => handleOpenAuth('register')} className="cursor-pointer py-2 text-xs font-medium">
                    <UserPlus className="mr-2 h-3.5 w-3.5 text-[#47765E]" />
                    Create Account
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleOpenAuth('login')} className="cursor-pointer py-2 text-xs">
                    <LogIn className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Student Login
                  </DropdownMenuItem>
                  <DropdownMenuSeparator className="my-1 bg-[#E5E7E9]" />
                  <DropdownMenuItem onClick={() => handleOpenAuth('admin')} className="cursor-pointer py-2 text-xs text-[#59636A] hover:text-[#141719]">
                    <ShieldCheck className="mr-2 h-3.5 w-3.5 text-[#59636A]" />
                    Admin Login
                  </DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
          </div>

          {/* Mobile Menu Toggle */}
          <button
            type="button"
            className="marketing-nav-toggle inline-flex items-center justify-center rounded-[7px] p-2 text-[#59636A] transition-colors hover:bg-[#FAFAF9] hover:text-[#141719] md:hidden"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-label="Toggle menu"
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* ── Mobile Navigation Drawer ── */}
      {mobileMenuOpen && (
        <div className="border-t border-[#E5E7E9] bg-white px-5 py-5 shadow-sm md:hidden">
          <nav className="flex flex-col space-y-1 text-sm font-medium">
            {SECTION_LINKS.map((link) => (
              <Link
                key={link.id}
                href={link.href}
                onClick={(e) => handleSectionNav(e, link)}
                className={`rounded-md px-3 py-2 ${
                  isSectionActive(link.id)
                    ? 'bg-[#FAFAF9] text-[#141719]'
                    : 'text-[#59636A] hover:bg-[#FAFAF9]'
                }`}
              >
                {link.label}
              </Link>
            ))}
            <Link
              href="/subscription"
              onClick={() => setMobileMenuOpen(false)}
              className="rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"
            >
              Subscription
            </Link>

            {isAuthenticated && currentUser && (
              <div className="space-y-1 border-t border-[#E5E7E9] pt-2">
                <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-[#59636A]">Practice Portal</p>
                <Link href="/dashboard" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><LayoutDashboard className="h-4 w-4" />Dashboard</Link>
                <Link href="/courtroom" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><Mic className="h-4 w-4" />Virtual Courtroom</Link>
                <Link href="/workspace" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><BookOpen className="h-4 w-4" />Legal Workspace</Link>
                <Link href="/performance" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><BarChart3 className="h-4 w-4" />My Performance</Link>
                <Link href="/history" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><Layers className="h-4 w-4" />Hearing History</Link>
                <Link href="/progress" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><BarChart3 className="h-4 w-4" />Progress</Link>
                <Link href="/certificates" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><ShieldCheck className="h-4 w-4" />Certificates</Link>
                <Link href="/profile" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#59636A] hover:bg-[#FAFAF9]"><UserRound className="h-4 w-4" />Profile &amp; Settings</Link>
                {currentUser.role === 'administrator' && <Link href="/admin" onClick={() => setMobileMenuOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-[#47765E] hover:bg-[#FAFAF9]"><ShieldCheck className="h-4 w-4" />Admin Dashboard</Link>}
              </div>
            )}
          </nav>

          <div className="flex flex-col gap-2 border-t border-[#E5E7E9] pt-4">
            <button
              type="button"
              onClick={handleTryCourtly}
              className="w-full rounded-[7px] bg-[#142A33] px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#203D47]"
            >
              Try Courtly
            </button>
            {!isAuthenticated ? (
              <div className="grid grid-cols-2 gap-2">
                <Button variant="outline" size="sm" onClick={() => handleOpenAuth('login')} className="text-xs">
                  Student Login
                </Button>
                <Button variant="outline" size="sm" onClick={() => handleOpenAuth('register')} className="text-xs">
                  Create Account
                </Button>
              </div>
            ) : (
              <Button variant="outline" size="sm" onClick={handleSignOut} className="w-full text-xs text-destructive">
                Log Out
              </Button>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
