'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  LayoutDashboard,
  Play,
  UserPlus,
  Plus,
  Search,
  MessageCircle,
  FileText,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import { useAppStore } from '@/lib/store';
import { LevelSelector } from '@/components/legal/LevelSelector';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { Input } from '@/components/ui/input';
import { mockSimulations, mockPerformanceReports } from '@/data/mock-data';
import { toast } from 'sonner';
import { performanceService, simulationService, courtroomService, certificateService, type BackendSessionHistoryRecord, type BackendUserProgress } from '@/services';
import { httpAuthService, httpPerformanceService, httpSubscriptionService, getAuthToken, getApiBaseUrl } from '@/services/http';
import type { CertificateRecord, Simulation } from '@/types';
import type { CourtlySubscription } from '@/services/interfaces';
import { loadDashboardData } from './dashboard-data.mjs';
import { resolveResumableGuestSession } from './guest-session-launch.mjs';
import { getLevelAccessState, LEVEL_CURRICULUM } from '@/data/level-curriculum.mjs';
import { IS_MOCK_MODE } from '@/lib/runtime-mode';
import { StudentNavigation } from '@/components/layout/StudentNavigation';

export default function DashboardPage() {
  const router = useRouter();
  const {
    currentUser,
    isAuthenticated,
    isGuestMode,
    currentLevel,
    levels,
    guestSession,
    activeSession,
    guestPerformance,
    openAuthModal,
    openCaseFileModal,
    startCourtroomSession,
    setActiveSimulation,
    setActiveCaseFile,
    setActiveSession,
    setGuestSession,
    setCurrentUser,
    setGuestMode,
    resetCourtroomSession,
    isAuthInitialized,
  } = useAppStore();

  const realMode = !IS_MOCK_MODE;

  const [isLaunchingGuest, setIsLaunchingGuest] = useState(false);
  const [isStartingConsultation, setIsStartingConsultation] = useState(false);
  const [studyingCaseId, setStudyingCaseId] = useState<string | null>(null);

  const [selectedPracticeLevel, setSelectedPracticeLevel] = useState<number>(
    isGuestMode ? 1 : currentLevel
  );
  const [activeTab, setActiveTab] = useState<string>('overview');
  const [adminSearchQuery, setAdminSearchQuery] = useState('');

  const [progressData, setProgressData] = useState<BackendUserProgress | null>(null);
  const [isLoadingProgress, setIsLoadingProgress] = useState<boolean>(true);
  const [progressError, setProgressError] = useState<string | null>(null);
  const [isLaunching, setIsLaunching] = useState<boolean>(false);
  const [realSimulations, setRealSimulations] = useState<Simulation[]>([]);
  const [historyState, setHistoryState] = useState<{
    ownerKey: string;
    records: BackendSessionHistoryRecord[];
  } | null>(null);
  const historyOwnerKey = isAuthenticated && currentUser?.id
    ? `user:${currentUser.id}`
    : isGuestMode ? 'guest' : 'anonymous';
  const realHistory = historyState?.ownerKey === historyOwnerKey ? historyState.records : [];
  const [isLoadingScenarios, setIsLoadingScenarios] = useState<boolean>(true);
  const [isHistoryRequestLoading, setIsHistoryRequestLoading] = useState<boolean>(true);
  const isLoadingHistory = isHistoryRequestLoading || (
    realMode && isAuthInitialized && historyState?.ownerKey !== historyOwnerKey
  );
  const [scenarioErrorState, setScenarioErrorState] = useState<{
    ownerKey: string;
    error: string | null;
  } | null>(null);
  const [historyErrorState, setHistoryErrorState] = useState<{
    ownerKey: string;
    error: string | null;
  } | null>(null);
  const scenarioError = scenarioErrorState?.ownerKey === historyOwnerKey
    ? scenarioErrorState.error
    : null;
  const historyError = historyErrorState?.ownerKey === historyOwnerKey
    ? historyErrorState.error
    : null;
  const [issuedCertificate, setIssuedCertificate] = useState<CertificateRecord | null>(null);
  const [certificateVerified, setCertificateVerified] = useState(false);
  const [certificateLoading, setCertificateLoading] = useState(false);
  const [certificateError, setCertificateError] = useState<string | null>(null);
  const [subscriptionState, setSubscriptionState] = useState<{
    ownerKey: string;
    data: CourtlySubscription | null;
    error: string | null;
  } | null>(null);
  const subscriptionOwnerKey = currentUser?.id ? `user:${currentUser.id}` : 'anonymous';
  const subscriptionMatchesUser = subscriptionState?.ownerKey === subscriptionOwnerKey;
  const subscriptionData = subscriptionMatchesUser ? subscriptionState?.data || null : null;
  const subscriptionError = subscriptionMatchesUser ? subscriptionState?.error || null : null;
  const isLoadingSubscription = Boolean(
    realMode && isAuthInitialized && getAuthToken() && !subscriptionMatchesUser,
  );

  useEffect(() => {
    let cancelled = false;
    if (!realMode || !isAuthInitialized) return;
    if (!getAuthToken()) return;
    void httpSubscriptionService.getCurrent().then((result) => {
      if (!cancelled) setSubscriptionState({ ownerKey: subscriptionOwnerKey, data: result, error: null });
    }).catch((error: unknown) => {
      if (!cancelled) {
        setSubscriptionState({
          ownerKey: subscriptionOwnerKey,
          data: null,
          error: error instanceof Error ? error.message : 'Subscription access could not be loaded.',
        });
      }
    });
    return () => { cancelled = true; };
  }, [realMode, isAuthInitialized, isAuthenticated, isGuestMode, currentUser?.id, subscriptionOwnerKey]);

  useEffect(() => {
    let isCancelled = false;

    async function loadProgress() {
      if (!isAuthenticated || isGuestMode) {
        setProgressData(null);
        setProgressError(null);
        setIsLoadingProgress(false);
        return;
      }
      if (!performanceService.getProgress) {
        setIsLoadingProgress(false);
        return;
      }
      setIsLoadingProgress(true);
      setProgressError(null);
      try {
        const result = (await performanceService.getProgress()) as BackendUserProgress;
        if (!isCancelled) {
          setProgressData(result);
        }
      } catch (err: unknown) {
        if (!isCancelled) {
          setProgressError(err instanceof Error ? err.message : 'Failed to load progress data');
        }
      } finally {
        if (!isCancelled) {
          setIsLoadingProgress(false);
        }
      }
    }

    loadProgress();

    return () => {
      isCancelled = true;
    };
  }, [isAuthenticated, isGuestMode]);

  useEffect(() => {
    if (!realMode || !isAuthInitialized) return;
    let cancelled = false;

    const requests = loadDashboardData(
      () => simulationService.getSimulations(),
      () => isAuthenticated && currentUser?.id
        ? httpPerformanceService.getUserSessions()
        : Promise.resolve([]),
    );

    void requests.scenarios.then(({ data, error }) => {
      if (cancelled) return;
      setRealSimulations(data);
      setScenarioErrorState({
        ownerKey: historyOwnerKey,
        error: error
          ? error instanceof Error ? error.message : 'Unable to load available scenarios.'
          : null,
      });
    }).finally(() => {
      if (!cancelled) setIsLoadingScenarios(false);
    });

    void requests.history.then(({ data, error }) => {
      if (cancelled) return;
      setHistoryState({ ownerKey: historyOwnerKey, records: data });
      setHistoryErrorState({
        ownerKey: historyOwnerKey,
        error: error
          ? error instanceof Error ? error.message : 'Unable to load saved session history.'
          : null,
      });
    }).finally(() => {
      if (!cancelled) setIsHistoryRequestLoading(false);
    });

    return () => { cancelled = true; };
  }, [realMode, isAuthInitialized, isAuthenticated, currentUser?.id, historyOwnerKey]);

  const currentLevelObj = levels.find((l) => l.levelNumber === currentLevel) || levels[2];
  const selectedLevelObj = levels.find((l) => l.levelNumber === selectedPracticeLevel) || levels[0];

  // Filter simulations based on selected practice level
  const filteredSimulations = mockSimulations.filter((sim) => {
    if (selectedPracticeLevel === 1) return sim.difficulty === 'beginner';
    if (selectedPracticeLevel === 2) return sim.difficulty === 'beginner' || sim.difficulty === 'intermediate';
    if (selectedPracticeLevel === 3) return sim.difficulty === 'advanced';
    if (selectedPracticeLevel === 4) return sim.difficulty === 'expert';
    if (selectedPracticeLevel === 5) return sim.difficulty === 'expert_plus';
    return sim.difficulty === 'advanced';
  }).slice(0, 3);

  const handleLaunchSimulation = async (simId?: string) => {
    // guestSession is populated only by the guest-auth flow / validated guest
    // bootstrap. Reuse it even if a restored backend session omits that flag.
    const resumableGuestSession = guestSession?.id
      ? guestSession
      : activeSession?.isGuestSession ? activeSession : null;
    let guestSessionNeedsReplacement = false;
    if (realMode && getAuthToken() && resumableGuestSession && (!simId || simId === resumableGuestSession.simulationId)) {
      try {
        const verifiedSession = await resolveResumableGuestSession(
          resumableGuestSession,
          (id: string) => courtroomService.getSession(id),
        );
        if (verifiedSession) {
          // Guest JWTs are bound to this exact session. Reuse only the
          // server-verified, still-active session.
          setGuestMode(true);
          setActiveSession(verifiedSession);
          setGuestSession(verifiedSession);
          router.push('/courtroom');
          return;
        }
        guestSessionNeedsReplacement = true;
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Unable to verify the guest hearing.';
        toast.error(msg);
        return;
      }
    }

    if (realMode && (isGuestMode || !isAuthenticated)) {
      if (isLaunchingGuest) return;
      setIsLaunchingGuest(true);
      try {
        const existingGuestSession = guestSession || (activeSession?.isGuestSession ? activeSession : null);
        const requestedSlug = simId || existingGuestSession?.simulationId || 'contract_breach_demo';
        let verifiedSession = null;
        if (existingGuestSession?.id && getAuthToken()) {
          verifiedSession = await resolveResumableGuestSession(
            existingGuestSession,
            (id: string) => courtroomService.getSession(id),
          );
        }

        const scenario = await simulationService.getSimulationById(requestedSlug);
        if (!scenario) throw new Error('The selected fictional practice case is not available.');
        let session = verifiedSession?.simulationId === scenario.id ? verifiedSession : null;
        if (!session) {
          const created = await httpAuthService.loginAsGuest(scenario.id);
          session = created.session;
          setCurrentUser(created.user);
          setGuestMode(true);
          setGuestSession(session);
          setActiveSession(session);
          resetCourtroomSession();
          startCourtroomSession(scenario.id, session);
        }
        const caseFile = await simulationService.getCaseFile(scenario.id, session.id);
        if (!caseFile) throw new Error('The selected case materials are not included in this plan or active session.');

        if (verifiedSession?.simulationId === scenario.id) {
          setGuestMode(true);
          setActiveSession(verifiedSession);
          setGuestSession(verifiedSession);
        }
        setActiveSimulation(scenario);
        setActiveCaseFile(caseFile);
        router.push('/courtroom');
      } catch (err: unknown) {
        toast.error(err instanceof Error ? err.message : 'Unable to start guest practice.');
      } finally {
        setIsLaunchingGuest(false);
      }
      return;
    }

    if (isGuestMode || !isAuthenticated) {
      if (isLaunchingGuest) return;
      setIsLaunchingGuest(true);
      try {
        const existingGuestSession = guestSession || activeSession;
        if (!getAuthToken() || !existingGuestSession?.id || guestSessionNeedsReplacement) {
          const { user, session } = await httpAuthService.loginAsGuest();
          setCurrentUser(user);
          setGuestMode(true);
          setActiveSession(session);
          setGuestSession(session);
        } else {
          setGuestMode(true);
          setActiveSession(existingGuestSession);
          setGuestSession(existingGuestSession);
        }
        if (guestSessionNeedsReplacement || !existingGuestSession?.id || !useAppStore.getState().isCourtroomActive) {
          setActiveCaseFile(null);
          resetCourtroomSession();
        }
        router.push('/courtroom');
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Unable to start guest courtroom session.';
        toast.error(msg);
      } finally {
        setIsLaunchingGuest(false);
      }
      return;
    }

    if (realMode) {
      if (isLaunching) return;
      setIsLaunching(true);
      try {
        const scenario = simId ? await simulationService.getSimulationById(simId) : null;
        const caseFile = scenario ? await simulationService.getCaseFile(scenario.id) : null;
        if (!scenario || !caseFile) throw new Error('The selected case is not available from the backend.');
        const session = await courtroomService.createSession(scenario.id, 'plaintiff_counsel', 'beginner');
        setActiveSimulation(scenario);
        setActiveCaseFile(caseFile);
        setActiveSession(session);
        resetCourtroomSession();
        startCourtroomSession(scenario.id, session);
        router.push('/courtroom');
      } catch (error) {
        toast.error(error instanceof Error ? error.message : 'Unable to start this courtroom session.');
      } finally {
        setIsLaunching(false);
      }
      return;
    }

    const targetSim = mockSimulations.find((s) => s.id === simId) || mockSimulations[0];
    setActiveSimulation(targetSim);
    startCourtroomSession(targetSim.id);
    router.push('/courtroom');
  };

  const handleStartClientConsultation = async (simId: string) => {
    if (!realMode || isStartingConsultation) return;
    setIsStartingConsultation(true);
    try {
      const scenario = await simulationService.getSimulationById(simId);
      if (!scenario) throw new Error('The selected case is not available from the backend.');

      let session;
      if (isGuestMode || !isAuthenticated) {
        let existing = guestSession || (activeSession?.isGuestSession ? activeSession : null);
        if (existing?.id && getAuthToken()) {
          const verified = await courtroomService.getSession(existing.id);
          if (!verified) throw new Error('Your guest session expired. Return to the dashboard and start a new guest session.');
          existing = verified;
          if (existing.simulationId !== scenario.id) throw new Error('This guest session is bound to a different case.');
          const turns = await courtroomService.getTranscript?.(existing.id);
          if (turns?.some((turn) => turn.speakerId === 'part-student')) {
            throw new Error('Client consultation is available before your first courtroom submission.');
          }
          session = existing;
        } else {
          const created = await httpAuthService.loginAsGuest(scenario.id);
          session = created.session;
          setCurrentUser(created.user);
          setGuestMode(true);
          setGuestSession(session);
        }
      } else {
        session = await courtroomService.createSession(scenario.id, 'plaintiff_counsel', 'beginner');
      }

      const caseFile = await simulationService.getCaseFile(scenario.id, session?.id);
      if (!caseFile) throw new Error('The selected case materials are not included in this plan or active session.');

      setActiveSimulation(scenario);
      setActiveCaseFile(caseFile);
      setActiveSession(session);
      router.push(`/client-consultation?sessionId=${encodeURIComponent(session.id)}`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Unable to open client consultation.');
    } finally {
      setIsStartingConsultation(false);
    }
  };

  const handleStudyCase = async (simId: string) => {
    if (!realMode || studyingCaseId) return;
    setStudyingCaseId(simId);
    try {
      const scenario = await simulationService.getSimulationById(simId);
      if (!scenario) throw new Error('The selected case is not available from the backend.');

      let sessionId = activeSession?.simulationId === scenario.id ? activeSession.id : undefined;
      if (!getAuthToken()) {
        const created = await httpAuthService.loginAsGuest(scenario.id);
        setCurrentUser(created.user);
        setGuestMode(true);
        setGuestSession(created.session);
        setActiveSession(created.session);
        sessionId = created.session.id;
      } else if (isGuestMode && guestSession?.simulationId !== scenario.id) {
        const created = await httpAuthService.loginAsGuest(scenario.id);
        setCurrentUser(created.user);
        setGuestMode(true);
        setGuestSession(created.session);
        setActiveSession(created.session);
        sessionId = created.session.id;
      }

      const caseFile = await simulationService.getCaseFile(scenario.id, sessionId);
      if (!caseFile) throw new Error('The selected case materials are not available under the current plan.');
      setActiveSimulation(scenario);
      setActiveCaseFile(caseFile);
      openCaseFileModal();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Unable to open the case study file.');
    } finally {
      setStudyingCaseId(null);
    }
  };

  const handleClaimCertificate = async () => {
    if (certificateLoading || !progressData?.overall.certificate_eligible) return;
    setCertificateLoading(true);
    setCertificateError(null);
    setCertificateVerified(false);
    try {
      const claimed = await certificateService.claim();
      setIssuedCertificate(claimed);
      if (!claimed.verificationId) throw new Error('The certificate response did not include a verification code.');
      const verified = await certificateService.verify(claimed.verificationId);
      setIssuedCertificate(verified);
      setCertificateVerified(true);
    } catch (error) {
      setCertificateError(error instanceof Error ? error.message : 'Unable to retrieve the certificate.');
    } finally {
      setCertificateLoading(false);
    }
  };

  if (realMode) {
    const availableScenarios = realSimulations.filter((scenario) => scenario.targetLevel === selectedPracticeLevel);
    const accessibleLevelNumbers = isAuthenticated
      ? subscriptionData?.accessible_level_numbers || []
      : [1, 2];
    const selectedLevelAccess = getLevelAccessState(selectedPracticeLevel, accessibleLevelNumbers);
    const selectedLevelProgress = progressData?.levels.find((level) => level.level_number === selectedPracticeLevel);
    const selectedCurriculum = LEVEL_CURRICULUM[selectedPracticeLevel];
    const passedLevels = progressData?.levels.filter((level) => level.status === 'PASSED') || [];
    const allFivePassed = progressData?.levels.length === 5 && passedLevels.length === 5;
    const allFiveBestScoresPresent = allFivePassed && passedLevels.every((level) => level.best_score !== null);
    const certificateAverage = allFiveBestScoresPresent
      ? Math.round((passedLevels.reduce((sum, level) => sum + (level.best_score || 0), 0) / 5) * 10) / 10
      : null;
    const notPassedLevelNumbers = progressData?.levels
      .filter((level) => level.status !== 'PASSED')
      .map((level) => level.level_number) || [];
    const resumableHistorySession = realHistory.find((session) => session.status === 'IN_PROGRESS');
    const canContinuePractice = Boolean(activeSession?.id || resumableHistorySession?.session_id);
    const recentScoredSession = realHistory.find((session) => session.overall_score !== null);

    const handleContinuePractice = async () => {
      const id = activeSession?.id || (resumableHistorySession ? String(resumableHistorySession.session_id) : null);
      if (!id) return;
      try {
        const restored = await courtroomService.getSession(id);
        if (!restored) throw new Error('That hearing is no longer active.');
        setActiveSession(restored);
        if (restored.isGuestSession) setGuestSession(restored);
        router.push('/courtroom');
      } catch (error) {
        toast.error(error instanceof Error ? error.message : 'Unable to resume practice.');
      }
    };

    return (
      <div className="min-h-screen bg-background text-foreground pb-20">
        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
          <section className="flex flex-wrap items-center justify-between gap-6 rounded-2xl border border-[#c9ad69]/35 bg-[#10232e] p-6 text-slate-50 shadow-lg">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-[#d4bd82]">Courtly · Legal practice</p>
              <h1 className="mt-2 font-serif text-2xl font-semibold">{isAuthenticated ? `Welcome back, ${currentUser.fullName}` : 'Your practice dashboard'}</h1>
              <p className="mt-1 text-sm text-slate-300">Choose a case by difficulty. Your academic results are tracked separately from plan access.</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {canContinuePractice && <Button onClick={() => void handleContinuePractice()} className="bg-[#d4bd82] text-[#10232e] hover:bg-[#e4cf96]">Continue Practice</Button>}
              <Link href="/subscription"><Button variant="outline" className="border-[#d4bd82]/50 bg-transparent text-slate-50 hover:bg-white/10">View plans</Button></Link>
              {!isAuthenticated && !isGuestMode && <Button onClick={() => openAuthModal('login')} variant="outline" className="border-slate-500 bg-transparent text-slate-50">Student Login</Button>}
            </div>
            <div className="grid w-full grid-cols-2 gap-3 border-t border-slate-600/70 pt-4 sm:grid-cols-4">
              <div><p className="text-xs text-slate-400">Current plan</p><p className="mt-1 text-sm font-semibold">{isLoadingSubscription ? 'Loading…' : `Courtly ${(subscriptionData?.tier || 'free').toUpperCase()}`}</p></div>
              <div><p className="text-xs text-slate-400">Practice sessions</p><p className="mt-1 text-sm font-semibold">{isLoadingHistory ? 'Loading…' : realHistory.length}</p></div>
              <div><p className="text-xs text-slate-400">Completed assessments</p><p className="mt-1 text-sm font-semibold">{isLoadingHistory ? 'Loading…' : realHistory.filter((session) => session.overall_score !== null).length}</p></div>
              <div><p className="text-xs text-slate-400">Recent score</p><p className="mt-1 text-sm font-semibold">{recentScoredSession?.overall_score == null ? 'No scored assessment yet' : `${recentScoredSession.overall_score}%`}</p></div>
            </div>
          </section>
          <StudentNavigation administrator={currentUser.role === 'administrator'} />
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/20 bg-primary/5 p-4">
            <div>
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Current plan</p>
              <p className="font-semibold">{isLoadingSubscription ? 'Loading plan…' : `Courtly ${(subscriptionData?.tier || 'free').toUpperCase()}`}</p>
              {subscriptionData?.status === 'expired' && <p className="text-xs text-muted-foreground">Pro expired; new hearings use Free access. Active hearings and saved reports remain available.</p>}
              {subscriptionData?.expires_at && subscriptionData.tier === 'pro' && <p className="text-xs text-muted-foreground">Access through {new Date(subscriptionData.expires_at).toLocaleDateString()}</p>}
              {subscriptionError && <p role="alert" className="text-xs text-destructive">{subscriptionError}</p>}
              {subscriptionData?.demo_all_levels && <p className="text-xs text-primary">Demonstration access — not a paid subscription.</p>}
            </div>
            <Link href="/subscription"><Button variant="outline" size="sm">Manage access</Button></Link>
          </section>
          {scenarioError && <p role="alert" className="text-sm text-destructive">Available scenarios could not be loaded: {scenarioError}</p>}
          {isLoadingProgress && isAuthenticated && <p className="text-sm text-muted-foreground">Loading student progress…</p>}
          {progressError && isAuthenticated && <p role="alert" className="text-sm text-destructive">{progressError}</p>}
          <section id="case-library" className="rounded-xl border border-border/70 bg-card p-5 space-y-4">
            <h2 className="font-semibold">Practice Areas & Difficulty</h2>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5" aria-label="Five learning levels">
              {[1, 2, 3, 4, 5].map((level) => {
                const curriculum = LEVEL_CURRICULUM[level];
                const levelCase = realSimulations.find((scenario) => scenario.targetLevel === level);
                const levelProgress = progressData?.levels.find((item) => item.level_number === level);
                const access = getLevelAccessState(level, accessibleLevelNumbers);
                const statusLabel = access.unlocked
                  ? levelProgress?.status || (isAuthenticated && isLoadingProgress ? 'Loading progress' : 'Included')
                  : 'Pro preview';
                return (
                  <button
                    key={level}
                    type="button"
                    aria-pressed={selectedPracticeLevel === level}
                    onClick={() => setSelectedPracticeLevel(level)}
                    className={`min-w-0 rounded-xl border p-4 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 ${selectedPracticeLevel === level ? 'border-primary bg-primary/5 shadow-sm' : 'border-border/70 bg-card hover:border-primary/40 hover:bg-muted/20'}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Level {level}</span>
                      <Badge variant={levelProgress?.status === 'PASSED' ? 'default' : access.unlocked ? 'secondary' : 'outline'} className="max-w-[60%] truncate text-[9px]">
                        {statusLabel}
                      </Badge>
                    </div>
                    <h3 className="mt-2 text-sm font-semibold leading-snug">{curriculum.title}</h3>
                    <p className="mt-1 text-xs font-medium text-primary line-clamp-2">{levelCase?.title || 'Case not available yet'}</p>
                    <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground line-clamp-2">{levelCase?.description || curriculum.focus}</p>
                    {levelCase && <p className="mt-2 text-[10px] capitalize text-muted-foreground">{levelCase.difficulty === 'expert_plus' ? 'Expert+' : levelCase.difficulty}</p>}
                    {levelProgress && !isGuestMode && (
                      <p className="mt-1 text-[10px] text-muted-foreground">
                        {levelProgress.attempts} attempts{levelProgress.best_score === null ? '' : ` · Best ${levelProgress.best_score}%`}
                      </p>
                    )}
                    {!access.unlocked && <p className="mt-1 text-[10px] text-primary">Explore preview · Pro access</p>}
                  </button>
                );
              })}
            </div>
            <div className="rounded-lg bg-muted/30 px-3 py-2">
              <p className="text-sm font-medium">{selectedCurriculum.title}</p>
              <p className="text-xs text-muted-foreground">{selectedCurriculum.focus}</p>
              {isGuestMode || !isAuthenticated ? (
                <p className="mt-1 text-xs text-primary">Guest practice access: this session does not update student progress or certificate eligibility.</p>
              ) : (
                <p className="mt-1 text-xs text-muted-foreground">
                  {selectedLevelProgress ? `${selectedLevelProgress.status} · ${selectedLevelProgress.attempts} attempts${selectedLevelProgress.best_score === null ? '' : ` · Best ${selectedLevelProgress.best_score}%`}` : 'Student progress unavailable'}
                </p>
              )}
            </div>
            {isLoadingScenarios ? <p className="text-sm text-muted-foreground">Loading scenarios…</p> : scenarioError ? null : availableScenarios.length ? (
              <div className="grid gap-3 sm:grid-cols-2">
                {availableScenarios.map((scenario) => (
                  <div key={scenario.id} className="rounded-lg border border-border/60 p-4 space-y-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="font-medium">{scenario.title}</h3>
                        {scenario.isFictional && <Badge variant="outline" className="text-[10px]">Fictional educational case</Badge>}
                        <Badge variant="secondary" className="text-[10px]">{scenario.difficulty === 'expert_plus' ? 'Expert+' : scenario.difficulty}</Badge>
                      </div>
                      <p className="text-sm text-muted-foreground">{scenario.description || scenario.domain}</p>
                      {scenario.learningObjectives.length > 0 && (
                        <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                          {scenario.learningObjectives.slice(0, 3).map((objective) => <li key={objective}>{objective}</li>)}
                        </ul>
                      )}
                    </div>
                    {selectedLevelAccess.unlocked ? (
                      <div className="flex flex-wrap gap-2">
                        {realMode && <Button size="sm" variant="outline" disabled={studyingCaseId !== null} onClick={() => void handleStudyCase(scenario.id)}>
                          {studyingCaseId === scenario.id ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <FileText className="mr-2 h-4 w-4" />} Study case
                        </Button>}
                        <Button size="sm" disabled={isLaunching || isLaunchingGuest || isLoadingSubscription && isAuthenticated} onClick={() => void handleLaunchSimulation(scenario.id)}>
                          <Play className="mr-2 h-4 w-4" /> {isGuestMode || !isAuthenticated ? 'Start Free Practice' : 'Start Practice'}
                        </Button>
                      </div>
                    ) : subscriptionError ? (
                      <Button size="sm" variant="outline" disabled>Plan access could not be verified</Button>
                    ) : (
                      <Link href="/subscription"><Button size="sm" variant="outline">Explore case · Upgrade to Pro</Button></Link>
                    )}
                    {realMode && selectedLevelAccess.unlocked && (
                      <Button size="sm" variant="outline" disabled={isStartingConsultation} onClick={() => void handleStartClientConsultation(scenario.id)}>
                        <MessageCircle className="mr-2 h-4 w-4" /> Consult Client (optional)
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            ) : <p className="text-sm text-muted-foreground">No scenarios are available for this level yet.</p>}
            {!isLoadingScenarios && !scenarioError && selectedPracticeLevel > 1 && availableScenarios.length === 0 && <p className="text-xs text-muted-foreground">No playable case is registered for this level yet.</p>}
            {!selectedLevelAccess.unlocked && <p className="text-xs text-muted-foreground">{subscriptionError ? 'Refresh or sign in again so Courtly can verify your plan before starting a hearing.' : 'This case preview is available on Free. Starting a Level 3–5 hearing requires Courtly Pro; academic progress does not control case access.'}</p>}
            {!isAuthenticated && <Button variant="outline" disabled={isLaunchingGuest} onClick={() => void handleLaunchSimulation()}>Continue as Guest</Button>}
          </section>
          {isAuthenticated && progressData && (
            <section className="rounded-xl border border-border/70 bg-card p-5 space-y-3">
              <h2 className="font-semibold">Level Progress</h2>
              <div className="grid gap-2 sm:grid-cols-5">
                {progressData.levels.map((level) => (
                  <div key={level.level_number} className="rounded-lg border border-border/50 p-3">
                    <p className="font-medium">Level {level.level_number}</p>
                    <p className="text-xs text-muted-foreground">{level.status} · {level.attempts} attempts</p>
                    {level.best_score !== null && <p className="text-sm">Best: {level.best_score}%</p>}
                  </div>
                ))}
              </div>
            </section>
          )}
          {isAuthenticated && (
            <section className="rounded-xl border border-border/70 bg-card p-5 space-y-3">
              <h2 className="font-semibold">Saved Session History</h2>
              {historyError ? <p role="alert" className="text-sm text-destructive">Session history could not be loaded: {historyError}</p> : isLoadingHistory ? <p className="text-sm text-muted-foreground">Loading history…</p> : realHistory.length ? realHistory.map((session) => (
                <div key={session.session_id} className="flex flex-wrap items-center justify-between gap-3 border-t border-border/50 pt-3">
                  <div>
                    <p className="font-medium">{session.case_title || session.case_slug}</p>
                    <p className="text-sm text-muted-foreground">Level {session.level_number} · {session.completed_early ? 'Early evaluation' : session.status} · {session.created_at ? new Date(session.created_at).toLocaleDateString() : 'Date unavailable'}</p>
                  </div>
                  {(session.overall_score !== null || session.completed_early) && (session.completed_early || session.passed !== null) ? (
                    <Link className="text-sm text-primary underline" href={`/performance?sessionId=${encodeURIComponent(String(session.session_id))}`}>
                      {session.completed_early ? (session.overall_score === null ? 'Provisional result ? View feedback' : `${session.overall_score}% ? Provisional ? View feedback`) : `${session.overall_score}% ? ${session.passed ? 'Passed' : 'Not passed'} ? View feedback`}
                    </Link>
                  ) : <span className="text-sm text-muted-foreground">{session.status === 'COMPLETED' ? 'Evaluation unavailable' : 'No evaluation yet'}</span>}
                </div>
              )) : <p className="text-sm text-muted-foreground">No saved courtroom sessions yet. Complete a case to see the session and its evaluation here.</p>}
            </section>
          )}
          {isAuthenticated && (
            <section className="rounded-xl border border-border/70 bg-card p-5 space-y-4">
              <div>
                <h2 className="font-semibold">Honors Certificate</h2>
                <p className="text-sm text-muted-foreground">Eligibility requires all five levels passed and an average best score of at least 90%.</p>
              </div>
              {isLoadingProgress ? <p className="text-sm text-muted-foreground">Checking eligibility from saved progress…</p> : progressError ? (
                <p role="alert" className="text-sm text-destructive">Eligibility could not be verified: {progressError}</p>
              ) : progressData?.overall.certificate_eligible ? (
                <div className="space-y-3">
                  <p className="text-sm font-medium text-primary">Backend confirms you are eligible for the Honors Certificate.</p>
                  {certificateAverage !== null && <p className="text-sm">Average of five best scores: {certificateAverage}%</p>}
                  {!issuedCertificate ? (
                    <Button size="sm" disabled={certificateLoading} onClick={() => void handleClaimCertificate()}>
                      {certificateLoading ? 'Retrieving certificate…' : 'Obtain certificate'}
                    </Button>
                  ) : (
                    <div className="rounded-lg border border-primary/30 bg-primary/5 p-4 space-y-1 text-sm">
                      <p className="font-semibold">{issuedCertificate.title}</p>
                      {issuedCertificate.recipientName && <p>Issued to: {issuedCertificate.recipientName}</p>}
                      {issuedCertificate.assessmentScore !== undefined && <p>Certified average score: {issuedCertificate.assessmentScore}%</p>}
                      {issuedCertificate.issueDate && <p>Issued: {new Date(issuedCertificate.issueDate).toLocaleString()}</p>}
                      {issuedCertificate.verificationId && <p>Verification code: <code>{issuedCertificate.verificationId}</code></p>}
                      {certificateVerified && <p className="text-primary">Public verification endpoint confirmed this certificate.</p>}
                      {issuedCertificate.verificationId && <a className="text-primary underline" href={`${getApiBaseUrl()}/api/v1/certificates/${encodeURIComponent(issuedCertificate.verificationId)}`} target="_blank" rel="noreferrer">Open verification record</a>}
                    </div>
                  )}
                  {certificateError && <p role="alert" className="text-sm text-destructive">{certificateError}</p>}
                </div>
              ) : progressData ? (
                <div className="space-y-2 text-sm">
                  <p className="font-medium">Not eligible yet. The saved backend progress does not meet all certificate requirements.</p>
                  {notPassedLevelNumbers.length > 0 ? (
                    <p className="text-muted-foreground">Levels still to pass: {notPassedLevelNumbers.join(', ')}.</p>
                  ) : certificateAverage === null ? (
                    <p className="text-muted-foreground">A best score is missing for at least one passed level; eligibility cannot be established.</p>
                  ) : (
                    <p className="text-muted-foreground">Current average best score: {certificateAverage}%. The requirement is at least 90% across all five levels.</p>
                  )}
                  <p className="text-xs text-muted-foreground">There are no claim or certificate results to show until the backend marks the account eligible.</p>
                </div>
              ) : <p className="text-sm text-muted-foreground">Progress is not available, so eligibility cannot be determined.</p>}
            </section>
          )}
          {isGuestMode && guestPerformance && <p className="text-sm text-muted-foreground">Your guest session result is available for this visit.</p>}
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background text-foreground pb-20">

      {/* ── Dashboard Sub-Header ── */}
      <div className="border-b border-border/40 bg-card/40 backdrop-blur-xs sticky top-16 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">

          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
              <LayoutDashboard className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-semibold text-foreground">
                  {currentUser?.role === 'administrator'
                    ? 'Administrator Management Portal'
                    : isGuestMode || !isAuthenticated
                      ? 'Guest Practice Dashboard'
                      : `${currentUser?.fullName}'s Dashboard`}
                </h1>
                {isGuestMode && (
                  <Badge variant="outline" className="text-[10px] text-primary border-primary/30 bg-primary/5">
                    Guest Mode
                  </Badge>
                )}
                {currentUser?.role === 'administrator' && (
                  <Badge className="text-[10px] bg-primary text-primary-foreground">
                    Admin Access
                  </Badge>
                )}
              </div>
              <p className="text-[11px] text-muted-foreground">
                Business and Commercial Law • Pakistan product focus
              </p>
            </div>
          </div>

          {/* Quick Navigation Tabs */}
          <div className="flex items-center gap-1.5 overflow-x-auto">
            <Button
              variant={activeTab === 'overview' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('overview')}
              className="text-xs h-8 px-3 font-medium"
            >
              Dashboard
            </Button>
            <Link
              href="/courtroom"
              className="text-xs h-8 px-3 font-medium text-muted-foreground hover:text-foreground inline-flex items-center justify-center rounded-md hover:bg-muted/50 transition-colors"
            >
              Virtual Courtroom
            </Link>
            <Link
              href="/workspace"
              className="text-xs h-8 px-3 font-medium text-muted-foreground hover:text-foreground inline-flex items-center justify-center rounded-md hover:bg-muted/50 transition-colors"
            >
              Legal Workspace
            </Link>
            <Link
              href="/performance"
              className="text-xs h-8 px-3 font-medium text-muted-foreground hover:text-foreground inline-flex items-center justify-center rounded-md hover:bg-muted/50 transition-colors"
            >
              My Performance
            </Link>
            <Button
              variant={activeTab === 'history' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('history')}
              className="text-xs h-8 px-3 font-medium text-muted-foreground hover:text-foreground"
            >
              History
            </Button>
            {currentUser?.role === 'administrator' && (
              <Button
                variant={activeTab === 'admin' ? 'secondary' : 'ghost'}
                size="sm"
                onClick={() => setActiveTab('admin')}
                className="text-xs h-8 px-3 font-medium text-primary hover:text-primary"
              >
                Admin Portal
              </Button>
            )}
          </div>

        </div>
      </div>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-8 space-y-8">

        {/* ══════════════════════════════════════════════════════════
            TAB: OVERVIEW (GUEST vs REGISTERED)
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'overview' && (
          <>
            {/* ── GUEST DASHBOARD VIEW ── */}
            {isGuestMode || !isAuthenticated ? (
              <div className="space-y-8">

                {/* Guest Welcome Banner */}
                <div className="p-6 sm:p-8 rounded-2xl border border-border/80 bg-gradient-to-r from-card via-card to-muted/20 space-y-4">
                  <div className="max-w-2xl space-y-2">
                    <span className="text-xs font-semibold uppercase tracking-wider text-primary">
                      Instant Guest Practice
                    </span>
                    <h2 className="font-serif text-2xl sm:text-3xl font-bold text-foreground">
                      Welcome to Courtly
                    </h2>
                    <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                      Choose your preferred advocacy level and start practicing immediately. No account or credentials required.
                    </p>
                  </div>

                  <div className="pt-2 flex flex-wrap items-center gap-3">
                    <Button
                      onClick={() => handleLaunchSimulation()}
                      disabled={isLaunching || isLaunchingGuest}
                      className="text-xs font-semibold shadow-xs bg-primary text-primary-foreground hover:bg-primary/90 px-5 py-2.5 h-auto"
                    >
                      {isLaunching || isLaunchingGuest ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 mr-2 animate-spin" />
                          Starting Simulation...
                        </>
                      ) : (
                        <>
                          <Play className="w-3.5 h-3.5 mr-2 fill-current" />
                          Start Courtroom Simulation
                        </>
                      )}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => openAuthModal('register')}
                      className="text-xs font-medium border-border hover:bg-muted/50 px-4 py-2.5 h-auto"
                    >
                      <UserPlus className="w-3.5 h-3.5 mr-2" />
                      Save Progress (Create Free Account)
                    </Button>
                  </div>
                </div>

                {/* Level Selection Component */}
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-sm font-semibold text-foreground">Select Practice Difficulty</h3>
                      <p className="text-xs text-muted-foreground">
                        Select any level to preview matching courtroom scenarios and legal challenges.
                      </p>
                    </div>
                  </div>
                  <LevelSelector
                    selectedLevel={selectedPracticeLevel}
                    onSelectLevel={(lvl) => setSelectedPracticeLevel(lvl)}
                  />
                </div>

                {/* Recommended Simulations for Selected Level */}
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-sm font-semibold text-foreground">
                        Recommended Simulations for Level {selectedPracticeLevel}: {selectedLevelObj.title}
                      </h3>
                      <p className="text-xs text-muted-foreground">{selectedLevelObj.description}</p>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {filteredSimulations.map((sim) => (
                      <div
                        key={sim.id}
                        className="p-5 rounded-xl border border-border/70 bg-card hover:border-primary/40 transition-all flex flex-col justify-between space-y-4 shadow-xs"
                      >
                        <div className="space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-muted text-muted-foreground border border-border/50">
                              {sim.domain || sim.legalDomain?.name || 'Commercial Law'}
                            </span>
                            <span className="text-[11px] text-muted-foreground">
                              {sim.estimatedDurationMinutes || sim.estimatedDuration || 18} mins
                            </span>
                          </div>
                          <h4 className="text-sm font-semibold text-foreground leading-snug">{sim.title}</h4>
                          <p className="text-xs text-muted-foreground line-clamp-2">{sim.description}</p>
                        </div>

                        <div className="pt-2 border-t border-border/40 flex items-center justify-between">
                          <span className="text-[11px] font-medium text-primary capitalize">
                            {sim.difficulty}
                          </span>
                          <Button
                            size="sm"
                            onClick={() => handleLaunchSimulation(sim.id)}
                            disabled={isLaunching}
                            className="text-xs h-8 px-3"
                          >
                            {isLaunching ? (
                              <Loader2 className="w-3 h-3 mr-1.5 animate-spin" />
                            ) : (
                              <Play className="w-3 h-3 mr-1.5 fill-current" />
                            )}
                            Enter Courtroom
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Recent Guest Performance (if exists) */}
                <div className="space-y-4">
                  <h3 className="text-sm font-semibold text-foreground">Recent Session Evaluation</h3>
                  {guestPerformance ? (
                    <div className="p-6 rounded-xl border border-border/80 bg-card space-y-4">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-border/40">
                        <div>
                          <p className="text-xs font-semibold text-foreground">Session: {guestPerformance.simulationTitle}</p>
                          <p className="text-[11px] text-muted-foreground">Assessed with Courtly&apos;s official advocacy criteria; case law is not implied</p>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="text-2xl font-bold font-serif text-primary">{guestPerformance.overallScore === null ? '—' : `${guestPerformance.overallScore}%`}</span>
                          <span className="text-xs text-muted-foreground">Overall Score</span>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                        <div className="p-3 rounded-lg bg-muted/40 space-y-1">
                          <span className="font-semibold text-foreground">Observed Strengths:</span>
                          <p className="text-muted-foreground">{guestPerformance.strengthsSummary || guestPerformance.strengths?.[0]}</p>
                        </div>
                        <div className="p-3 rounded-lg bg-muted/40 space-y-1">
                          <span className="font-semibold text-foreground">Areas for Improvement:</span>
                          <p className="text-muted-foreground">{guestPerformance.areasForImprovementSummary || guestPerformance.improvements?.[0]}</p>
                        </div>
                      </div>

                      <div className="flex justify-end pt-2">
                        <Link
                          href="/performance"
                          className="text-xs font-medium border border-border rounded-lg px-3 py-1.5 hover:bg-muted/50 transition-colors inline-flex items-center"
                        >
                          View Full Performance Scorecard
                        </Link>
                      </div>
                    </div>
                  ) : (
                    <div className="p-8 rounded-xl border border-dashed border-border/80 bg-muted/10 text-center space-y-2">
                      <p className="text-xs font-medium text-foreground">No Practice Sessions Completed Yet</p>
                      <p className="text-[11px] text-muted-foreground max-w-sm mx-auto">
                        Launch a simulation above to practice oral submissions and receive instant judicial rubric scoring.
                      </p>
                    </div>
                  )}
                </div>

                {/* Save Progress Prompt */}
                <div className="p-5 rounded-xl border border-primary/20 bg-primary/5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="space-y-1">
                    <p className="text-xs font-semibold text-foreground">Want to save your simulations and track milestones?</p>
                    <p className="text-[11px] text-muted-foreground">
                      Create a free student account to retain your historical scores, research notes, and earn verifiable certificates.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    onClick={() => openAuthModal('register')}
                    className="text-xs whitespace-nowrap"
                  >
                    Create Account
                  </Button>
                </div>

              </div>
            ) : (
              /* ── REGISTERED STUDENT DASHBOARD VIEW ── */
              <div className="space-y-8">

                {/* 1. Welcome & Level Progress Banner */}
                <div className="p-6 sm:p-8 rounded-2xl border border-border/80 bg-gradient-to-r from-card via-card to-muted/20 space-y-6">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="space-y-1">
                      <span className="text-xs font-semibold uppercase tracking-wider text-primary">
                        Student Practice Portal
                      </span>
                      <h2 className="font-serif text-2xl sm:text-3xl font-bold text-foreground">
                        Welcome back, {currentUser?.fullName}
                      </h2>
                      <p className="text-xs text-muted-foreground">
                        {(currentUser?.institution && currentUser?.degreeProgram)
                          ? `${currentUser.institution} • ${currentUser.degreeProgram}`
                          : (currentUser?.institution || currentUser?.degreeProgram || 'Not available yet')}
                      </p>
                    </div>

                    <div className="flex items-center gap-3 bg-muted/60 px-4 py-2.5 rounded-xl border border-border/60">
                      <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center font-serif text-sm font-bold text-primary">
                        {currentUser?.currentLevel != null ? `L${currentUser.currentLevel}` : '—'}
                      </div>
                      <div>
                        <p className="text-xs font-semibold text-foreground">{currentUser?.levelTitle || 'Not available yet'}</p>
                        <p className="text-[11px] text-muted-foreground">
                          {progressData?.overall?.levels_passed != null
                            ? `${progressData.overall.levels_passed} of 5 levels passed`
                            : currentUser?.currentLevel != null
                              ? `Level ${currentUser.currentLevel} of 5`
                              : 'Not available yet'}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Level Progress Bar & Next Milestone */}
                  <div className="space-y-2 pt-2 border-t border-border/40">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-foreground">Level {currentLevel} Milestone Progression</span>
                      <span className="text-primary font-semibold">{currentLevelObj.progressPercentage}% Complete</span>
                    </div>
                    <Progress value={currentLevelObj.progressPercentage} className="h-2" />
                    <div className="flex items-center justify-between text-[11px] text-muted-foreground pt-1">
                      <span>Next milestone: {currentLevelObj.milestones.find(m => !m.isCompleted)?.title || 'Final Assessment'}</span>
                      <span>Min passing score: {currentLevelObj.minPassingScore}%</span>
                    </div>
                  </div>
                </div>

                {/* 2. Quick Key Statistics (4 Clean Cards) */}
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                    <span className="text-[11px] text-muted-foreground">Simulations Completed</span>
                    <p className="text-2xl font-bold font-serif text-foreground">{currentUser?.completedSimulations != null ? currentUser.completedSimulations : 'Not available yet'}</p>
                    <span className="text-[10px] text-muted-foreground">Across 3 domains</span>
                  </div>

                  <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                    <span className="text-[11px] text-muted-foreground">Practice Hours</span>
                    <p className="text-2xl font-bold font-serif text-foreground">{currentUser?.totalPracticeHours != null ? `${currentUser.totalPracticeHours}h` : 'Not available yet'}</p>
                    <span className="text-[10px] text-muted-foreground">Oral advocacy practice</span>
                  </div>

                  <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                    <span className="text-[11px] text-muted-foreground">Average Judicial Score</span>
                    <p className="text-2xl font-bold font-serif text-primary">{currentUser?.averageScore != null ? `${currentUser.averageScore}%` : 'Not available yet'}</p>
                    <span className="text-[10px] text-muted-foreground">+6% from last term</span>
                  </div>

                  <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                    <span className="text-[11px] text-muted-foreground">Current Level</span>
                    <p className="text-2xl font-bold font-serif text-foreground">{currentUser?.currentLevel != null ? `Level ${currentUser.currentLevel}` : 'Not available yet'}</p>
                    <span className="text-[10px] text-muted-foreground">
                      {progressData?.overall?.levels_passed != null
                        ? `${progressData.overall.levels_passed} levels passed`
                        : (currentUser?.levelTitle || 'Not available yet')}
                    </span>
                  </div>
                </div>

                {/* 3. Level Selection Component */}
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-sm font-semibold text-foreground">Learning Levels & Practice Difficulty</h3>
                      <p className="text-xs text-muted-foreground">
                        Select your active practice tier to view curriculum simulations and assessment milestones.
                      </p>
                    </div>
                    {progressData?.overall && (
                      <Badge variant="outline" className="text-xs font-medium border-primary/30 text-primary bg-primary/5">
                        Levels passed: {progressData.overall.levels_passed}
                      </Badge>
                    )}
                  </div>

                  {/* Loading State */}
                  {isLoadingProgress && (
                    <div className="p-3 rounded-xl border border-border/60 bg-card/60 flex items-center justify-center gap-2 text-xs text-muted-foreground">
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" />
                      <span>Loading progress data...</span>
                    </div>
                  )}

                  {/* Error State */}
                  {progressError && (
                    <div className="p-3.5 rounded-xl border border-destructive/40 bg-destructive/10 text-destructive text-xs flex items-center gap-2.5">
                      <AlertCircle className="w-4 h-4 shrink-0" />
                      <span>Failed to load progress: {progressError}</span>
                    </div>
                  )}

                  <LevelSelector
                    selectedLevel={selectedPracticeLevel}
                    onSelectLevel={(lvl) => setSelectedPracticeLevel(lvl)}
                    progressLevels={progressData?.levels}
                  />
                </div>

                {/* 4. Continue Practicing & Recommended Simulations */}
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

                  {/* Last Unfinished / Priority Simulation */}
                  <div className="lg:col-span-1 p-5 rounded-xl border border-primary/30 bg-primary/5 space-y-4 flex flex-col justify-between">
                    <div className="space-y-2">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-primary">
                        Continue Practicing
                      </span>
                      <h4 className="text-base font-semibold text-foreground">
                        Henderson v Caldwell Trading Ltd
                      </h4>
                      <p className="text-xs text-muted-foreground leading-relaxed">
                        Fictional commercial contract dispute. Review the supplied documents and separate agreed facts from disputed claims.
                      </p>
                      <div className="pt-2 flex items-center gap-2 text-[11px] text-muted-foreground">
                        <span>Commercial Law</span>
                        <span>•</span>
                        <span>Stage 4 of 6</span>
                      </div>
                    </div>

                    <Button
                      onClick={() => handleLaunchSimulation('sim-1')}
                      className="w-full text-xs font-semibold shadow-xs"
                    >
                      <Play className="w-3.5 h-3.5 mr-2 fill-current" />
                      Resume Courtroom Hearing
                    </Button>
                  </div>

                  {/* Recommended Practice for Current Level */}
                  <div className="lg:col-span-2 space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-foreground">
                        Recommended Practice (Level {selectedPracticeLevel})
                      </h3>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {filteredSimulations.slice(0, 2).map((sim) => (
                        <div
                          key={sim.id}
                          className="p-4 rounded-xl border border-border/60 bg-card hover:border-border transition-colors space-y-3 flex flex-col justify-between"
                        >
                          <div className="space-y-1.5">
                            <div className="flex items-center justify-between">
                              <span className="text-[10px] font-semibold uppercase px-1.5 py-0.2 rounded bg-muted text-muted-foreground">
                                {sim.domain || sim.legalDomain?.name || 'Commercial Law'}
                              </span>
                              <span className="text-[10px] text-muted-foreground">
                                {sim.estimatedDurationMinutes || sim.estimatedDuration || 18}m
                              </span>
                            </div>
                            <h4 className="text-xs font-semibold text-foreground">{sim.title}</h4>
                            <p className="text-[11px] text-muted-foreground line-clamp-2">{sim.description}</p>
                          </div>

                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleLaunchSimulation(sim.id)}
                            className="w-full text-xs h-8"
                          >
                            Practice Scenario
                          </Button>
                        </div>
                      ))}
                    </div>
                  </div>

                </div>

                {/* 5. Recent Sessions Table & Performance Preview */}
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

                  {/* Recent Sessions List */}
                  <div className="lg:col-span-2 rounded-xl border border-border/70 bg-card p-5 space-y-4">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-foreground">Recent Courtroom Sessions</h3>
                      <button
                        onClick={() => setActiveTab('history')}
                        className="text-xs text-primary hover:underline font-medium"
                      >
                        View All
                      </button>
                    </div>

                    <div className="space-y-2.5">
                      {mockPerformanceReports.slice(0, 3).map((report) => (
                        <div
                          key={report.id}
                          className="p-3 rounded-lg border border-border/40 bg-muted/20 flex items-center justify-between gap-4 text-xs"
                        >
                          <div className="space-y-0.5">
                            <p className="font-semibold text-foreground">{report.simulationTitle}</p>
                            <p className="text-[11px] text-muted-foreground">
                              {report.domain || 'Commercial Law'} • Completed 2026-03-08
                            </p>
                          </div>

                          <div className="flex items-center gap-3">
                            <div className="text-right">
                              <span className="font-bold font-serif text-primary text-sm">{report.overallScore === null ? '—' : `${report.overallScore}%`}</span>
                              <p className="text-[10px] text-muted-foreground">Rubric Score</p>
                            </div>
                            <Link
                              href="/performance"
                              className="h-7 px-2.5 text-xs text-muted-foreground hover:text-foreground inline-flex items-center justify-center rounded-md hover:bg-muted/60 transition-colors"
                            >
                              Review
                            </Link>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Performance Summary Preview Card */}
                  <div className="rounded-xl border border-border/70 bg-card p-5 space-y-4 flex flex-col justify-between">
                    <div className="space-y-3">
                      <h3 className="text-sm font-semibold text-foreground">Advocacy Competencies</h3>
                      <div className="space-y-2.5 text-xs">
                        <div className="space-y-1">
                          <div className="flex justify-between text-[11px]">
                            <span className="text-muted-foreground">Legal Analysis</span>
                            <span className="font-medium text-foreground">82%</span>
                          </div>
                          <Progress value={82} className="h-1.5" />
                        </div>
                        <div className="space-y-1">
                          <div className="flex justify-between text-[11px]">
                            <span className="text-muted-foreground">Courtroom Etiquette</span>
                            <span className="font-medium text-foreground">90%</span>
                          </div>
                          <Progress value={90} className="h-1.5" />
                        </div>
                        <div className="space-y-1">
                          <div className="flex justify-between text-[11px]">
                            <span className="text-muted-foreground">Evidence Tendering</span>
                            <span className="font-medium text-foreground">75%</span>
                          </div>
                          <Progress value={75} className="h-1.5" />
                        </div>
                        <div className="space-y-1">
                          <div className="flex justify-between text-[11px]">
                            <span className="text-muted-foreground">Objection Handling</span>
                            <span className="font-medium text-foreground">68%</span>
                          </div>
                          <Progress value={68} className="h-1.5" />
                        </div>
                      </div>
                    </div>

                    <Link
                      href="/performance"
                      className="w-full text-xs border border-border rounded-lg py-2 inline-flex items-center justify-center hover:bg-muted/50 transition-colors text-foreground font-medium"
                    >
                      View Full Performance Analytics
                    </Link>
                  </div>

                </div>

              </div>
            )}
          </>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB: HISTORY
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'history' && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-semibold text-foreground">Simulation & Session History</h2>
                <p className="text-xs text-muted-foreground">
                  Review past courtroom proceedings, transcripts, judicial rulings, and case briefs.
                </p>
              </div>
            </div>

            <div className="space-y-3">
              {mockPerformanceReports.map((report) => (
                <div
                  key={report.id}
                  className="p-4 rounded-xl border border-border/70 bg-card flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded bg-muted text-muted-foreground">
                        {report.domain || 'Commercial Law'}
                      </span>
                      <span className="text-muted-foreground text-[11px]">Duration: 18 mins</span>
                    </div>
                    <h4 className="text-sm font-semibold text-foreground">{report.simulationTitle}</h4>
                    <p className="text-muted-foreground line-clamp-1">
                      {report.strengthsSummary || report.strengths?.[0] || 'Competent legal submissions'}
                    </p>
                  </div>

                  <div className="flex items-center gap-4 shrink-0">
                    <div className="text-right">
                      <span className="text-base font-bold font-serif text-primary">{report.overallScore === null ? '—' : `${report.overallScore}%`}</span>
                      <p className="text-[10px] text-muted-foreground">Judicial Score</p>
                    </div>
                    <Link
                      href="/performance"
                      className="text-xs border border-border rounded-lg px-3 py-1.5 hover:bg-muted/50 transition-colors inline-flex items-center"
                    >
                      View Scorecard
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB: ADMIN PORTAL (PROTECTED / FACULTY VIEW)
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'admin' && currentUser?.role === 'administrator' && (
          <div className="space-y-8">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-semibold text-foreground">Faculty & Administration Workspace</h2>
                <p className="text-xs text-muted-foreground">
                  Manage academic cohorts, courtroom scenario parameters, statutory knowledge bases, and grading rubrics.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button size="sm" onClick={() => toast.success('New scenario wizard opened')} className="text-xs">
                  <Plus className="w-3.5 h-3.5 mr-1.5" />
                  Create Simulation
                </Button>
              </div>
            </div>

            {/* Admin Metric Cards */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                <span className="text-[11px] text-muted-foreground">Active Students</span>
                <p className="text-2xl font-bold font-serif text-foreground">142</p>
                <span className="text-[10px] text-muted-foreground">Across 4 cohorts</span>
              </div>
              <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                <span className="text-[11px] text-muted-foreground">Published Scenarios</span>
                <p className="text-2xl font-bold font-serif text-foreground">18</p>
                <span className="text-[10px] text-muted-foreground">Pakistan product focus; source review ongoing</span>
              </div>
              <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                <span className="text-[11px] text-muted-foreground">Ingested Statutes</span>
                <p className="text-2xl font-bold font-serif text-foreground">24</p>
                <span className="text-[10px] text-muted-foreground">RAG Vector Indexed</span>
              </div>
              <div className="p-4 rounded-xl border border-border/60 bg-card space-y-1">
                <span className="text-[11px] text-muted-foreground">System Health</span>
                <p className="text-2xl font-bold font-serif text-primary">99.4%</p>
                <span className="text-[10px] text-muted-foreground">AI Evaluation Operational</span>
              </div>
            </div>

            {/* Student Roster Table */}
            <div className="rounded-xl border border-border/70 bg-card p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <h3 className="text-sm font-semibold text-foreground">Student Cohort Management</h3>
                <div className="relative w-full sm:w-64">
                  <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                  <Input
                    type="text"
                    placeholder="Search student or email..."
                    value={adminSearchQuery}
                    onChange={(e) => setAdminSearchQuery(e.target.value)}
                    className="pl-8 text-xs h-8"
                  />
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border/60 text-muted-foreground bg-muted/20">
                    <tr>
                      <th className="py-2.5 px-3 font-medium">Student Name</th>
                      <th className="py-2.5 px-3 font-medium">Institution</th>
                      <th className="py-2.5 px-3 font-medium">Level</th>
                      <th className="py-2.5 px-3 font-medium">Simulations</th>
                      <th className="py-2.5 px-3 font-medium">Avg Score</th>
                      <th className="py-2.5 px-3 font-medium text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/40 text-foreground">
                    <tr>
                      <td className="py-3 px-3 font-semibold">Alex Morgan</td>
                      <td className="py-3 px-3 text-muted-foreground">Commonwealth Law School</td>
                      <td className="py-3 px-3"><Badge variant="outline" className="text-[10px]">Level 3</Badge></td>
                      <td className="py-3 px-3">12</td>
                      <td className="py-3 px-3 font-semibold text-primary">74%</td>
                      <td className="py-3 px-3 text-right">
                        <Button variant="ghost" size="sm" onClick={() => toast.info('Viewing Alex Morgan dossier')} className="h-7 text-xs">
                          Inspect
                        </Button>
                      </td>
                    </tr>
                    <tr>
                      <td className="py-3 px-3 font-semibold">Sarah Jenkins</td>
                      <td className="py-3 px-3 text-muted-foreground">King&apos;s College London</td>
                      <td className="py-3 px-3"><Badge variant="outline" className="text-[10px]">Level 4</Badge></td>
                      <td className="py-3 px-3">19</td>
                      <td className="py-3 px-3 font-semibold text-primary">88%</td>
                      <td className="py-3 px-3 text-right">
                        <Button variant="ghost" size="sm" onClick={() => toast.info('Viewing Sarah Jenkins dossier')} className="h-7 text-xs">
                          Inspect
                        </Button>
                      </td>
                    </tr>
                    <tr>
                      <td className="py-3 px-3 font-semibold">David Chen</td>
                      <td className="py-3 px-3 text-muted-foreground">Oxford Faculty of Law</td>
                      <td className="py-3 px-3"><Badge variant="outline" className="text-[10px]">Level 2</Badge></td>
                      <td className="py-3 px-3">7</td>
                      <td className="py-3 px-3 font-semibold text-primary">69%</td>
                      <td className="py-3 px-3 text-right">
                        <Button variant="ghost" size="sm" onClick={() => toast.info('Viewing David Chen dossier')} className="h-7 text-xs">
                          Inspect
                        </Button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

          </div>
        )}

      </main>
    </div>
  );
}
