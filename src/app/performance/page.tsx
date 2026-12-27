'use client';

import React, { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  BarChart3,
  CheckCircle2,
  AlertCircle,
  Gavel,
  Printer,
  RotateCcw,
  FileText,
  Layers,
  ExternalLink,
  UserPlus,
  Loader2,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  RadarChart,
} from 'recharts';
import { useAppStore } from '@/lib/store';
import { IS_MOCK_MODE } from '@/lib/runtime-mode';
import { getCriterionChartLabel } from '@/services/http/report-labels.mjs';
import { buildPresentationSummary, parsePresentationAggregate, presentationStorageKey } from '@/components/courtroom/presentation-analysis.mjs';
import { buildDeliveryPracticeAssessment, buildVocalDeliverySummary, createDeliveryAggregate, deliveryStorageKey, deliveryTargetsStorageKey, parseDeliveryAggregate, sanitizeDeliveryTargets } from '@/app/courtroom/delivery-analysis.mjs';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { mockPerformanceReports } from '@/data/mock-data';
import { httpCourtroomService } from '@/services/http';
import { httpPerformanceService } from '@/services/http/performance';
import { buildAssessmentFeedback, buildRadarData, buildRadarSegments, findCompatiblePreviousAttempt, formatReportPercentage } from './report-data.mjs';
import type { PerformanceReport } from '@/types';
import type { PresentationSummary } from '@/components/courtroom/presentation-analysis.mjs';
import type { DeliveryPracticeTargets, VocalDeliverySummary } from '@/app/courtroom/delivery-analysis.mjs';

type ScoredRadarPoint = { x: number; y: number; payload?: { score?: number | null } };

function ScoredRadarShape({
  points = [],
  stroke = '#B89048',
  fill = 'rgba(184, 144, 72, 0.18)',
  fillOpacity = 1,
  strokeWidth = 2,
}: {
  points?: ScoredRadarPoint[];
  stroke?: string;
  fill?: string;
  fillOpacity?: number;
  strokeWidth?: number;
}) {
  const { closed, segments } = buildRadarSegments(points);
  return (
    <g className="courtly-radar-scored-points" aria-hidden="true">
      {closed && segments[0]?.length >= 3 && (
        <polygon
          points={segments[0].map((point) => `${point.x},${point.y}`).join(' ')}
          fill={fill}
          fillOpacity={fillOpacity}
          stroke={stroke}
          strokeWidth={strokeWidth}
        />
      )}
      {!closed && segments.map((segment, index) => segment.length >= 2 && (
        <polyline
          key={`segment-${index}`}
          points={segment.map((point) => `${point.x},${point.y}`).join(' ')}
          fill="none"
          stroke={stroke}
          strokeWidth={strokeWidth}
        />
      ))}
      {!closed && segments.flat().map((point, index) => (
        <circle key={`point-${index}`} cx={point.x} cy={point.y} r={3} fill={stroke} />
      ))}
    </g>
  );
}

export default function PerformancePage() {
  return (
    <Suspense fallback={<main className="min-h-screen p-10 text-center text-muted-foreground">Loading your saved evaluation…</main>}>
      <PerformanceContent />
    </Suspense>
  );
}

