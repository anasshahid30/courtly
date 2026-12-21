'use client';

import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { StudentNavigation } from '@/components/layout/StudentNavigation';
import { useAppStore } from '@/lib/store';
import { httpCertificateService } from '@/services/http/certificate';
import { httpPerformanceService } from '@/services/http/performance';
import type { CertificateRecord } from '@/types';
import type { BackendUserProgress } from '@/services/http/performance';

export default function CertificatesPage() {
  const { currentUser, isAuthenticated, isGuestMode, isAuthInitialized, openAuthModal } = useAppStore();
  const [certificates, setCertificates] = useState<CertificateRecord[]>([]);
  const [progress, setProgress] = useState<BackendUserProgress | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [verificationCode, setVerificationCode] = useState('');
  const [verificationResult, setVerificationResult] = useState<CertificateRecord | null>(null);
  const isAdmin = currentUser.role === 'administrator';

  const load = useCallback(async () => {
    if (!isAuthenticated || isGuestMode) { setLoading(false); return; }
    setLoading(true); setError(null);
    try {
      const [items, currentProgress] = await Promise.all([httpCertificateService.getMine(), httpPerformanceService.getProgress()]);
      setCertificates(items); setProgress(currentProgress);
    } catch (loadError) { setError(loadError instanceof Error ? loadError.message : 'Certificate records could not be loaded.'); }
    finally { setLoading(false); }
  }, [isAuthenticated, isGuestMode]);
  useEffect(() => {
    if (isAuthInitialized) void Promise.resolve().then(() => load());
  }, [isAuthInitialized, load]);

  const claim = async () => {
    setSaving(true); setError(null);
    try { await httpCertificateService.claim(); await load(); }
    catch (claimError) { setError(claimError instanceof Error ? claimError.message : 'The certificate was not issued.'); }
    finally { setSaving(false); }
  };

  const verify = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setVerificationResult(null); setError(null);
    try { setVerificationResult(await httpCertificateService.verify(verificationCode.trim())); }
    catch (verifyError) { setError(verifyError instanceof Error ? verifyError.message : 'Certificate verification failed.'); }
  };

  if (!isAuthInitialized) return <main className="mx-auto max-w-6xl p-8">Checking your account…</main>;
  if (!isAuthenticated || isGuestMode) return <main className="mx-auto max-w-5xl space-y-5 px-4 py-16 text-center"><h1 className="font-serif text-3xl">Certificates</h1><p className="text-muted-foreground">Certificate claims require a registered account. Guest practice never issues academic certificates.</p><Button onClick={() => openAuthModal('login')}>Student login</Button></main>;

  const eligible = Boolean(progress?.overall.certificate_eligible);
  return <main className="mx-auto min-h-screen max-w-6xl space-y-6 px-4 py-8 text-foreground sm:px-6">
    <header><p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">Academic credentials</p><h1 className="mt-2 font-serif text-3xl">Certificates</h1><p className="mt-1 text-sm text-muted-foreground">Subscription access and certificate eligibility are separate. Pro access alone does not earn a certificate.</p></header>
    <StudentNavigation administrator={isAdmin} />
    {error && <p role="alert" className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive">{error}</p>}
    {loading ? <p className="text-sm text-muted-foreground">Loading certificate records…</p> : <>
      <section className="rounded-xl border border-border bg-card p-5">
        <h2 className="font-semibold">Eligibility requirements</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground"><li>All five levels must have a valid passed result.</li><li>Each level must have a saved best score.</li><li>The average of the five best scores must be at least 90%.</li><li>Early-ended, partial, failed, unavailable, guest, or subscription-only activity does not qualify.</li></ul>
        <p className="mt-3 text-sm">{eligible ? 'Eligible: the backend confirms all current requirements.' : 'Not eligible yet. Progress and scores are read from saved backend records.'}</p>
        {progress && <p className="mt-1 text-xs text-muted-foreground">Levels passed: {progress.overall.levels_passed}/5.</p>}
        {eligible && certificates.length === 0 && <Button className="mt-4" disabled={saving} onClick={() => void claim()}>{saving ? 'Issuing…' : 'Claim eligible certificate'}</Button>}
      </section>
      <section className="space-y-3"><h2 className="font-serif text-xl font-semibold">Earned certificates</h2>{certificates.length ? certificates.map((certificate) => <article key={certificate.id} className="rounded-xl border border-primary/30 bg-card p-5"><div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs uppercase tracking-wide text-primary">Verified academic credential</p><h3 className="mt-1 font-serif text-2xl">{certificate.title}</h3><p className="mt-1 text-sm">Issued to {certificate.recipientName || currentUser.fullName}</p></div><span className="rounded-full bg-primary/10 px-3 py-1 text-xs text-primary">{certificate.status}</span></div><div className="mt-4 grid gap-2 text-sm sm:grid-cols-2"><p>Certified average: {certificate.assessmentScore}%</p><p>Issue date: {certificate.issueDate ? new Date(certificate.issueDate).toLocaleString() : 'Unavailable'}</p><p>Verification ID: <code>{certificate.verificationId}</code></p><p>Verification status: Issued</p></div><div className="mt-4 flex flex-wrap gap-2"><Button variant="outline" onClick={() => window.print()}>Print / Save as PDF</Button><a href="#certificate-verification" className="inline-flex items-center rounded-md border border-border px-3 py-2 text-sm">Open verification section</a></div></article>) : <p className="rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground">No certificate has been issued to this account. Eligibility is checked from persisted assessment progress.</p>}</section>
    </>}
    <section id="certificate-verification" className="scroll-mt-6 rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Verify a certificate</h2><p className="mt-1 text-sm text-muted-foreground">Enter the unique verification identifier. Public verification returns the recipient name, score, issue date and status without exposing the recipient’s email.</p><form className="mt-3 flex flex-wrap gap-2" onSubmit={(event) => void verify(event)}><Input aria-label="Certificate verification identifier" value={verificationCode} onChange={(event) => setVerificationCode(event.target.value)} placeholder="Verification ID" required /><Button type="submit">Verify</Button></form>{verificationResult && <div role="status" className="mt-4 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4 text-sm"><p className="font-semibold">Certificate verified</p><p>{verificationResult.recipientName} · {verificationResult.assessmentScore}% · {verificationResult.issueDate ? new Date(verificationResult.issueDate).toLocaleDateString() : 'Date unavailable'}</p><p>Verification ID: <code>{verificationResult.verificationId}</code></p></div>}</section>
  </main>;
}
