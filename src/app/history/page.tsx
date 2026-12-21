'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { StudentNavigation } from '@/components/layout/StudentNavigation';
import { useAppStore } from '@/lib/store';
import { httpCourtroomService, httpPerformanceService, simulationService } from '@/services';
import type { BackendSessionHistoryRecord } from '@/services/interfaces';

export default function HearingHistoryPage() {
  const router = useRouter();
  const { currentUser, isAuthenticated, isGuestMode, isAuthInitialized, openAuthModal, setActiveSession, setActiveSimulation, setActiveCaseFile, startCourtroomSession, resetCourtroomSession } = useAppStore();
  const [records, setRecords] = useState<BackendSessionHistoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const [level, setLevel] = useState('');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [transcript, setTranscript] = useState<{ sessionId: number; rows: Awaited<ReturnType<typeof httpCourtroomService.getTranscript>> } | null>(null);
  const [actionId, setActionId] = useState<number | null>(null);
  const isAdmin = currentUser.role === 'administrator';

  const loadHistory = useCallback(async () => {
    if (!isAuthenticated || isGuestMode) { setRecords([]); setLoading(false); return; }
    setLoading(true);
    setError(null);
    try { setRecords(await httpPerformanceService.getUserSessions()); }
    catch (loadError) { setError(loadError instanceof Error ? loadError.message : 'Hearing history could not be loaded.'); }
    finally { setLoading(false); }
  }, [isAuthenticated, isGuestMode]);

  useEffect(() => {
    if (isAuthInitialized) void Promise.resolve().then(() => loadHistory());
  }, [isAuthInitialized, loadHistory]);

  const visibleRecords = useMemo(() => records.filter((record) => {
    const haystack = `${record.case_title || ''} ${record.case_slug}`.toLowerCase();
    if (query && !haystack.includes(query.toLowerCase())) return false;
    if (level && String(record.level_number) !== level) return false;
    if (status === 'early' && !record.completed_early) return false;
    if (status === 'in_progress' && record.status !== 'IN_PROGRESS') return false;
    if (status === 'completed' && (record.status !== 'COMPLETED' || record.completed_early)) return false;
    const date = record.created_at ? new Date(record.created_at).toISOString().slice(0, 10) : '';
    if (fromDate && date < fromDate) return false;
    if (toDate && date > toDate) return false;
    return true;
  }), [records, query, level, status, fromDate, toDate]);

  const resume = async (record: BackendSessionHistoryRecord) => {
    setActionId(record.session_id); setError(null);
    try {
      const restored = await httpCourtroomService.getSession(String(record.session_id));
      if (!restored) throw new Error('This hearing is no longer available to resume.');
      const scenario = await simulationService.getSimulationById(record.case_slug);
      const caseFile = await simulationService.getCaseFile(record.case_slug, String(record.session_id));
      if (!scenario || !caseFile) throw new Error('The saved case could not be restored.');
      setActiveSimulation(scenario); setActiveCaseFile(caseFile); setActiveSession(restored);
      startCourtroomSession(record.case_slug, restored);
      router.push('/courtroom');
    } catch (resumeError) { setError(resumeError instanceof Error ? resumeError.message : 'The hearing could not be resumed.'); }
    finally { setActionId(null); }
  };

  const practiceAgain = async (record: BackendSessionHistoryRecord) => {
    setActionId(record.session_id); setError(null);
    try {
      const scenario = await simulationService.getSimulationById(record.case_slug);
      if (!scenario) throw new Error('This case is no longer available.');
      const selectedSide = record.student_role?.toLowerCase().includes('defendant') ? 'defendant_counsel' : 'plaintiff_counsel';
      const session = await httpCourtroomService.createSession(record.case_slug, selectedSide, scenario.difficulty);
      const caseFile = await simulationService.getCaseFile(record.case_slug, session.id);
      if (!caseFile) throw new Error('Case materials are unavailable under your current subscription.');
      setActiveSimulation(scenario); setActiveCaseFile(caseFile); setActiveSession(session);
      resetCourtroomSession(); startCourtroomSession(record.case_slug, session);
      router.push('/courtroom');
    } catch (practiceError) { setError(practiceError instanceof Error ? practiceError.message : 'Practice could not be started.'); }
    finally { setActionId(null); }
  };

  const retryEvaluation = async (record: BackendSessionHistoryRecord) => {
    setActionId(record.session_id); setError(null);
    try {
      await httpCourtroomService.completeSession(String(record.session_id));
      await loadHistory();
    } catch (retryError) { setError(retryError instanceof Error ? retryError.message : 'Evaluation could not be retried. Existing saved work remains unchanged.'); }
    finally { setActionId(null); }
  };

  const showTranscript = async (sessionId: number) => {
    setActionId(sessionId); setError(null);
    try { setTranscript({ sessionId, rows: await httpCourtroomService.getTranscript(String(sessionId)) }); }
    catch (transcriptError) { setError(transcriptError instanceof Error ? transcriptError.message : 'Transcript could not be loaded.'); }
    finally { setActionId(null); }
  };

  if (!isAuthInitialized) return <main className="mx-auto max-w-5xl p-8">Checking your account…</main>;
  if (!isAuthenticated || isGuestMode) return <main className="mx-auto max-w-5xl space-y-5 px-4 py-16 text-center"><h1 className="font-serif text-3xl">Saved hearing history</h1><p className="text-muted-foreground">Sign in with a registered account to view private hearing history. Guest activity remains separate.</p><Button onClick={() => openAuthModal('login')}>Student login</Button></main>;

  return <main className="mx-auto min-h-screen max-w-6xl space-y-6 px-4 py-8 text-foreground sm:px-6">
    <header><p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">{currentUser.fullName}</p><h1 className="mt-2 font-serif text-3xl">Hearing history</h1><p className="mt-1 text-sm text-muted-foreground">Saved hearings are tied to your account and survive sign out and sign in.</p></header>
    <StudentNavigation administrator={isAdmin} />
    <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" aria-label="Hearing history filters">
      <Input aria-label="Search cases" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search case" />
      <select aria-label="Filter level" className="rounded-md border border-input bg-background px-3 text-sm" value={level} onChange={(event) => setLevel(event.target.value)}><option value="">All levels</option>{[1,2,3,4,5].map((item) => <option key={item} value={item}>Level {item}</option>)}</select>
      <select aria-label="Filter hearing status" className="rounded-md border border-input bg-background px-3 text-sm" value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="early">Ended early</option></select>
      <Input aria-label="From date" type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} />
      <Input aria-label="To date" type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} />
    </section>
    {error && <p role="alert" className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive">{error}</p>}
    {loading ? <p className="text-sm text-muted-foreground">Loading saved hearings…</p> : visibleRecords.length ? <section className="space-y-3">{visibleRecords.map((record) => {
      const completed = record.status === 'COMPLETED' && !record.completed_early;
      const reportAvailable = record.assessment_available || record.completed_early;
      const evaluationStatus = record.scored_criteria_count === 8 ? record.completed_early ? 'Provisional score' : 'Complete score' : record.assessment_available ? `Partial · ${record.assessment_coverage}/8 criteria` : completed ? 'Unavailable' : 'Not started';
      return <article key={record.session_id} className="rounded-xl border border-border bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-4"><div><h2 className="font-semibold">{record.case_title || record.case_slug}</h2><p className="mt-1 text-sm text-muted-foreground">Level {record.level_number} · {record.student_role || 'Student role unavailable'} · {record.created_at ? new Date(record.created_at).toLocaleString() : 'Date unavailable'}</p></div><div className="text-right"><p className="text-sm font-medium">{record.completed_early ? 'Ended early' : record.status.replaceAll('_', ' ')}</p><p className="text-xs text-muted-foreground">Last stage: {Math.min((record.current_stage ?? 0) + 1, 6)} of 6</p></div></div>
        <div className="mt-3 flex flex-wrap gap-4 text-sm"><span>Evaluation: {evaluationStatus}</span><span>{record.overall_score === null ? 'No overall score' : `${record.overall_score}%${record.passed === null ? '' : record.passed ? ' · Passed' : ' · Not passed'}`}</span></div>
        <div className="mt-4 flex flex-wrap gap-2">
          {record.status === 'IN_PROGRESS' && <Button size="sm" disabled={actionId === record.session_id} onClick={() => void resume(record)}>Resume hearing</Button>}
          {reportAvailable && <Link href={`/performance?sessionId=${record.session_id}`}><Button size="sm" variant="outline">View performance report</Button></Link>}
          {record.status !== 'IN_PROGRESS' && (record.assessment_coverage ?? 0) < 8 && <Button size="sm" variant="outline" disabled={actionId === record.session_id} onClick={() => void retryEvaluation(record)}>Retry unavailable assessment</Button>}
          <Button size="sm" variant="outline" disabled={actionId === record.session_id} onClick={() => void showTranscript(record.session_id)}>View transcript</Button>
          <Button size="sm" variant="ghost" disabled={actionId === record.session_id} onClick={() => void practiceAgain(record)}>Practice again</Button>
        </div>
      </article>;
    })}</section> : <section className="rounded-xl border border-border bg-card p-6"><h2 className="font-semibold">No hearings match this view</h2><p className="mt-1 text-sm text-muted-foreground">New and early-ended registered hearings appear here when saved by the backend.</p><Link className="mt-4 inline-block underline" href="/dashboard#case-library">Open the case library</Link></section>}
    {transcript && <section className="rounded-xl border border-primary/30 bg-card p-5"><div className="flex items-center justify-between gap-4"><h2 className="font-semibold">Transcript · hearing {transcript.sessionId}</h2><Button size="sm" variant="outline" onClick={() => setTranscript(null)}>Close transcript</Button></div>{transcript.rows.length ? <ol className="mt-4 space-y-3">{transcript.rows.map((row) => <li key={row.id} className="border-t border-border pt-3"><p className="text-xs font-medium text-primary">{row.speakerName} · Stage {Number(row.stage || 0) + 1}</p><p className="mt-1 whitespace-pre-wrap text-sm">{row.text}</p></li>)}</ol> : <p className="mt-3 text-sm text-muted-foreground">No transcript turns were saved for this hearing.</p>}</section>}
  </main>;
}