function PerformanceContent() {
  const searchParams = useSearchParams();
  const {
    activeSimulation,
    isGuestMode,
    isAuthenticated,
    guestPerformance,
    activeSession,
    guestSession,
    openAuthModal,
    levels,
  } = useAppStore();

  const isRealMode = isGuestMode || !IS_MOCK_MODE;

  const [activeTab, setActiveTab] = useState<'overview' | 'sessions' | 'skills' | 'levels'>('overview');
  const [reportResult, setReportResult] = useState<{
    sessionId: string;
    report: PerformanceReport | null;
    error: string | null;
  } | null>(null);
  const [presentationSummary, setPresentationSummary] = useState<PresentationSummary | null>(null);
  const [vocalDeliverySummary, setVocalDeliverySummary] = useState<VocalDeliverySummary | null>(null);
  const [deliveryTargets, setDeliveryTargets] = useState<DeliveryPracticeTargets>(() => {
    if (typeof window === 'undefined') return sanitizeDeliveryTargets(null);
    try {
      const raw = window.localStorage.getItem(deliveryTargetsStorageKey());
      return sanitizeDeliveryTargets(raw ? JSON.parse(raw) : null);
    } catch {
      return sanitizeDeliveryTargets(null);
    }
  });
  const [sessionHistory, setSessionHistory] = useState<Awaited<ReturnType<typeof httpPerformanceService.getUserSessions>>>([]);
  const visibleSessionHistory = isRealMode && isAuthenticated && !isGuestMode ? sessionHistory : [];
  const [retryingEvaluation, setRetryingEvaluation] = useState(false);
  const [evaluationRetryMessage, setEvaluationRetryMessage] = useState<string | null>(null);
  const [evaluationProgress, setEvaluationProgress] = useState<{
    status: 'none' | 'queued' | 'running' | 'succeeded' | 'failed';
    completed: number;
    total: number;
    currentCriterion: string | null;
    error: string | null;
  } | null>(null);
  const [pollNonce, setPollNonce] = useState(0);
  const [savedTranscript, setSavedTranscript] = useState<Awaited<ReturnType<typeof httpCourtroomService.getTranscript>> | null>(null);
  const [transcriptLoading, setTranscriptLoading] = useState(false);
  const [transcriptError, setTranscriptError] = useState<string | null>(null);
  const [mockSelectedReport, setMockSelectedReport] = useState<PerformanceReport | null>(
    guestPerformance || mockPerformanceReports[0]
  );
  const requestedSessionId = searchParams.get('sessionId');
  const selectedSessionId = requestedSessionId || activeSession?.id || guestSession?.id;
  const sessionId = selectedSessionId == null ? null : String(selectedSessionId);

  useEffect(() => {
    if (!isRealMode || !sessionId) return;
    let isCurrent = true;
    let pollTimer: number | undefined;

    const loadReport = () => {
      // Deferring the call into a promise also catches a synchronous TypeError
      // if a stale hot-reloaded module exposes an older service object.
      Promise.resolve()
        .then(() => httpCourtroomService.getReportOrThrow(String(sessionId)))
        .then((report) => {
          if (!isCurrent) return;
          setEvaluationProgress(null);
          setReportResult({ sessionId, report, error: null });
          // Stop the "report ready" notice recurring on other pages.
          void httpCourtroomService.acknowledgeEvaluation(String(sessionId));
        })
        .catch((error: unknown) => {
          if (!isCurrent) return;
          console.error('[Courtly evaluation] saved report retrieval failed', {
            sessionId,
            error: error instanceof Error ? error.message : String(error),
          });
          setReportResult({
            sessionId,
            report: null,
            error: 'The saved evaluation could not be retrieved right now. Return to the courtroom to retry.',
          });
        });
    };

    // Poll genuine evaluation progress. While a background job runs we show a
    // live "criterion N of 8" indicator; the report loads the moment it is
    // ready. This survives a refresh and a backend restart because the status
    // is read from the durable job row, not from client state.
    const poll = () => {
      Promise.resolve()
        .then(() => httpCourtroomService.getEvaluationStatus(String(sessionId)))
        .then((status) => {
          if (!isCurrent) return;
          if (status.report_ready) {
            loadReport();
            return;
          }
          if (status.status === 'failed') {
            setEvaluationProgress({
              status: 'failed',
              completed: status.criteria_completed,
              total: status.criteria_total,
              currentCriterion: null,
              error: status.error,
            });
            return;
          }
          if (status.status === 'queued' || status.status === 'running') {
            setEvaluationProgress({
              status: status.status,
              completed: status.criteria_completed,
              total: status.criteria_total,
              currentCriterion: status.current_criterion,
              error: null,
            });
            pollTimer = window.setTimeout(poll, 2500);
            return;
          }
          // No job and no finished report (e.g. an older session): fall back to
          // a direct report fetch, which yields the report or an honest error.
          loadReport();
        })
        .catch(() => {
          if (!isCurrent) return;
          // The status endpoint is unavailable; try the report directly.
          loadReport();
        });
    };

    poll();
    return () => {
      isCurrent = false;
      if (pollTimer) window.clearTimeout(pollTimer);
    };
  }, [isRealMode, sessionId, pollNonce]);

  useEffect(() => {
    if (!isRealMode || !isAuthenticated || isGuestMode) {
      return;
    }
    let isCurrent = true;
    httpPerformanceService.getUserSessions().then((sessions) => {
      if (isCurrent) setSessionHistory(sessions);
    }).catch(() => {
      if (isCurrent) setSessionHistory([]);
    });
    return () => { isCurrent = false; };
  }, [isAuthenticated, isGuestMode, isRealMode]);

  useEffect(() => {
    let isCurrent = true;
    const timer = window.setTimeout(() => {
      if (!isCurrent) return;
      if (!isRealMode || !sessionId) {
        setPresentationSummary(null);
        return;
      }
      try {
        const raw = window.localStorage.getItem(presentationStorageKey(sessionId));
        setPresentationSummary(raw ? buildPresentationSummary(parsePresentationAggregate(raw), sessionId) : null);
        const vocalRaw = window.localStorage.getItem(deliveryStorageKey(sessionId));
        const vocalAggregate = vocalRaw ? parseDeliveryAggregate(vocalRaw, sessionId) : createDeliveryAggregate(sessionId);
        setVocalDeliverySummary(buildVocalDeliverySummary(vocalAggregate));
      } catch {
        setPresentationSummary(null);
        setVocalDeliverySummary(buildVocalDeliverySummary(createDeliveryAggregate(sessionId)));
      }
    }, 0);
    return () => {
      isCurrent = false;
      window.clearTimeout(timer);
    };
  }, [isRealMode, sessionId]);

  const saveDeliveryTargets = (next: DeliveryPracticeTargets) => {
    const safeTargets = sanitizeDeliveryTargets(next);
    setDeliveryTargets(safeTargets);
    try { window.localStorage.setItem(deliveryTargetsStorageKey(), JSON.stringify(safeTargets)); } catch { /* Targets remain in component state. */ }
  };

  const reportMatchesSession = Boolean(sessionId && reportResult?.sessionId === sessionId);
  const reportLoading = isRealMode && Boolean(sessionId) && !reportMatchesSession;
  const reportError = isRealMode
    ? !sessionId
      ? 'No completed courtroom session was selected. Return to the courtroom and finish a session.'
      : reportMatchesSession ? reportResult?.error ?? null : null
    : null;
  const selectedReport = isRealMode
    ? reportMatchesSession ? reportResult?.report ?? null : null
    : mockSelectedReport;
  const setSelectedReport = setMockSelectedReport;

  const restartEvaluation = async () => {
    if (!sessionId || retryingEvaluation) return;
    setRetryingEvaluation(true);
    try {
      // Re-queue the same durable job; it preserves criteria already scored and
      // re-runs only the rest, then the poll below resumes tracking progress.
      await httpCourtroomService.startEvaluation(sessionId);
      setEvaluationProgress({ status: 'queued', completed: 0, total: 8, currentCriterion: null, error: null });
      setPollNonce((n) => n + 1);
    } catch {
      setEvaluationProgress((prev) => prev
        ? { ...prev, status: 'failed', error: 'The evaluation could not be restarted right now. Please try again shortly.' }
        : { status: 'failed', completed: 0, total: 8, currentCriterion: null, error: 'The evaluation could not be restarted right now. Please try again shortly.' });
    } finally {
      setRetryingEvaluation(false);
    }
  };

  if (isRealMode && evaluationProgress && evaluationProgress.status === 'failed') {
    return (
      <main className="min-h-screen flex items-center justify-center p-6 text-foreground">
        <div className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-center shadow-sm">
          <h1 className="text-lg font-semibold">Evaluation didn’t finish</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {evaluationProgress.error || 'The evaluation stopped before it completed. Your recorded hearing is preserved and no score is shown unless a genuine report is saved.'}
          </p>
          {evaluationProgress.completed > 0 && (
            <p className="mt-2 text-xs text-muted-foreground">
              {evaluationProgress.completed} of {evaluationProgress.total} criteria were already assessed and will be kept — only the rest are re-run.
            </p>
          )}
          <div className="mt-5 flex flex-col gap-2">
            <Button onClick={restartEvaluation} disabled={retryingEvaluation}>
              {retryingEvaluation ? 'Restarting…' : 'Resume evaluation'}
            </Button>
            <Link className="text-sm underline" href="/courtroom">Return to courtroom</Link>
          </div>
        </div>
      </main>
    );
  }
  if (isRealMode && evaluationProgress && (evaluationProgress.status === 'queued' || evaluationProgress.status === 'running')) {
    const pct = evaluationProgress.total > 0
      ? Math.round((evaluationProgress.completed / evaluationProgress.total) * 100)
      : 0;
    const currentLabel = evaluationProgress.currentCriterion
      ? getCriterionChartLabel(evaluationProgress.currentCriterion)
      : null;
    return (
      <main className="min-h-screen flex items-center justify-center p-6 text-foreground">
        <div className="w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-sm">
          <div className="flex items-center gap-3">
            <Loader2 className="h-5 w-5 animate-spin text-primary" />
            <h1 className="text-lg font-semibold">Evaluating your hearing</h1>
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            The fine-tuned evaluator is assessing your recorded submissions against all eight criteria.
          </p>
          <div className="mt-5" role="status" aria-live="polite">
            <div className="flex items-center justify-between text-sm font-medium">
              <span>
                {evaluationProgress.status === 'queued'
                  ? 'Preparing…'
                  : `Criterion ${Math.min(evaluationProgress.completed + 1, evaluationProgress.total)} of ${evaluationProgress.total}`}
              </span>
              <span className="tabular-nums text-muted-foreground">{evaluationProgress.completed}/{evaluationProgress.total}</span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-muted">
              <div className="h-full rounded-full bg-primary transition-all duration-500" style={{ width: `${pct}%` }} />
            </div>
            {currentLabel && (
              <p className="mt-2 text-xs text-muted-foreground">Currently assessing: {currentLabel}</p>
            )}
          </div>
          <p className="mt-5 rounded-lg bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
            You can leave this page — the evaluation keeps running and your report will be ready in your history. It also resumes automatically if the server restarts.
          </p>
          <Link className="mt-4 inline-block text-sm underline" href="/dashboard">Go to dashboard</Link>
        </div>
      </main>
    );
  }
  if (isRealMode && reportLoading) {
    return <main className="min-h-screen p-10 text-center text-muted-foreground">Loading your saved evaluation…</main>;
  }
  if (isRealMode && (reportError || !selectedReport)) {
    return <main className="min-h-screen space-y-5 p-6 text-foreground"><div className="pt-4 text-center"><h1 className="text-xl font-semibold">Evaluation unavailable</h1><p className="mt-3 text-sm text-muted-foreground">{reportError || 'No evaluation report was returned.'}</p><Link className="mt-5 inline-block text-sm underline" href="/courtroom">Return to courtroom</Link></div><PresentationReportSection summary={presentationSummary} vocalSummary={vocalDeliverySummary} targets={deliveryTargets} onTargetsChange={saveDeliveryTargets} /></main>;
  }
  if (!selectedReport) return null;

  const overallScorePercent = typeof selectedReport.overallScore === 'number' && Number.isFinite(selectedReport.overallScore)
    ? Math.max(0, Math.min(100, selectedReport.overallScore))
    : null;
  const scoreRingCircumference = 2 * Math.PI * 34;
  const criterionSkills = (selectedReport.skillScores || selectedReport.skills || []);
  const radarChartData = buildRadarData(criterionSkills);
  const assessmentFeedback = buildAssessmentFeedback(criterionSkills);
  const hasCompleteRadar = radarChartData.every((item: { score: number | null }) => item.score !== null);
  const criterionChartData = criterionSkills.filter((s) => s.score !== null).map((s: { skillCategory?: string; name?: string; score: number | null; maxScore?: number }) => ({
    skill: getCriterionChartLabel(s.skillCategory || s.name || 'Advocacy'),
    score: s.score as number,
    maxScore: s.maxScore || 100,
  }));

  const currentHistoryRecord = visibleSessionHistory.find((item) => String(item.session_id) === String(sessionId));
  const previousAttempt = findCompatiblePreviousAttempt({
    sessionId,
    caseSlug: currentHistoryRecord?.case_slug || activeSession?.simulationId || activeSimulation?.id,
    completedEarly: selectedReport.completedEarly,
    assessmentCoverage: selectedReport.assessmentCoverage,
    scoredCriteriaCount: selectedReport.scoredCriteriaCount,
    criterionScores: radarChartData,
  }, visibleSessionHistory);
  const previousScoresByCode = new Map<string, number | null>(
    (previousAttempt?.criterion_scores || []).map((item: { criterion_code: string; score: number | null }) => [item.criterion_code, item.score])
  );
  const comparisonData = radarChartData.map((item: { code: string; criterion: string; axisLabel: string; score: number | null }) => ({
    criterion: item.criterion,
    axisLabel: item.axisLabel,
    previousScore: previousScoresByCode.get(item.code) ?? null,
    currentScore: item.score,
  }));

  const handleExportPDF = () => {
    window.print();
  };

  const canRetryEvaluation = isRealMode && criterionSkills.some((item) => item.assessmentStatus === 'not_assessed');
  const retryEvaluation = async () => {
    if (!sessionId || retryingEvaluation || !canRetryEvaluation) return;
    setRetryingEvaluation(true);
    setEvaluationRetryMessage(null);
    try {
      const report = await httpCourtroomService.completeSession(sessionId);
      setReportResult({ sessionId, report, error: null });
      setEvaluationRetryMessage(`Retry finished: ${report.scoredCriteriaCount ?? 0} of ${report.criteriaCount ?? 8} criteria have supported scores.`);
    } catch {
      setEvaluationRetryMessage('The unavailable criteria could not be reassessed. Your saved transcript and existing results remain available; retry later.');
    } finally {
      setRetryingEvaluation(false);
    }
  };

  const showSavedTranscript = async () => {
    if (!sessionId || transcriptLoading) return;
    if (savedTranscript) {
      setSavedTranscript(null);
      return;
    }
    setTranscriptLoading(true);
    setTranscriptError(null);
    try {
      setSavedTranscript(await httpCourtroomService.getTranscript(sessionId));
    } catch {
      setTranscriptError('The saved transcript could not be loaded.');
    } finally {
      setTranscriptLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground pb-20" data-print-report>

      {/* ── Sub-Header & Navigation Tabs ── */}
      <div className="border-b border-border/40 bg-card/40 backdrop-blur-xs sticky top-16 z-20" data-print-hidden>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">

          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
              <BarChart3 className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-semibold text-foreground">
                  {isGuestMode ? 'Guest Session Performance' : 'Advocacy Performance & Judicial Rubrics'}
                </h1>
                {isGuestMode && (
                  <Badge variant="outline" className="text-[10px] text-primary">
                    Provisional
                  </Badge>
                )}
              </div>
              <p className="text-[11px] text-muted-foreground">
                Business and Commercial Law Advocacy Assessment • Eight Official Criteria
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <Button
              variant={activeTab === 'overview' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('overview')}
              className="text-xs h-8 px-3 font-medium"
            >
              Overview
            </Button>
            <Button
              variant={activeTab === 'sessions' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('sessions')}
              className="text-xs h-8 px-3 font-medium"
            >
              Sessions
            </Button>
            <Button
              variant={activeTab === 'skills' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('skills')}
              className="text-xs h-8 px-3 font-medium"
            >
              Skills Rubric
            </Button>
            <Button
              variant={activeTab === 'levels' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('levels')}
              className="text-xs h-8 px-3 font-medium"
            >
              Levels & Roadmap
            </Button>
          </div>

        </div>
      </div>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-8 space-y-8">

        {/* Guest Mode Notice */}
        {isGuestMode && (
          <div className="p-4 rounded-xl border border-primary/20 bg-primary/5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <div className="space-y-0.5">
              <p className="font-semibold text-foreground">Viewing Provisional Guest Scorecard</p>
              <p className="text-muted-foreground">
                Create a free student account to retain your historical scores and track longitudinal progress across sessions.
              </p>
            </div>
            <Button size="sm" onClick={() => openAuthModal('register')} className="text-xs shrink-0">
              <UserPlus className="w-3.5 h-3.5 mr-1.5" />
              Save Progress
            </Button>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB 1: OVERVIEW
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'overview' && (
          <div className="space-y-8">

            {/* Top Score Summary Card */}
            <div className="p-6 sm:p-8 rounded-2xl border border-border/80 bg-gradient-to-r from-card to-muted/20 flex flex-col md:flex-row md:items-center justify-between gap-6">
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Badge variant="outline" className="text-[10px] font-mono">
                    Evaluation Report
                  </Badge>
                  <span className="text-xs text-muted-foreground">
                    {selectedReport.domain ? `• ${selectedReport.domain}` : isRealMode ? 'Saved courtroom evaluation' : ''}
                  </span>
                </div>
                <h2 className="font-serif text-2xl sm:text-3xl font-bold text-foreground">
                  {selectedReport.simulationTitle || (isRealMode ? 'Completed courtroom session' : 'Performance report')}
                </h2>
                <p className="text-xs text-muted-foreground">
                  {selectedReport.completedEarly
                    ? `Early evaluation • current stage ${Math.min((selectedReport.completedStage ?? 0) + 1, 6)} of 6`
                    : isRealMode ? 'Completed evaluation • 6 procedural stages' : 'Presiding: The Honourable Mr. Justice Reginald Vance • 6 Procedural Stages'}
                </p>
              </div>

              <div className="flex items-center gap-4 shrink-0">
                <div
                  className="relative grid h-24 w-24 shrink-0 place-items-center"
                  role="img"
                  aria-label={overallScorePercent === null
                    ? 'Overall percentage is unavailable'
                    : `${formatReportPercentage(overallScorePercent)} overall performance${selectedReport.provisional ? ', provisional' : ''}`}
                  data-testid="overall-score-indicator"
                >
                  <svg viewBox="0 0 80 80" className="absolute inset-0 h-full w-full -rotate-90" aria-hidden="true" focusable="false">
                    <circle cx="40" cy="40" r="34" fill="none" stroke="var(--muted)" strokeWidth="6" />
                    {overallScorePercent !== null && (
                      <circle
                        cx="40"
                        cy="40"
                        r="34"
                        fill="none"
                        stroke="var(--primary)"
                        strokeWidth="6"
                        strokeLinecap="round"
                        strokeDasharray={scoreRingCircumference}
                        strokeDashoffset={scoreRingCircumference * (1 - overallScorePercent / 100)}
                      />
                    )}
                  </svg>
                  <span className="z-10 text-center text-xl font-bold font-serif text-primary" aria-hidden="true">
                    {formatReportPercentage(overallScorePercent)}
                  </span>
                </div>
                <div className="max-w-52 text-left">
                  <p className="text-sm font-semibold text-foreground">Overall performance</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {selectedReport.provisional
                      ? selectedReport.completedEarly
                        ? 'Provisional early result · no progression awarded'
                        : 'Provisional partial assessment · no pass awarded'
                      : selectedReport.passed == null ? 'Evaluation result' : selectedReport.passed ? 'Passed' : 'Not passed'}
                  </p>
                </div>
                <Link
                  href="/courtroom"
                  className="text-xs bg-primary text-primary-foreground font-semibold px-3 py-2 rounded-lg hover:bg-primary/90 transition-colors inline-flex items-center shadow-xs"
                >
                  <RotateCcw className="w-3.5 h-3.5 mr-1.5" />
                  Practice Again
                </Link>
              </div>
            </div>

            {selectedReport.completedEarly && (
              <div role="status" className="rounded-lg border border-primary/20 bg-primary/5 px-4 py-3 text-sm text-muted-foreground">
                This report assesses only the Student Advocate’s recorded participation through the stage shown above. The remaining stages were not completed, and this early evaluation does not award level progression.
              </div>
            )}

            {selectedReport.assessmentMessage && (
              <div role="status" className="rounded-lg border border-border/70 bg-card px-4 py-3 text-sm text-muted-foreground">
                <p>{selectedReport.assessmentMessage}</p>
                <p className="mt-1 text-xs">
                  Assessment coverage: {selectedReport.assessmentCoverage ?? 0} of {selectedReport.criteriaCount ?? 8} criteria validated
                  ({selectedReport.scoredCriteriaCount ?? 0} with supported scores).
                </p>
                <p className="mt-1 text-xs">Method: {selectedReport.assessmentMethod || 'legacy'} · Rubric: {selectedReport.rubricVersion || 'legacy'}</p>
              </div>
            )}

            {selectedReport.sessionSummary?.length ? (
              <section aria-labelledby="session-activity-heading" className="rounded-xl border border-border/70 bg-card p-5">
                <h2 id="session-activity-heading" className="text-sm font-semibold text-foreground">Factual session activity</h2>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                  {selectedReport.sessionSummary.map((item, index) => <li key={index}>{item}</li>)}
                </ul>
              </section>
            ) : null}

            {evaluationRetryMessage && <p className="rounded-lg border border-border/70 bg-card px-4 py-3 text-sm" role="status">{evaluationRetryMessage}</p>}
            {savedTranscript && (
              <section className="rounded-xl border border-border/70 bg-card p-5" aria-labelledby="saved-transcript-heading">
                <h2 id="saved-transcript-heading" className="text-sm font-semibold">Saved hearing transcript</h2>
                {savedTranscript.length ? (
                  <ol className="mt-3 max-h-[28rem] space-y-3 overflow-auto">
                    {savedTranscript.map((turn) => (
                      <li key={turn.id} className="rounded-md bg-muted/20 p-3 text-xs">
                        <p className="font-semibold">{turn.speakerName} <span className="font-normal text-muted-foreground">· {turn.timestamp}</span></p>
                        <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{turn.text}</p>
                      </li>
                    ))}
                  </ol>
                ) : <p className="mt-2 text-xs text-muted-foreground">No saved transcript turns.</p>}
              </section>
            )}
            {transcriptError && <p className="text-xs text-destructive" role="alert">{transcriptError}</p>}

            {isRealMode && <PresentationReportSection summary={presentationSummary} vocalSummary={vocalDeliverySummary} targets={deliveryTargets} onTargetsChange={saveDeliveryTargets} />}

            <section className="rounded-2xl border border-border/70 bg-card p-5 sm:p-6" aria-labelledby="advocacy-radar-heading">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border/40 pb-3">
                <div>
                  <h2 id="advocacy-radar-heading" className="text-sm font-semibold text-foreground">Eight-criterion advocacy radar</h2>
                  <p className="mt-1 text-xs text-muted-foreground">Scores use the same 0–100 scale. Missing assessments remain gaps and are listed as unavailable.</p>
                </div>
                <Badge variant="outline" className="text-[10px]">{radarChartData.filter((item: { score: number | null }) => item.score !== null).length} of 8 scored</Badge>
              </div>
              <div className="mt-3 grid items-center gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(16rem,0.7fr)]">
                <div className="h-[22rem] min-w-0" role="img" aria-label="Eight-axis radar chart of actual rubric scores. Missing assessments are left as gaps.">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadarChart data={radarChartData} outerRadius="68%">
                      <PolarGrid stroke="var(--border)" />
                      <PolarAngleAxis dataKey="axisLabel" tick={{ fill: 'var(--muted-foreground)', fontSize: 10 }} />
                      <PolarRadiusAxis angle={90} domain={[0, 100]} tickCount={6} tick={{ fill: 'var(--muted-foreground)', fontSize: 9 }} />
                      <Tooltip
                        formatter={(value) => [value == null ? 'Not assessed' : `${value}%`, 'Score']}
                        labelFormatter={(_label, payload) => payload?.[0]?.payload?.criterion || ''}
                        contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)' }}
                      />
                      <Radar
                        name="Advocacy score"
                        dataKey="score"
                        stroke="#B89048"
                        fill={hasCompleteRadar ? 'rgba(184, 144, 72, 0.18)' : 'none'}
                        fillOpacity={hasCompleteRadar ? 1 : 0}
                        strokeWidth={2}
                        dot={false}
                        shape={ScoredRadarShape}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    </RadarChart>
                  </ResponsiveContainer>
                </div>
                <ul className="grid grid-cols-1 gap-1.5 text-xs sm:grid-cols-2 lg:grid-cols-1" aria-label="Radar chart criterion values">
                  {radarChartData.map((item: { code: string; criterion: string; score: number | null }) => (
                    <li key={item.code} className="flex items-center justify-between gap-3 rounded-md bg-muted/20 px-3 py-2">
                      <span className="text-foreground">{item.criterion}</span>
                      <span className="shrink-0 font-semibold tabular-nums text-primary">{item.score === null ? 'Not scored' : `${item.score}%`}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>

            {/* Criterion scores and longitudinal progress */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

              {/* Horizontal criterion chart keeps labels readable at laptop and mobile widths. */}
              <div className="p-6 rounded-2xl border border-border/70 bg-card space-y-4">
                <div className="flex items-center justify-between border-b border-border/40 pb-3">
                  <h3 className="text-sm font-semibold text-foreground">Criterion Scores</h3>
                  <Badge variant="outline" className="text-[10px]">
                    {(selectedReport.skillScores || selectedReport.skills || []).length} criteria
                  </Badge>
                </div>

                <p className="text-[11px] text-muted-foreground">The chart includes only criteria with supported numeric scores. Unobserved or unavailable criteria remain visible below without fabricated marks.</p>
                <div className="h-[23rem] w-full min-w-0" role="img" aria-label="Horizontal bar chart of numeric rubric scores out of 100">
                  {criterionChartData.length ? <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={criterionChartData} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
                      <XAxis type="number" domain={[0, 100]} tick={{ fill: 'var(--muted-foreground)', fontSize: 10 }} tickLine={false} />
                      <YAxis type="category" dataKey="skill" width={105} interval={0} tick={{ fill: 'var(--muted-foreground)', fontSize: 10 }} tickLine={false} />
                      <Tooltip formatter={(value) => [`${value}%`, 'Score']} contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)' }} />
                      <Bar dataKey="score" name="Score" fill="#356C91" radius={[0, 5, 5, 0]} maxBarSize={20} />
                    </BarChart>
                  </ResponsiveContainer>
                  : <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-border/60 bg-muted/10 p-6 text-center text-sm text-muted-foreground">No criteria have a supported numeric score. See the rubric below for evidence-status explanations.</div>}
                </div>
              </div>

              {/* Compatible previous attempts only */}
              <div className="p-6 rounded-2xl border border-border/70 bg-card space-y-4">
                <div className="flex items-center justify-between border-b border-border/40 pb-3">
                  <h3 className="text-sm font-semibold text-foreground">Previous compatible attempt</h3>
                </div>
                {previousAttempt ? (
                  <>
                    <p className="text-[11px] text-muted-foreground">
                      Same case, completed hearing, and complete eight-criterion assessment. Previous: {new Date(previousAttempt.created_at).toLocaleDateString()}.
                    </p>
                    <div className="flex items-center justify-between rounded-lg bg-muted/20 px-3 py-2 text-xs">
                      <span>Overall change</span>
                      <span className={`font-semibold tabular-nums ${Number(selectedReport.overallScore) >= previousAttempt.overall_score ? 'text-emerald-600' : 'text-amber-600'}`}>
                        {Number(selectedReport.overallScore) - previousAttempt.overall_score >= 0 ? '+' : ''}{(Number(selectedReport.overallScore) - previousAttempt.overall_score).toFixed(2)} points
                      </span>
                    </div>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={comparisonData} layout="vertical" margin={{ top: 4, right: 14, bottom: 4, left: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                        <XAxis type="number" domain={[0, 100]} stroke="var(--muted-foreground)" fontSize={10} />
                        <YAxis type="category" dataKey="axisLabel" width={78} interval={0} stroke="var(--muted-foreground)" fontSize={9} />
                        <Tooltip labelFormatter={(_label, payload) => payload?.[0]?.payload?.criterion || ''} formatter={(value, name) => [`${value}%`, name]} contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)' }} />
                        <Bar dataKey="previousScore" name="Previous" fill="#526575" radius={[0, 4, 4, 0]} maxBarSize={11} />
                        <Bar dataKey="currentScore" name="Current" fill="#B89048" radius={[0, 4, 4, 0]} maxBarSize={11} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  </>
                ) : (
                  <div className="min-h-64 flex flex-col items-center justify-center text-center p-6 space-y-2 border border-dashed border-border/60 rounded-xl bg-muted/10">
                    <p className="text-xs font-semibold text-foreground">No compatible previous assessment</p>
                    <p className="text-[11px] text-muted-foreground max-w-xs leading-relaxed">
                      {isGuestMode
                        ? 'Historical comparison requires retained account sessions.'
                        : selectedReport.completedEarly || selectedReport.assessmentCoverage !== 8 || selectedReport.scoredCriteriaCount !== 8
                          ? 'This report is partial or early, so it is not compared with completed assessments.'
                          : 'A comparison appears after a previous completed assessment for this same case.'}
                    </p>
                  </div>
                )}
              </div>

            </div>

            {/* Judicial Comments & Rubric Breakdown */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

              {/* Judicial Feedback */}
              <div className="lg:col-span-2 space-y-4">
                <div className="p-5 rounded-xl border border-primary/20 bg-primary/5 space-y-2">
                  <div className="flex items-center gap-2 font-semibold text-xs text-primary">
                    <Gavel className="w-4 h-4" />
                    <span>{isRealMode ? 'Evaluation Feedback' : 'Judicial Remarks from Mr. Justice Reginald Vance'}</span>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed italic">
                    {selectedReport.judicialFeedback || (isRealMode ? 'See the persisted criterion-by-criterion feedback below.' : 'Counsel connected the submission to the fictional case record, acknowledged disputed facts, and handled the witness respectfully.')}
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="p-4 rounded-xl border border-border/60 bg-card space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      <CheckCircle2 className="w-4 h-4" />
                      <span>Demonstrated Strengths</span>
                    </div>
                    <ul className="space-y-1.5 text-xs text-muted-foreground">
                      {(selectedReport.strengths?.length ? selectedReport.strengths : isRealMode ? assessmentFeedback.strengths : [
                        'Clear explanation of how the argument follows from the supplied case facts',
                        'Effective foundation before tendering Exhibit C-1',
                        'Maintained judicial decorum during objections',
                      ]).map((str: string, i: number) => (
                        <li key={i} className="flex items-start gap-1.5 break-words">
                          <span className="text-emerald-500 font-bold">•</span>
                          <span>{str}</span>
                        </li>
                      ))}
                    </ul>
                    {isRealMode && !selectedReport.strengths?.length && !assessmentFeedback.strengths.length && (
                      <p className="text-xs text-muted-foreground">No supported positive criterion feedback with a saved student quotation is available in this report.</p>
                    )}
                  </div>

                  <div className="p-4 rounded-xl border border-border/60 bg-card space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-500">
                      <AlertCircle className="w-4 h-4" />
                      <span>Areas for Refinement</span>
                    </div>
                    <ul className="space-y-1.5 text-xs text-muted-foreground">
                      {(selectedReport.improvements?.length ? selectedReport.improvements : isRealMode ? assessmentFeedback.improvements : [
                        'Anticipate hearsay objections when questioning witnesses on third-party emails',
                        'Tighten closing submissions to prioritize proximate causation',
                      ]).map((imp: string, i: number) => (
                        <li key={i} className="flex items-start gap-1.5 break-words">
                          <span className="text-amber-500 font-bold">•</span>
                          <span>{imp}</span>
                        </li>
                      ))}
                    </ul>
                    {isRealMode && !selectedReport.improvements?.length && !assessmentFeedback.improvements.length && (
                      <p className="text-xs text-muted-foreground">No criterion-specific improvement feedback with a saved student quotation is available in this report.</p>
                    )}
                  </div>
                </div>
              </div>

              {/* Quick Actions & Export */}
              <div className="rounded-xl border border-border/70 bg-card p-5 space-y-4 flex flex-col justify-between" data-print-hidden>
                <div className="space-y-3">
                  <h3 className="text-xs font-semibold text-foreground uppercase tracking-wider">
                    Scorecard Actions
                  </h3>
                  <div className="space-y-2 text-xs">
                    <Button variant="outline" size="sm" onClick={handleExportPDF} className="w-full justify-start text-xs h-8">
                      <Printer className="w-3.5 h-3.5 mr-2" />
                      Print / Save as PDF
                    </Button>
                    <Button variant="outline" size="sm" onClick={showSavedTranscript} disabled={transcriptLoading} className="w-full justify-start text-xs h-8">
                      <FileText className="w-3.5 h-3.5 mr-2" />
                      {transcriptLoading ? 'Loading transcript…' : savedTranscript ? 'Hide saved transcript' : 'View saved transcript'}
                    </Button>
                    {canRetryEvaluation && <Button variant="outline" size="sm" onClick={retryEvaluation} disabled={retryingEvaluation} className="w-full justify-start text-xs h-8">
                      <RotateCcw className="w-3.5 h-3.5 mr-2" />
                      {retryingEvaluation ? 'Retrying unavailable criteria…' : 'Retry unavailable criteria'}
                    </Button>}
                    <Link
                      href="/dashboard"
                      className="w-full justify-start text-xs h-8 border border-border rounded-md px-3 hover:bg-muted/50 transition-colors inline-flex items-center text-foreground"
                    >
                      <Layers className="w-3.5 h-3.5 mr-2" />
                      Return to dashboard
                    </Link>
                    <Link
                      href="/courtroom"
                      className="w-full justify-start text-xs h-8 border border-border rounded-md px-3 hover:bg-muted/50 transition-colors inline-flex items-center text-foreground"
                    >
                      <RotateCcw className="w-3.5 h-3.5 mr-2" />
                      Retake Simulation
                    </Link>
                    <Link
                      href="/workspace"
                      className="w-full justify-start text-xs h-8 border border-border rounded-md px-3 hover:bg-muted/50 transition-colors inline-flex items-center text-foreground"
                    >
                      <ExternalLink className="w-3.5 h-3.5 mr-2" />
                      Research Cited Precedents
                    </Link>
                  </div>
                </div>

                <div className="pt-3 border-t border-border/40 text-[11px] text-muted-foreground">
                  Scores use Courtly&apos;s advocacy criteria. Legal authority is only reported when it comes from a verified source supplied for the case.
                </div>
              </div>

            </div>

          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB 2: SESSIONS
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'sessions' && (
          <div className="space-y-4">
            <h2 className="text-sm font-semibold text-foreground">Historical Courtroom Sessions</h2>
            <div className="space-y-3">
              {(isRealMode ? [selectedReport] : mockPerformanceReports).map((report) => (
                <div
                  key={report.id}
                  className="p-5 rounded-xl border border-border/70 bg-card flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <Badge variant="outline" className="text-[10px]">{report.domain || (isRealMode ? 'Courtroom Session' : 'Commercial Law')}</Badge>
                      {(report.durationMinutes || !isRealMode) && (
                        <span className="text-[11px] text-muted-foreground">Duration: {report.durationMinutes || 18}m</span>
                      )}
                    </div>
                    <h3 className="text-sm font-semibold text-foreground">{report.simulationTitle || (isRealMode ? 'Completed courtroom session' : 'Performance report')}</h3>
                    <p className="text-muted-foreground">{report.strengthsSummary || report.strengths?.[0] || (isRealMode ? 'See the persisted criterion feedback in the report.' : 'Competent legal submissions')}</p>
                  </div>

                  <div className="flex items-center gap-4 shrink-0">
                    <div className="text-right">
                      <span className="text-base font-bold font-serif text-primary">{formatReportPercentage(report.overallScore)}</span>
                      <p className="text-[10px] text-muted-foreground">Judicial Score</p>
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setSelectedReport(report);
                        setActiveTab('overview');
                      }}
                      className="text-xs h-8"
                    >
                      Inspect Report
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB 3: SKILLS RUBRIC
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'skills' && (
          <div className="max-w-4xl mx-auto space-y-4">
            <h2 className="text-sm font-semibold text-foreground">Detailed Criterion Feedback</h2>

            <div className="space-y-4">
              {(selectedReport.skillScores || selectedReport.skills || []).map((score: { skillCategory?: string; name?: string; score: number | null; maxScore?: number; description?: string; feedback?: string; assessmentStatus?: string; failureCategory?: string; evidenceQuote?: string | null; behaviourBreakdown?: { behaviours?: Array<{ behaviour_id: string; title: string; allocation: number; status: string; earned_points: number | null; evidence_quotes?: string[]; reason?: string }> } | null }, i: number) => (
                <div key={i} className="p-5 rounded-xl border border-border/70 bg-card space-y-2.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-foreground text-sm">{score.skillCategory || score.name}</span>
                    <span className="font-bold text-primary text-sm">
                      {score.score === null
                        ? score.assessmentStatus === 'not_observed'
                          ? 'Not observed'
                          : score.assessmentStatus === 'not_assessed'
                            ? 'AI assessment unavailable'
                            : 'Insufficient evidence'
                        : `${score.score} / ${score.maxScore || 100}`}
                    </span>
                  </div>
                  {score.assessmentStatus === 'not_assessed' && score.failureCategory && (
                    <p className="text-xs text-amber-700 dark:text-amber-300">
                      Technical status: {score.failureCategory.replaceAll('_', ' ')}. No academic score was recorded.
                    </p>
                  )}
                  {score.score !== null && <Progress value={(score.score / (score.maxScore || 100)) * 100} className="h-2" />}
                  {score.description && (
                    <p className="pt-1 text-xs leading-relaxed text-muted-foreground">
                      <span className="font-medium text-foreground">Assessment:</span> {score.description}
                    </p>
                  )}
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    <span className="font-medium text-foreground">Coaching feedback:</span> {score.feedback || 'No criterion-specific recommendation was recorded.'}
                  </p>
                  {score.behaviourBreakdown?.behaviours?.length ? (
                    <details className="pt-1 text-xs">
                      <summary className="cursor-pointer font-medium text-foreground">Explainable behaviour breakdown</summary>
                      <ul className="mt-2 space-y-2 pl-4">
                        {score.behaviourBreakdown.behaviours.map((behaviour) => (
                          <li key={behaviour.behaviour_id} className="list-disc text-muted-foreground">
                            <span className="font-medium text-foreground">{behaviour.title}</span>
                            {' — '}{behaviour.earned_points === null ? behaviour.status.replaceAll('_', ' ') : `${behaviour.earned_points} / ${behaviour.allocation} component points (${behaviour.status.replaceAll('_', ' ')})`}
                            {behaviour.reason && <span className="block">{behaviour.reason}</span>}
                            {behaviour.evidence_quotes?.map((quote, quoteIndex) => <blockquote key={`${behaviour.behaviour_id}-${quoteIndex}`} className="mt-1 border-l-2 border-primary/30 pl-2">Saved transcript: “{quote}”</blockquote>)}
                          </li>
                        ))}
                      </ul>
                    </details>
                  ) : null}
                  {score.evidenceQuote && <blockquote className="border-l-2 border-primary/30 pl-3 text-xs text-muted-foreground">Saved transcript: “{score.evidenceQuote}”</blockquote>}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB 4: LEVELS & CERTIFICATION ROADMAP
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'levels' && (
          <div className="max-w-4xl mx-auto space-y-8">
            <div className="space-y-1">
              <h2 className="text-sm font-semibold text-foreground">5-Level Advocacy Progression & Certifications</h2>
              <p className="text-xs text-muted-foreground">
                Structured competency progression from Foundation Advocate to Courtroom Proficiency.
              </p>
            </div>

            <div className="space-y-4">
              {levels.map((lvl) => (
                <div
                  key={lvl.levelNumber}
                  className="p-5 rounded-xl border border-border/70 bg-card space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center font-serif text-xs font-bold text-primary">
                        L{lvl.levelNumber}
                      </div>
                      <div>
                        <h3 className="text-xs font-semibold text-foreground">{lvl.title}</h3>
                        <p className="text-[11px] text-muted-foreground">{lvl.subtitle}</p>
                      </div>
                    </div>
                    <Badge variant="outline" className="text-[10px]">
                      Passing Score: {lvl.minPassingScore}%
                    </Badge>
                  </div>

                  <div className="pt-2 border-t border-border/40 grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                    {lvl.milestones.map((m) => (
                      <div key={m.id} className="flex items-center gap-2 text-muted-foreground">
                        <CheckCircle2 className={`w-3.5 h-3.5 ${m.isCompleted ? 'text-primary' : 'text-muted-foreground/40'}`} />
                        <span>{m.title}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

      </main>
    </div>
  );
}

function PresentationReportSection({
  summary,
  vocalSummary,
  targets,
  onTargetsChange,
}: {
  summary: PresentationSummary | null;
  vocalSummary: VocalDeliverySummary | null;
  targets: DeliveryPracticeTargets;
  onTargetsChange: (targets: DeliveryPracticeTargets) => void;
}) {
  const practiceAssessment = buildDeliveryPracticeAssessment(summary ?? undefined, vocalSummary, targets);
  const suggestions: string[] = [];
  if (typeof summary?.deliveryCameraFramingPercent === 'number' && summary.deliveryCameraFramingPercent < targets.faceFramingMinPercent) {
    suggestions.push('Face and shoulder framing met your target in ' + summary.deliveryCameraFramingPercent + '% of detected speech frames. Adjust the camera position before the next submission.');
  }
  if (typeof vocalSummary?.speakingPaceWpm === 'number') {
    if (vocalSummary.speakingPaceWpm < targets.paceMinWpm) suggestions.push('Recognized speech averaged ' + vocalSummary.speakingPaceWpm + ' words per minute, below your selected target. Try a slightly quicker pace if comfortable.');
    else if (vocalSummary.speakingPaceWpm > targets.paceMaxWpm) suggestions.push('Recognized speech averaged ' + vocalSummary.speakingPaceWpm + ' words per minute, above your selected target. Pause between points and review the next recording.');
  }
  if (vocalSummary?.available && vocalSummary.lowInputPercent !== null && vocalSummary.lowInputPercent >= 25) {
    suggestions.push('Microphone input was below the relative RMS reference during ' + vocalSummary.lowInputPercent + '% of sampled audio. Check input settings or microphone distance.');
  }
  if (vocalSummary?.available && vocalSummary.clippingPercent !== null && vocalSummary.clippingPercent > 0) {
    suggestions.push('Digital peaks reached the clipping reference in ' + vocalSummary.clippingPercent + '% of audio samples. Lower the input level or increase microphone distance.');
  }
  if (typeof vocalSummary?.fillerWordCount === 'number' && vocalSummary.fillerWordCount > 0) {
    suggestions.push('Whisper recognized approximately ' + vocalSummary.fillerWordCount + ' filler words. Transcription can omit or mishear fillers.');
  }
  const updateTarget = (key: keyof DeliveryPracticeTargets, value: number) => onTargetsChange({ ...targets, [key]: value });
  const showPercent = (value: number | null | undefined) => typeof value === 'number' && Number.isFinite(value) ? String(value) + '%' : 'Insufficient observations';
  const showSeconds = (value: number | null | undefined) => typeof value === 'number' && Number.isFinite(value) ? String(value) + 's' : 'Insufficient observations';
  return (
    <section className="rounded-xl border border-border/70 bg-card/70 p-5" aria-label="Courtroom delivery and presentation analysis" data-testid="presentation-report">
      <h3 className="text-sm font-semibold text-foreground">COURTROOM DELIVERY &amp; PRESENTATION ANALYSIS</h3>
      <p className="mt-1 text-[11px] text-muted-foreground">Optional measurements from the local camera and the existing microphone recording. They are separate from legal advocacy scores and do not affect passing, progression, certificates, access, or subscriptions.</p>

      <div className="mt-3 rounded-lg border border-border/70 p-3" data-testid="delivery-overview">
        <h4 className="text-xs font-semibold">Delivery overview</h4>
        <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <p><span className="font-medium">Practice-target attainment:</span> {practiceAssessment.available ? String(practiceAssessment.percent) + '% (' + practiceAssessment.measuredTargets + '/' + practiceAssessment.targetCount + ' measured targets)' : 'Insufficient reliable observations to calculate a delivery practice score.'}</p>
          <p><span className="font-medium">Camera during detected speech:</span> {summary?.deliveryAvailable ? String(summary.deliveryDurationSeconds) + 's across ' + summary.deliverySampleCount + ' observations' : 'Unavailable or insufficient speech-linked camera observations'}</p>
          <p><span className="font-medium">Microphone observation coverage:</span> {showPercent(vocalSummary?.audioObservationCoveragePercent)}</p>
          <p><span className="font-medium">Active microphone recording:</span> {showSeconds(vocalSummary?.activeRecordingDurationSeconds)}</p>
          <p><span className="font-medium">Completed unedited spoken submissions:</span> {vocalSummary?.completedSpokenSubmissions ?? 'Not available'}</p>
          <p><span className="font-medium">Camera inference:</span> {summary?.averageInferenceMilliseconds === null || summary?.averageInferenceMilliseconds === undefined ? 'Not available' : String(summary.averageInferenceMilliseconds) + ' ms average; ' + String(summary.slowInferencePercent) + '% at or above 100 ms'}</p>
        </div>
      </div>

      <div className="mt-3 rounded-lg border border-border/70 p-3">
        <h4 className="text-xs font-semibold">Visual analysis</h4>
        {!summary?.available ? <p className="mt-2 text-xs text-muted-foreground">Camera observations are unavailable because tracking was disabled or did not meet the minimum valid frame and duration requirements.</p> : <>
          <p className="mt-1 text-[10px] text-muted-foreground">Session-wide camera observations: {summary.trackingDurationSeconds}s, {summary.sampleCount} valid frames, {showPercent(summary.trackingCoveragePercent)} with at least one visible landmark.</p>
          <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <p><span className="font-medium">Face visibility:</span> {showPercent(summary.faceVisibilityPercent)}</p>
            <p><span className="font-medium">Upper-body visibility:</span> {showPercent(summary.upperBodyVisibilityPercent)}</p>
            <p><span className="font-medium">Approximate forward-facing orientation:</span> {showPercent(summary.approximateForwardFacingPercent)}</p>
            <p><span className="font-medium">Head direction, image-left / right:</span> {summary.leftFacingPercent === null || summary.rightFacingPercent === null ? 'Insufficient observations' : String(summary.leftFacingPercent) + '% / ' + String(summary.rightFacingPercent) + '%'}</p>
            <p><span className="font-medium">Camera framing:</span> {showPercent(summary.cameraFramingPercent)}</p>
            <p><span className="font-medium">Shoulder alignment:</span> {showPercent(summary.shoulderAlignmentPercent)}</p>
            <p><span className="font-medium">Head / shoulder alignment:</span> {showPercent(summary.headShoulderAlignmentPercent)}</p>
            <p><span className="font-medium">Observable hand movement:</span> {showPercent(summary.handMovementPercent)}</p>
            <p><span className="font-medium">Observable jaw movement:</span> {showPercent(summary.mouthMovementPercent)}</p>
            <p><span className="font-medium">Movement stability:</span> {showPercent(summary.movementStabilityPercent)}</p>
          </div>
          <p className="mt-2 text-[10px] text-muted-foreground">During detected student voice activity: face visibility {showPercent(summary.deliveryFaceVisibilityPercent)}, upper-body visibility {showPercent(summary.deliveryUpperBodyVisibilityPercent)}, framing {showPercent(summary.deliveryCameraFramingPercent)}, and shoulder alignment {showPercent(summary.deliveryShoulderAlignmentPercent)}. Observed stage numbers: {summary.deliveryObservedStages.length ? summary.deliveryObservedStages.map((stage) => stage + 1).join(', ') : 'none recorded'}. Head orientation is not eye contact. Movement values describe camera geometry only; no emotion, confidence, honesty, attention, ability, or personality is inferred.</p>
        </>}
      </div>

      <div className="mt-3 rounded-lg border border-border/70 p-3">
        <h4 className="text-xs font-semibold">Vocal analysis</h4>
        {!vocalSummary?.available ? <p className="mt-2 text-xs text-muted-foreground">Insufficient reliable microphone observations to calculate vocal delivery measures. Typed words are excluded.</p> : <>
          <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <p><span className="font-medium">Recognized-speech pace:</span> {vocalSummary.speakingPaceWpm === null ? 'Insufficient recognized words' : String(vocalSummary.speakingPaceWpm) + ' words per minute'}</p>
            <p><span className="font-medium">Estimated articulation rate:</span> {vocalSummary.articulationRateWpm === null ? 'Insufficient voiced duration' : String(vocalSummary.articulationRateWpm) + ' words per voiced minute'}</p>
            <p><span className="font-medium">Estimated voiced duration:</span> {showSeconds(vocalSummary.estimatedVoicedDurationSeconds)}</p>
            <p><span className="font-medium">Speech-to-recording ratio:</span> {showPercent(vocalSummary.speechToSilencePercent)}</p>
            <p><span className="font-medium">Meaningful pauses (500 ms or longer):</span> {vocalSummary.pauseCount ?? 'Insufficient observations'}</p>
            <p><span className="font-medium">Longest measured pause:</span> {showSeconds(vocalSummary.longestPauseSeconds)}</p>
            <p><span className="font-medium">Low relative input samples:</span> {showPercent(vocalSummary.lowInputPercent)}</p>
            <p><span className="font-medium">Potential digital clipping samples:</span> {showPercent(vocalSummary.clippingPercent)}</p>
            <p><span className="font-medium">Mean relative RMS:</span> {vocalSummary.averageInputRms === null ? 'Insufficient observations' : vocalSummary.averageInputRms}</p>
            <p><span className="font-medium">Relative amplitude variation:</span> {showPercent(vocalSummary.relativeInputVariationPercent)}</p>
            <p><span className="font-medium">Approximate fillers (Whisper transcript):</span> {vocalSummary.fillerWordCount ?? 'Insufficient recognized speech'}</p>
            <p><span className="font-medium">Approximate repeated words / phrases:</span> {vocalSummary.repeatedWordCount === null ? 'Insufficient recognized speech' : String(vocalSummary.repeatedWordCount) + ' / ' + String(vocalSummary.repeatedPhraseCount)}</p>
          </div>
          <p className="mt-2 text-[10px] text-muted-foreground">Volume values use normalized microphone samples, not calibrated decibels. Whisper can omit fillers or introduce recognition errors. Voice activity uses a 0.012 RMS floor or 2.5× adaptive noise estimate. Pauses require at least 500 ms.</p>
        </>}
      </div>

      <div className="mt-3 rounded-lg border border-border/70 p-3">
        <h4 className="text-xs font-semibold">Your optional practice targets</h4>
        <p className="mt-1 text-[10px] text-muted-foreground">These provisional coaching targets are user-adjustable and are not academic standards. Attainment appears only when framing and speaking pace both have reliable measurements.</p>
        <div className="mt-2 grid gap-3 text-xs sm:grid-cols-3">
          <label className="flex items-center justify-between gap-2">Face framing minimum (%)<input aria-label="Face framing target percent" type="number" min={40} max={100} value={targets.faceFramingMinPercent} onChange={(event) => updateTarget('faceFramingMinPercent', Number(event.target.value))} className="w-20 rounded border border-border bg-background px-2 py-1" /></label>
          <label className="flex items-center justify-between gap-2">Pace minimum (words/min)<input aria-label="Minimum speaking pace target" type="number" min={60} max={250} value={targets.paceMinWpm} onChange={(event) => updateTarget('paceMinWpm', Number(event.target.value))} className="w-20 rounded border border-border bg-background px-2 py-1" /></label>
          <label className="flex items-center justify-between gap-2">Pace maximum (words/min)<input aria-label="Maximum speaking pace target" type="number" min={targets.paceMinWpm} max={300} value={targets.paceMaxWpm} onChange={(event) => updateTarget('paceMaxWpm', Number(event.target.value))} className="w-20 rounded border border-border bg-background px-2 py-1" /></label>
        </div>
      </div>

      <div className="mt-3 rounded-lg border border-border/70 p-3">
        <h4 className="text-xs font-semibold">Measurement-linked coaching</h4>
        {suggestions.length ? <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-muted-foreground">{suggestions.map((item) => <li key={item}>{item}</li>)}</ul> : <p className="mt-2 text-xs text-muted-foreground">No coaching suggestion is available without a measured target difference or supported audio observation.</p>}
        <p className="mt-2 text-[10px] text-muted-foreground">Camera processing stays in the browser. Session storage contains aggregate counts and durations only, not video, frames, landmarks, or raw microphone recordings. No delivery value affects legal evaluator marks.</p>
      </div>
    </section>
  );
}
