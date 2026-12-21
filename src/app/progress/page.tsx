'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { StudentNavigation } from '@/components/layout/StudentNavigation';
import { useAppStore } from '@/lib/store';
import { httpPerformanceService } from '@/services/http/performance';
import type { BackendUserProgress } from '@/services/http/performance';
import type { BackendSessionHistoryRecord } from '@/services/interfaces';

function isComparableComplete(record: BackendSessionHistoryRecord): boolean {
  return record.status === 'COMPLETED' && !record.completed_early && record.assessment_coverage === 8 && record.scored_criteria_count === 8 && record.overall_score !== null && record.passed !== null;
}

export default function ProgressPage() {
  const { currentUser, isAuthenticated, isGuestMode, isAuthInitialized, openAuthModal } = useAppStore();
  const [progress, setProgress] = useState<BackendUserProgress | null>(null);
  const [history, setHistory] = useState<BackendSessionHistoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const isAdmin = currentUser.role === 'administrator';
  useEffect(() => {
    if (!isAuthInitialized || !isAuthenticated || isGuestMode) return;
    let active = true;
    const refresh = async () => {
      await Promise.resolve();
      if (!active) return;
      setLoading(true);
      setError(null);
      setProgress(null);
      setHistory([]);
      try {
        const [savedProgress, savedHistory] = await Promise.all([
          httpPerformanceService.getProgress(),
          httpPerformanceService.getUserSessions(),
        ]);
        if (active) { setProgress(savedProgress); setHistory(savedHistory); }
      } catch (loadError: unknown) {
        if (active) setError(loadError instanceof Error ? loadError.message : 'Saved learning progress could not be loaded.');
      } finally {
        if (active) setLoading(false);
      }
    };
    void refresh();
    return () => { active = false; };
  }, [currentUser.id, isAuthInitialized, isAuthenticated, isGuestMode]);

  const levelActivity = useMemo(() => [1, 2, 3, 4, 5].map((level) => {
    const attempts = history.filter((record) => record.level_number === level);
    return {
      level,
      attempted: attempts.length,
      completed: attempts.filter((record) => record.status === 'COMPLETED' && !record.completed_early).length,
      early: attempts.filter((record) => record.completed_early).length,
      inProgress: attempts.filter((record) => record.status === 'IN_PROGRESS').length,
    };
  }), [history]);

  const comparableDevelopment = useMemo(() => {
    const grouped = new Map<string, BackendSessionHistoryRecord[]>();
    for (const record of history.filter(isComparableComplete)) {
      grouped.set(record.case_slug, [...(grouped.get(record.case_slug) || []), record]);
    }
    return Array.from(grouped.entries()).flatMap(([caseSlug, records]) => {
      const ordered = records.sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
      if (ordered.length < 2) return [];
      return [{ caseSlug, previous: ordered[ordered.length - 2], current: ordered[ordered.length - 1] }];
    });
  }, [history]);

  if (!isAuthInitialized) return <main className="mx-auto max-w-6xl p-8">Checking your account…</main>;
  if (!isAuthenticated || isGuestMode) return <main className="mx-auto max-w-5xl space-y-5 px-4 py-16 text-center"><h1 className="font-serif text-3xl">Personal progress</h1><p className="text-muted-foreground">Sign in to view account-bound progress. Guest practice does not alter academic records.</p><Button onClick={() => openAuthModal('login')}>Student login</Button></main>;

  const attempted = history.length;
  const completed = history.filter((record) => record.status === 'COMPLETED' && !record.completed_early).length;
  const early = history.filter((record) => record.completed_early).length;
  const isEmpty = !loading && history.length === 0;
  return <main className="mx-auto min-h-screen max-w-6xl space-y-6 px-4 py-8 text-foreground sm:px-6">
    <header><p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">{currentUser.fullName}</p><h1 className="mt-2 font-serif text-3xl">Learning progress</h1><p className="mt-1 text-sm text-muted-foreground">Progress records practice and assessment activity. Subscription access is managed separately.</p></header>
    <StudentNavigation administrator={isAdmin} />
    {error && <p role="alert" className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive">{error}</p>}
    {loading ? <p className="text-sm text-muted-foreground">Loading saved progress…</p> : progress && <>
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[['Hearings attempted', attempted], ['Completed hearings', completed], ['Ended early', early], ['Levels passed', progress.overall.levels_passed]].map(([label, value]) => <article key={String(label)} className="rounded-xl border border-border bg-card p-4"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-2 text-2xl font-semibold">{value}</p></article>)}
      </section>
      {isEmpty && <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Your saved progress starts with your first registered hearing</h2><p className="mt-1 text-sm text-muted-foreground">No hearings or scores have been recorded yet. Level 1 and Level 2 are independently available on Free; Levels 3–5 require active Pro access.</p><Link href="/dashboard#case-library" className="mt-3 inline-block text-sm text-primary underline">Open the case library</Link></section>}
      <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Practice activity by difficulty</h2><div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">{progress.levels.map((item) => { const activity = levelActivity.find((row) => row.level === item.level_number); return <article key={item.level_number} className="rounded-lg border border-border/70 p-3"><h3 className="font-medium">Level {item.level_number}</h3><p className="mt-1 text-xs text-muted-foreground">{item.status} · {item.attempts} eligible progress attempt(s)</p><p className="mt-2 text-sm">{activity?.attempted || 0} hearings</p><p className="text-xs text-muted-foreground">{activity?.completed || 0} complete · {activity?.early || 0} early · {activity?.inProgress || 0} in progress</p><p className="mt-2 text-sm">{item.best_score === null ? 'No eligible best score' : `Best eligible score: ${item.best_score}%`}</p><p className="mt-1 text-xs text-muted-foreground">{item.unlocked ? 'Available on your current plan' : 'Pro access required'}</p></article>; })}</div></section>
      <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Comparable performance history</h2>{comparableDevelopment.length ? <div className="mt-3 space-y-3">{comparableDevelopment.map(({ caseSlug, previous, current }) => <article key={caseSlug} className="rounded-lg border border-border/70 p-3"><h3 className="text-sm font-medium">{current.case_title || caseSlug}</h3><p className="mt-1 text-sm">Earlier complete report: {previous.overall_score}% · Latest complete report: {current.overall_score}% · Change: {Number(current.overall_score) - Number(previous.overall_score) > 0 ? '+' : ''}{Number(current.overall_score) - Number(previous.overall_score)} points</p><p className="mt-1 text-xs text-muted-foreground">Only complete, eight-of-eight numeric assessments for the same case are compared.</p><Link className="mt-2 inline-block text-xs underline" href={`/performance?sessionId=${current.session_id}`}>Open latest report</Link></article>)}</div> : <p className="mt-2 text-sm text-muted-foreground">Comparable improvement appears after at least two complete, fully scored reports for the same case. Partial and early assessments are not presented as improvement.</p>}</section>
      <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Certificate eligibility</h2><p className="mt-2 text-sm">{progress.overall.certificate_eligible ? 'The backend confirms you meet the current certificate rules.' : 'Not currently eligible. The backend requires all five levels passed with a best score for each and an average of at least 90%.'}</p><Link href="/certificates" className="mt-3 inline-block text-sm text-primary underline">Review certificates and eligibility</Link></section>
      <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Recent academic activity</h2>{history.length ? <ul className="mt-2 divide-y divide-border">{history.slice(0, 10).map((record) => <li key={record.session_id} className="flex flex-wrap justify-between gap-2 py-3 text-sm"><span>{record.case_title || record.case_slug} · Level {record.level_number} · {record.completed_early ? 'Ended early' : record.status}</span><span>{record.scored_criteria_count}/8 criteria scored{record.overall_score === null ? '' : ` · ${record.overall_score}%`}</span></li>)}</ul> : <p className="mt-2 text-sm text-muted-foreground">No saved activity yet.</p>}</section>
    </>}
  </main>;
}
