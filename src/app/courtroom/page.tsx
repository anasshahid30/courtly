'use client';

// ============================================================
// COURTLY â€” Live Courtroom Page
// Phase 7: Real-Time Courtroom Experience
//
// Key Phase 7 changes:
//   DEF-7B-01: AI transcript entries now use String(turn.id) as canonical ID,
//              matching adaptTurnToTranscriptEntry, eliminating duplicates on
//              page refresh. addTranscriptEntry in the store already deduplicates.
//   DEF-7B-02: Separate isAwaitingAI state from isSubmittingTurn so the UI
//              distinguishes "sending your argument" from "AI is responding".
//   Task 7C  : apiFetch now has a 90 s timeout; orchestration uses 120 s
//              because it may chain two sequential LLM calls.
//   Task 7E  : Participant-specific AI waiting messages derived from stage.
//   Task 7F  : speechService.speak() wired to real HTTP AI turns.
//   Task 7G  : Clear "re-submit to recover" hint when orchestration fails
//              after the student turn has been persisted.
//   Task 7H  : Global action lock prevents conflicting UI actions while any
//              async courtroom operation is in flight.
// ============================================================

import React, { useState, useEffect, useRef, useCallback, useEffectEvent } from 'react';
import Image from 'next/image';
import { useRouter } from 'next/navigation';
import {
  Scale, Mic, Volume2, VolumeX, Play, Pause, Square,
  Gavel, FileText, BookOpen, Send, Clock,
  ArrowRight, AlertTriangle, Loader2, RefreshCw,
  LayoutDashboard, BriefcaseBusiness, BarChart3, ScrollText, UsersRound,
  MessageSquareText, NotebookPen, Video, Settings2,
  ChevronRight, Check, X, Sparkles,
} from 'lucide-react';
import { useAppStore } from '@/lib/store';
import { IS_MOCK_MODE } from '@/lib/runtime-mode';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ObjectionModal } from '@/components/courtroom/ObjectionModal';
import { EvidenceViewerModal } from '@/components/legal/EvidenceViewerModal';
import { PresentationAnalysis } from '@/components/courtroom/PresentationAnalysis';
import { PrivateClientConsultationPanel } from '@/components/courtroom/PrivateClientConsultationPanel';
import { createPresentationCameraSessionOwner } from '@/components/courtroom/presentation-camera-session.mjs';
import type { PresentationCameraSessionOwner } from '@/components/courtroom/presentation-camera-session.mjs';
import { CaseFileModal } from '@/components/legal/CaseFileModal';
import { speechService } from '@/lib/audio';
import type { CourtlySpeechStatus } from '@/lib/courtly-speech.mjs';
import { toast } from 'sonner';
import { httpSimulationService, httpCourtroomService, getApiBaseUrl, getAuthToken, isTimeoutError, CourtroomEvaluationRequestError } from '@/services/http';
import { simulationService } from '@/services';
import { classifySessionRestoration, hasInitialJudgeInstruction, isActiveSessionId, shouldBeginInitialHearing, uniqueTranscriptInOrder } from './session-restoration.mjs';
import { getCourtroomStageMetadata, selectCourtroomCaseData } from './case-data.mjs';
import { stopMediaStream } from './speech-input.mjs';
import { selectAudioRecordingMimeType, supportsAudioRecording } from './audio-recording.mjs';
import { AUDIO_SEGMENT_DURATION_MS, MAX_AUDIO_SEGMENT_BYTES, MAX_CONTINUOUS_RECORDING_MS, applyProgressiveTranscript, appendTranscriptWithoutOverlap, combineRecorderChunks, isExpectedNoSpeechError, mergeTranscriptSegments, shouldTakeTranscriptionSnapshot } from './continuous-speech.mjs';
import { addDeliveryAudioFrame, breakDeliveryAudioInterval, buildVocalDeliverySummary, createDeliveryAggregate, createDeliveryRecording, deliveryStorageKey, finishDeliveryRecording, isEligibleAudioObservation, markDeliveryRecordingSubmitted, measureAudioFrame, parseDeliveryAggregate, removeDeliveryRecording, setRecognizedSpeech, upsertDeliveryRecording } from './delivery-analysis.mjs';
import type { DeliveryRecordingAggregate, VocalDeliverySummary } from './delivery-analysis.mjs';
import { calculateEvaluationEligibility } from './evaluation-eligibility.mjs';
import type { BackendOrchestrationResult } from '@/services/interfaces';
import { COURTROOM_SCRIPT } from '@/data/courtroom-script';
import type { CaseFile } from '@/types';
import { classifyPrivateClientUtterance } from './client-consultation-intent.mjs';


/**
 * Returns a contextually accurate AI waiting message based on the current
 * courtroom stage. These messages describe what is actually happening
 * orchestration-side rather than a generic "please wait" spinner.
 */
function getAiWaitingMessage(stage: number): string {
  switch (stage) {
    case 0:
      return 'Opposing Counsel and the Presiding Judge are considering your submission…';
    case 1:
      return 'Opposing Counsel is preparing a responsive submission…';
    case 2:
      return 'The witness is preparing a response to the question…';
    case 3:
      return 'The witness is responding to the questions…';
    case 4:
      return 'Opposing Counsel is preparing closing submissions…';
    case 5:
      return 'The Presiding Judge is reviewing the record and preparing a determination…';
    default:
      return 'The court is processing the proceeding…';
  }
}

const EVALUATION_LOADING_MESSAGE = 'Generating and retrieving an evaluation of the saved transcript…';
const COURTROOM_STAGES = [
  'Preliminary submissions',
  "Claimant's case",
  'Cross-examination',
  "Respondent's case",
  'Closing submissions',
  'Decision',
] as const;

function readDeliveryAggregate(sessionId: number | string | null | undefined) {
  const sessionKey = sessionId == null ? 'pending' : String(sessionId);
  const aggregate = createDeliveryAggregate(sessionKey);
  if (typeof window === 'undefined' || sessionId == null) return aggregate;
  try {
    const raw = window.localStorage.getItem(deliveryStorageKey(sessionKey));
    return raw ? parseDeliveryAggregate(raw, sessionKey) : aggregate;
  } catch {
    return aggregate;
  }
}

export default function CourtroomPage() {
  const activeBackendSessionId = useAppStore((state) => state.activeSession?.id || state.guestSession?.id || null);
  return <CourtroomSession key={activeBackendSessionId == null ? 'no-session' : String(activeBackendSessionId)} />;
}

function CourtroomSession() {
  const router = useRouter();
  const [cameraSessionOwner] = useState<PresentationCameraSessionOwner>(() => createPresentationCameraSessionOwner(({ event, reason, trackCount }) => {
    if (process.env.NODE_ENV === 'development') console.info('[Courtly camera lifecycle]', { event, reason, trackCount });
  }));
  const {
    activeSimulation,
    currentUser,
    isAuthInitialized,
    activeCaseFile,
    activeSession,
    guestSession,
    setActiveCaseFile,
    setActiveSimulation,
    setActiveSession,
    setGuestSession,
    setLiveTranscript,
    setAdmittedEvidenceIds,
    setRecordedObjections,
    addRecordedObjection,
    setRecentRuling,
    recordedObjections,
    isGuestMode,
    selectedRole,
    selectedDifficulty,
    speechSynthesisEnabled,
    courtroomStage,
    isCourtroomActive,
    isCourtroomPaused,
    activeSpeakerId,
    liveTranscript,
    admittedEvidenceIds,
    sessionTimerSeconds,
    setSelectedRole,
    setSelectedDifficulty,
    setVoiceMode,
    isVoiceMode,
    setSpeechSynthesisEnabled,
    startCourtroomSession,
    pauseCourtroomSession,
    resumeCourtroomSession,
    advanceStage,
    setCourtroomStage,
    setActiveSpeaker,
    addTranscriptEntry,
    openObjectionModal,
    openEvidenceViewer,
    openCaseFileModal,
    tickTimer,
    resetCourtroomSession,
  } = useAppStore();

  const activeBackendSessionId = activeSession?.id || guestSession?.id || null;

  // â”€â”€ Component state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const [inputText, setInputText] = useState('');
  const [microphoneState, setMicrophoneState] = useState<'idle' | 'requesting' | 'listening' | 'processing' | 'error'>('idle');
  const [microphoneError, setMicrophoneError] = useState<string | null>(null);
  const [speechFallbackActive, setSpeechFallbackActive] = useState(false);
  const [microphonePaused, setMicrophonePaused] = useState(false);
  const [recordingElapsedMs, setRecordingElapsedMs] = useState(0);
  const [microphoneLevel, setMicrophoneLevel] = useState(0);
  const [voiceActivityDetected, setVoiceActivityDetected] = useState(false);
  const [initialDeliveryAggregate] = useState(() => readDeliveryAggregate(activeBackendSessionId));
  const [vocalDeliverySummary, setVocalDeliverySummary] = useState<VocalDeliverySummary>(() => buildVocalDeliverySummary(initialDeliveryAggregate));
  const [pendingSpeech, setPendingSpeech] = useState('');
  const [hasRetryableAudio, setHasRetryableAudio] = useState(false);
  const [speechPlaybackStatus, setSpeechPlaybackStatus] = useState<CourtlySpeechStatus>(() => speechService.getStatus());
  const [speechQueueCount, setSpeechQueueCount] = useState(0);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const microphoneAudioChunksRef = useRef<Blob[]>([]);
  const microphoneRecordingTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inputTextRef = useRef('');
  const draftBaseRef = useRef('');
  const lastAutoDraftRef = useRef('');
  const speechSegmentsRef = useRef<Array<{ segmentIndex: number; revision: number; text: string }>>([]);
  const segmentIndexRef = useRef(0);
  const segmentRevisionRef = useRef(0);
  const transcriptionQueueRef = useRef<Array<{ segmentIndex: number; revision: number; blob: Blob }>>([]);
  const transcriptionBusyRef = useRef(false);
  const activeSessionIdRef = useRef<number | string | null>(null);
  const recordingStartedAtRef = useRef(0);
  const deliveryAggregateRef = useRef(initialDeliveryAggregate);
  const deliveryRecordingRef = useRef<DeliveryRecordingAggregate | null>(null);
  const deliveryRecordingIdRef = useRef<string | null>(null);
  const deliveryRecordingActiveRef = useRef(false);
  const deliveryRecordingSequenceRef = useRef(0);
  const lastDeliveryPersistAtRef = useRef(0);
  const lastMicrophoneUiUpdateAtRef = useRef(0);
  const speechPlaybackStatusRef = useRef(speechPlaybackStatus);
  const hiddenPagePauseRef = useRef(false);
  const microphonePausedRef = useRef(false);
  const lastSnapshotAtRef = useRef(0);
  const audioContextRef = useRef<AudioContext | null>(null);
  const rollingSegmentRef = useRef(false);
  const startRecorderSegmentRef = useRef<(() => void) | null>(null);
  const accumulatedRecordingMsRef = useRef(0);
  const activeRecordingSinceRef = useRef(0);
  const currentSegmentStartedAtRef = useRef(0);
  const audioFrameRef = useRef<number | null>(null);
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const microphoneRequestInFlight = useRef(false);
  const microphoneRequestVersion = useRef(0);
  const submissionInFlightRef = useRef(false);
  // Guards the finalize-then-submit path so a spoken argument is posted exactly once
  // even if the user clicks Submit twice while the recording is being finalized.
  const finalizeInFlightRef = useRef(false);
  const beginRequestedSessionIds = useRef<Set<string>>(new Set());
  const [speakingTurnId, setSpeakingTurnId] = useState<string | null>(null);

  const persistDeliveryRecording = useCallback((recording: DeliveryRecordingAggregate) => {
    const sessionId = activeSessionIdRef.current ?? activeBackendSessionId;
    if (sessionId == null) return;
    const sessionKey = String(sessionId);
    if (deliveryAggregateRef.current.sessionId !== sessionKey) {
      deliveryAggregateRef.current = createDeliveryAggregate(sessionKey);
    }
    deliveryAggregateRef.current = upsertDeliveryRecording(deliveryAggregateRef.current, recording);
    try {
      window.localStorage.setItem(deliveryStorageKey(sessionKey), JSON.stringify(deliveryAggregateRef.current));
    } catch {
      // Keep the verified aggregate in memory if browser storage is unavailable.
    }
    setVocalDeliverySummary(buildVocalDeliverySummary(deliveryAggregateRef.current));
  }, [activeBackendSessionId]);
  const persistDeliveryRecordingRef = useRef(persistDeliveryRecording);
  useEffect(() => { persistDeliveryRecordingRef.current = persistDeliveryRecording; }, [persistDeliveryRecording]);

  useEffect(() => { speechPlaybackStatusRef.current = speechPlaybackStatus; }, [speechPlaybackStatus]);

  useEffect(() => {
    const handleVisibilityChange = () => {
      const recorder = mediaRecorderRef.current;
      if (document.visibilityState === 'hidden') {
        if (recorder?.state === 'recording') {
          accumulatedRecordingMsRef.current += Date.now() - activeRecordingSinceRef.current;
          try {
            recorder.pause();
            microphonePausedRef.current = true;
            hiddenPagePauseRef.current = true;
            setMicrophonePaused(true);
            setVoiceActivityDetected(false);
          } catch {
            hiddenPagePauseRef.current = false;
          }
        }
        if (deliveryRecordingRef.current) {
          deliveryRecordingRef.current = breakDeliveryAudioInterval(deliveryRecordingRef.current);
          persistDeliveryRecordingRef.current(deliveryRecordingRef.current);
        }
        return;
      }
      if (hiddenPagePauseRef.current && recorder?.state === 'paused') {
        activeRecordingSinceRef.current = Date.now();
        currentSegmentStartedAtRef.current = Date.now();
        try {
          recorder.resume();
          microphonePausedRef.current = false;
          hiddenPagePauseRef.current = false;
          setMicrophonePaused(false);
        } catch {
          hiddenPagePauseRef.current = false;
          setMicrophoneError('Recording could not resume after returning to the courtroom. Stop and retry the saved audio.');
        }
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => document.removeEventListener('visibilitychange', handleVisibilityChange);
  }, []);

  /**
   * isSubmittingTurn: true while the student turn POST is in flight.
   * isAwaitingAI: true from the moment the student turn is confirmed by the
   *   backend until the orchestration response is fully applied. Provides
   *   a distinct visual phase ("Opposing Counsel is respondingâ€¦").
   */
  const [isSubmittingTurn, setIsSubmittingTurn] = useState(false);
  const [isAwaitingAI, setIsAwaitingAI] = useState(false);

  const [turnError, setTurnError] = useState<string | null>(null);
  /**
   * lastSavedTurnId: holds the backend turn ID of a successfully persisted
   * student turn when the subsequent orchestration call failed. This allows
   * the recovery path to inform the user their text was saved.
   */
  const [lastSavedTurnId, setLastSavedTurnId] = useState<string | null>(null);
  const [lastSavedTurnText, setLastSavedTurnText] = useState<string | null>(null);

  const [isAdvancingStage, setIsAdvancingStage] = useState(false);
  const [stageError, setStageError] = useState<string | null>(null);
  const [isSessionCompleted, setIsSessionCompleted] = useState(false);
  const [isEarlyEvaluationPending, setIsEarlyEvaluationPending] = useState(false);
  const [isFinishingProceeding, setIsFinishingProceeding] = useState(false);
  const [evaluationReportUnavailable, setEvaluationReportUnavailable] = useState(false);
  const [evaluationEligibilityBlocked, setEvaluationEligibilityBlocked] = useState(false);
  const [evaluationFailureMessage, setEvaluationFailureMessage] = useState('Your recorded hearing is preserved. No score is shown until a real report is available. Retry to check again.');
  const [rightPanelTab, setRightPanelTab] = useState<'case' | 'evidence' | 'notes' | 'objections'>('case');
  const [clientConsultationOpen, setClientConsultationOpen] = useState(false);
  const [clientConsultationQuestion, setClientConsultationQuestion] = useState<{ question: string; nonce: number } | null>(null);
  const [clientOrganisationName, setClientOrganisationName] = useState<string | null>(null);
  const [clientContactName, setClientContactName] = useState<string | null>(null);
  const [clientContactRole, setClientContactRole] = useState<string | null>(null);
  const [clientContactLabel, setClientContactLabel] = useState('');
  const clientConsultationQuestionNonce = useRef(0);
  const transcriptListRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    cameraSessionOwner.updateContext({
      sessionId: activeBackendSessionId,
      hearingActive: isCourtroomActive && !isSessionCompleted,
      hearingCompleted: isSessionCompleted,
    });
  }, [activeBackendSessionId, cameraSessionOwner, isCourtroomActive, isSessionCompleted]);

  useEffect(() => () => {
    cameraSessionOwner.release('courtroom-left');
  }, [cameraSessionOwner]);

  /**
   * Ref to track which turn IDs have already been spoken aloud. Prevents
   * duplicate speech when the transcript is synchronized more than once.
   */
  const spokenTurnIds = useRef<Set<string>>(new Set());

  const isCurrentSession = (sessionId: string) => {
    const state = useAppStore.getState();
    return isActiveSessionId(sessionId, state.activeSession?.id, state.guestSession?.id);
  };

  const witnessTurns = liveTranscript.filter((entry) => entry.speakerId === 'part-witness');
  const studentTurns = liveTranscript.filter((entry) => entry.speakerId === 'part-student');
  const evaluationEligibility = calculateEvaluationEligibility(liveTranscript, Boolean(lastSavedTurnId));
  const currentlySpeakingSpeakerId = liveTranscript.find((entry) => entry.id === speakingTurnId)?.speakerId;
  const judgeIsSpeaking = currentlySpeakingSpeakerId === 'part-judge';
  const counselIsSpeaking = currentlySpeakingSpeakerId === 'part-opp-counsel';
  const witnessIsSpeaking = currentlySpeakingSpeakerId === 'part-witness';

  useEffect(() => {
    const transcriptList = transcriptListRef.current;
    if (!transcriptList) return;
    transcriptList.scrollTo({ top: transcriptList.scrollHeight, behavior: 'smooth' });
  }, [liveTranscript.length, liveTranscript[liveTranscript.length - 1]?.text, isAwaitingAI]);

  const isRealSession = isGuestMode || !IS_MOCK_MODE;
  const FOUNDATION_SLUG = 'contract_breach_demo';

  /**
   * Global action lock: true while any async courtroom operation is in flight
   * (turn submit, orchestrate, stage advance, final judgment delivery).
   * Used to disable mutually exclusive controls such as "Raise Objection"
   * and "Advance Stage" while another operation completes.
   */
  const isCourtroomBusy = isSubmittingTurn || isAwaitingAI || isAdvancingStage || isFinishingProceeding;
  const isEvaluationEligible = evaluationEligibility.eligible;

  // â”€â”€ Case Dossier Loading â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const [isDossierLoading, setIsDossierLoading] = useState(isRealSession);
  const [dossierError, setDossierError] = useState<string | null>(null);
  const [fetchedDossier, setFetchedDossier] = useState<CaseFile | null>(null);
  const [restorationResult, setRestorationResult] = useState<{
    key: string;
    error: string | null;
  } | null>(null);
  const restorationCandidateId = activeSession?.id || guestSession?.id || null;
  const restorationKey = restorationCandidateId == null
    ? null
    : `${restorationCandidateId}:${currentUser.id || activeSession?.userId || guestSession?.userId || 'guest'}`;
  const hasRestorationCandidate = restorationCandidateId !== null;
  const restorationError = restorationKey && restorationResult?.key === restorationKey
    ? restorationResult.error
    : null;
  const isRestorationPending = isRealSession && (
    !isAuthInitialized ||
    (hasRestorationCandidate && Boolean(getAuthToken()) && restorationResult?.key !== restorationKey)
  );

  const expectedSimulationId = activeSession?.simulationId || (
      activeSimulation?.id && !activeSimulation.id.startsWith('sim-')
        ? activeSimulation.id
        : FOUNDATION_SLUG
    );

  const loadDossierFromBackend = async () => {
    const slug = expectedSimulationId;
    const dossier = await httpSimulationService.getCaseFile(slug, activeSession?.id);
    if (!dossier) {
      throw new Error('The case dossier could not be retrieved from the server.');
    }
    if (String(dossier.simulationId) !== String(slug)) {
      throw new Error('The server returned a case dossier that does not match this session.');
    }
    return dossier;
  };

  const fetchDossier = async () => {
    setIsDossierLoading(true);
    setDossierError(null);
    try {
      const dossier = await loadDossierFromBackend();
      setFetchedDossier(dossier);
      setActiveCaseFile(dossier);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Unknown error retrieving case dossier.';
      setDossierError(msg);
    } finally {
      setIsDossierLoading(false);
    }
  };

  useEffect(() => {
    if (!isRealSession) return;
    let isCancelled = false;

    async function run() {
      try {
        const dossier = await loadDossierFromBackend();
        if (!isCancelled) {
          setFetchedDossier(dossier);
          setActiveCaseFile(dossier);
          setDossierError(null);
        }
      } catch (err: unknown) {
        if (!isCancelled) {
          const msg = err instanceof Error ? err.message : 'Unknown error retrieving case dossier.';
          setDossierError(msg);
        }
      } finally {
        if (!isCancelled) {
          setIsDossierLoading(false);
        }
      }
    }

    run();
    return () => {
      isCancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isRealSession, activeSimulation?.id]);

  // â”€â”€ Timer interval â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  useEffect(() => {
    let interval: ReturnType<typeof setInterval> | null = null;
    if (isCourtroomActive && !isCourtroomPaused) {
      interval = setInterval(() => { tickTimer(); }, 1000);
    }
    return () => { if (interval) clearInterval(interval); };
  }, [isCourtroomActive, isCourtroomPaused, tickTimer]);

  // â”€â”€ Determine active dossier â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const caseData: CaseFile | null = selectCourtroomCaseData({
    isRealSession,
    expectedSimulationId,
    fetchedDossier,
    activeCaseFile,
  });

  // Participant derivation from case data
  const claimantParty = caseData?.parties?.find(
    (p) => p.role === 'Claimant' || p.role.toLowerCase().includes('claimant')
  );
  const defendantParty = caseData?.parties?.find(
    (p) => p.role === 'Defendant' || p.role.toLowerCase().includes('defendant')
  );
  const witness1 = caseData?.witnesses?.[0] ?? null;
  const witness2 = caseData?.witnesses?.[1] ?? null;
  const studentIsClaimant = selectedRole === 'plaintiff_counsel';
  const studentWitness = studentIsClaimant
    ? caseData?.witnesses?.find((w) => /claimant/i.test(w.role || '')) || witness1
    : caseData?.witnesses?.find((w) => /defendant/i.test(w.role || '')) || witness2 || witness1;
  const opposingWitness = studentIsClaimant
    ? caseData?.witnesses?.find((w) => /defendant/i.test(w.role || '')) || witness2 || witness1
    : caseData?.witnesses?.find((w) => /claimant/i.test(w.role || '')) || witness1;
  const activeWitness = courtroomStage === 3 ? opposingWitness : studentWitness;
  const assignedClient = studentIsClaimant ? claimantParty : defendantParty;
  const assignedClientName = assignedClient?.name || (studentIsClaimant ? 'Claimant' : 'Defendant');
  const clientConsultationAvailable = isRealSession && Boolean(activeBackendSessionId) && !isSessionCompleted && courtroomStage < 5;
  const handleClientIdentity = useCallback((clientName: string, contactName: string | null, role: string | null, label: string) => {
    setClientOrganisationName(clientName);
    setClientContactName(contactName);
    setClientContactRole(role);
    setClientContactLabel(label);
  }, []);

  // Keep the detailed Nova stage copy for that case; other case dossiers use
  // neutral shared stage labels so Level 2â€“5 hearings do not inherit Nova facts.
  const genericStageMetadata = getCourtroomStageMetadata(null, courtroomStage);
  const currentStageMetadata = isRealSession
    ? getCourtroomStageMetadata(caseData, courtroomStage, selectedRole)
    : {
        stageName: COURTROOM_SCRIPT[courtroomStage]?.stageName || genericStageMetadata.stageName,
        stageDescription: COURTROOM_SCRIPT[courtroomStage]?.stageDescription || genericStageMetadata.stageDescription,
      };
  const currentStageName = currentStageMetadata.stageName;
  const currentStageDesc = currentStageMetadata.stageDescription;

  // â”€â”€ Session synchronization â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const syncSessionRecords = async (sessionIdToSync?: string) => {
    const targetSessionId = sessionIdToSync || activeBackendSessionId;
    if (!isRealSession || !targetSessionId || !getAuthToken()) return null;
    try {
      const [sessionInfo, persistedTurns, presentedIds, objections] = await Promise.all([
        httpCourtroomService.getSession(targetSessionId),
        httpCourtroomService.getTranscript(targetSessionId),
        httpCourtroomService.getPresentedEvidence(targetSessionId),
        httpCourtroomService.getObjections(targetSessionId),
      ]);
      if (!isCurrentSession(targetSessionId)) return null;
      if (sessionInfo && typeof sessionInfo.currentStageIndex === 'number') {
        setCourtroomStage(sessionInfo.currentStageIndex);
      }
      if (sessionInfo && (sessionInfo.status === 'completed' || sessionInfo.earlyEvaluationPending)) {
        setIsSessionCompleted(true);
      }
      setIsEarlyEvaluationPending(Boolean(sessionInfo?.earlyEvaluationPending));
      // Replace the full transcript from backend â€” adaptTurnToTranscriptEntry
      // uses String(turn.id) as the canonical ID, matching the IDs used in
      // applyOrchestrationResult. addTranscriptEntry deduplicates by ID so
      // calling setLiveTranscript here is safe and idempotent.
      setLiveTranscript(persistedTurns);
      setAdmittedEvidenceIds(presentedIds);
      setRecordedObjections(objections);
      return persistedTurns;
    } catch {
      // Non-fatal on initial sync; action-level errors surface explicitly.
      return null;
    }
  };

  useEffect(() => {
    if (!isRealSession) return;
    if (!isAuthInitialized) return;

    const candidate = activeSession || guestSession;
    const candidateId = candidate?.id;
    if (!candidateId || !getAuthToken()) return;

    let cancelled = false;
    const currentRestorationKey = `${candidateId}:${currentUser.id || candidate?.userId || 'guest'}`;

    const restore = async () => {
      try {
        // Read-only GETs restore state; this path never posts turns or calls
        // orchestration, so refresh cannot generate duplicate model replies.
        const sessionInfo = await httpCourtroomService.getSession(candidateId);
        if (!sessionInfo) {
          if (cancelled) return;
          setActiveSession(null);
          if (guestSession?.id === candidateId) setGuestSession(null);
          resetCourtroomSession();
          router.replace('/dashboard');
          return;
        }

        const outcome = classifySessionRestoration({
          session: sessionInfo,
          // The session GET is owner-authorized. A just-created guest may not
          // yet have completed the separate /auth/me bootstrap in this tab.
          userId: currentUser.id || candidate?.userId,
          activeMarker: isCourtroomActive,
          transcriptLength: 0,
        });
        if (outcome === 'invalid' || outcome === 'completed') {
          if (cancelled) return;
          setActiveSession(null);
          if (guestSession?.id === candidateId) setGuestSession(null);
          resetCourtroomSession();
          router.replace('/dashboard');
          return;
        }

        const [turns, presentedIds, objections] = await Promise.all([
          httpCourtroomService.getTranscript(candidateId),
          httpCourtroomService.getPresentedEvidence(candidateId),
          httpCourtroomService.getObjections(candidateId),
        ]);
        if (cancelled) return;

        const transcript = uniqueTranscriptInOrder(turns);
        const restoredSession = {
          ...sessionInfo,
          transcript,
          isGuestSession: Boolean(candidate?.isGuestSession || isGuestMode),
        };
        if (outcome === 'docket') {
          // Keep a fresh session at its setup screen; a saved hearing with any
          // server turns is promoted to resume below.
          if (transcript.length > 0) {
            // Continue into the active restoration path.
          } else {
            setActiveSession(restoredSession);
            setCourtroomStage(sessionInfo.currentStageIndex || 0);
            setLiveTranscript([]);
            setAdmittedEvidenceIds(presentedIds);
            setRecordedObjections(objections);
            return;
          }
        }

        const restoredSimulation = await simulationService.getSimulationById(sessionInfo.simulationId);
        const dossier = await httpSimulationService.getCaseFile(sessionInfo.simulationId, candidateId);
        if (cancelled) return;
        if (!dossier) throw new Error('The saved session case could not be loaded.');

        setActiveSimulation(restoredSimulation);
        setFetchedDossier(dossier);
        setActiveCaseFile(dossier);
        setActiveSession(restoredSession);
        if (guestSession?.id === candidateId) setGuestSession(restoredSession);
        setIsSessionCompleted(Boolean(restoredSession.earlyEvaluationPending));
        setIsEarlyEvaluationPending(Boolean(restoredSession.earlyEvaluationPending));
        setCourtroomStage(sessionInfo.currentStageIndex || 0);
        setLiveTranscript(transcript);
        setAdmittedEvidenceIds(presentedIds);
        setRecordedObjections(objections);
        startCourtroomSession(sessionInfo.simulationId, restoredSession);
      } catch (error) {
        if (!cancelled) {
          setRestorationResult({
            key: currentRestorationKey,
            error: error instanceof Error ? error.message : 'Unable to restore this hearing.',
          });
        }
      } finally {
        if (!cancelled) {
          setRestorationResult((current) => current?.key === currentRestorationKey
            ? current
            : { key: currentRestorationKey, error: null });
        }
      }
    };

    void restore();
    return () => { cancelled = true; };
    // Restoration is intentionally keyed to the persisted session/auth state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isRealSession, isAuthInitialized, activeBackendSessionId, currentUser.id]);

  // â”€â”€ Speech helper â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  /**
   * Speaks an AI turn aloud, guarded by:
   *  1. speechSynthesisEnabled toggle.
   *  2. spokenTurnIds set â€” prevents the same turn ID being spoken twice
   *     (e.g. after a transcript sync that re-adds an already-spoken entry).
   *  3. Only AI speaker types are spoken â€” student turns are never narrated.
   */
  const speakAiTurn = useCallback((
    turnId: string,
    text: string,
    speakerType: string,
  ) => {
    if (!speechSynthesisEnabled) return;
    if (spokenTurnIds.current.has(turnId)) return;
    if (speakerType === 'learner') return;

    spokenTurnIds.current.add(turnId);

    const role =
      speakerType === 'judge'
        ? 'judge'
        : speakerType === 'opposing_counsel'
        ? 'opposing_counsel'
        : 'witness';

    speechService.speak(
      text,
      role,
      () => setSpeakingTurnId(turnId),
      () => setSpeakingTurnId((current) => current === turnId ? null : current),
      () => setSpeechPlaybackStatus('unavailable'),
    );
  }, [speechSynthesisEnabled]);

  useEffect(() => speechService.subscribe((status, queued) => {
    setSpeechPlaybackStatus(status);
    setSpeechQueueCount(queued);
  }), []);

  const replayTranscriptEntry = useCallback((entry: (typeof liveTranscript)[number]) => {
    if (entry.speakerId === 'part-student') return;
    const role = entry.speakerId === 'part-judge' ? 'judge' : entry.speakerId === 'part-opp-counsel' ? 'opposing_counsel' : 'witness';
    speechService.speak(entry.text, role, () => setSpeakingTurnId(entry.id), () => setSpeakingTurnId((current) => current === entry.id ? null : current), () => setSpeechPlaybackStatus('unavailable'));
  }, []);

  const updateSpeechDraft = useCallback(() => {
    const speech = mergeTranscriptSegments(speechSegmentsRef.current);
    if (deliveryRecordingRef.current && deliveryRecordingIdRef.current) {
      const recognized = setRecognizedSpeech(deliveryRecordingRef.current, speech);
      deliveryRecordingRef.current = recognized;
      persistDeliveryRecording(recognized);
    }
    const result = applyProgressiveTranscript({
      baseDraft: draftBaseRef.current,
      speech,
      currentDraft: inputTextRef.current,
      lastAutoDraft: lastAutoDraftRef.current,
    });
    if (inputTextRef.current === lastAutoDraftRef.current) {
      inputTextRef.current = result.draft;
      inputTextRef.current = result.draft; setInputText(result.draft);
    }
    lastAutoDraftRef.current = result.lastAutoDraft;
    setPendingSpeech(result.pendingSpeech);
  }, [persistDeliveryRecording]);

  const drainTranscriptionQueue = useCallback(async () => {
    if (transcriptionBusyRef.current) return;
    transcriptionBusyRef.current = true;
    try {
      while (transcriptionQueueRef.current.length) {
        const item = transcriptionQueueRef.current.shift()!;
        const sessionId = activeSessionIdRef.current;
        const requestVersion = microphoneRequestVersion.current;
        if (sessionId == null) continue;
        try {
          const result = await httpCourtroomService.transcribeAudio(String(sessionId), item.blob);
          if (requestVersion !== microphoneRequestVersion.current) continue;
          const current = speechSegmentsRef.current.find((entry) => entry.segmentIndex === item.segmentIndex);
          if (!current || item.revision >= current.revision) {
            speechSegmentsRef.current = speechSegmentsRef.current.filter((entry) => entry.segmentIndex !== item.segmentIndex);
            speechSegmentsRef.current.push({ segmentIndex: item.segmentIndex, revision: item.revision, text: result.text || '' });
            updateSpeechDraft();
          }
          setHasRetryableAudio(false);
          setMicrophoneError(null);
        } catch (error) {
          if (requestVersion !== microphoneRequestVersion.current) continue;
          if (!isExpectedNoSpeechError(error)) {
            transcriptionQueueRef.current.unshift(item);
            setHasRetryableAudio(true);
            setMicrophoneError(error instanceof Error ? `${error.message} Recorded audio is retained. Retry transcription when ready.` : 'Transcription failed. Recorded audio is retained.');
            if (!mediaRecorderRef.current && !microphoneStreamRef.current) setMicrophoneState('error');
            break;
          }
        }
      }
    } finally {
      transcriptionBusyRef.current = false;
      if (!transcriptionQueueRef.current.length && !mediaRecorderRef.current && !microphoneStreamRef.current) setMicrophoneState('idle');
    }
  }, [updateSpeechDraft]);

  const enqueueSnapshot = useCallback((final = false) => {
    const recorder = mediaRecorderRef.current;
    const chunks = microphoneAudioChunksRef.current;
    if (!chunks.length) return;
    const blob = combineRecorderChunks(chunks, recorder?.mimeType || chunks[0]?.type || 'audio/webm');
    if (!blob) return;
    if (blob.size > MAX_AUDIO_SEGMENT_BYTES) {
      setMicrophoneError('A recording segment exceeded the 10 MB upload limit. Stop and submit the recognized words, or use typed input.');
      setMicrophoneState('error');
      rollingSegmentRef.current = false;
      if (recorder && recorder.state !== 'inactive') {
        try { recorder.stop(); } catch { /* Final cleanup runs through the recorder stop handler. */ }
      } else {
        stopMediaStream(microphoneStreamRef.current);
        microphoneStreamRef.current = null;
      }
      return;
    }
    const segmentIndex = segmentIndexRef.current;
    const revision = ++segmentRevisionRef.current;
    transcriptionQueueRef.current = transcriptionQueueRef.current.filter((item) => item.segmentIndex !== segmentIndex);
    transcriptionQueueRef.current.push({ segmentIndex, revision, blob });
    if (final) segmentIndexRef.current += 1;
    void drainTranscriptionQueue();
  }, [drainTranscriptionQueue]);

  const startRecorderSegment = useCallback(() => {
    const stream = microphoneStreamRef.current;
    if (!stream) return;
    const mimeType = selectAudioRecordingMimeType(MediaRecorder);
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    mediaRecorderRef.current = recorder;
    microphoneAudioChunksRef.current = [];
    segmentRevisionRef.current = 0;
    lastSnapshotAtRef.current = 0;
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) microphoneAudioChunksRef.current.push(event.data);
    };
    recorder.onerror = () => {
      setMicrophoneError('Microphone recording was interrupted. Finalizing the captured audio for transcription.');
      setMicrophoneState('processing');
      try {
        if (recorder.state !== 'inactive') recorder.stop();
      } catch {
        enqueueSnapshot(true);
        mediaRecorderRef.current = null;
        stopMediaStream(microphoneStreamRef.current);
        microphoneStreamRef.current = null;
      }
    };
    recorder.onstop = () => {
      if (rollingSegmentRef.current && microphoneStreamRef.current) {
        rollingSegmentRef.current = false;
        currentSegmentStartedAtRef.current = Date.now();
        enqueueSnapshot(true);
        setMicrophoneState('listening');
        startRecorderSegmentRef.current?.();
        return;
      }
      enqueueSnapshot(true);
      mediaRecorderRef.current = null;
      stopMediaStream(microphoneStreamRef.current);
      microphoneStreamRef.current = null;
      deliveryRecordingActiveRef.current = false;
      setVoiceActivityDetected(false);
      if (deliveryRecordingRef.current && deliveryRecordingIdRef.current) {
        const activeDurationMs = accumulatedRecordingMsRef.current + (microphonePausedRef.current ? 0 : Date.now() - activeRecordingSinceRef.current);
        const recognized = setRecognizedSpeech(deliveryRecordingRef.current, mergeTranscriptSegments(speechSegmentsRef.current));
        const finished = finishDeliveryRecording(recognized, { activeDurationMs });
        deliveryRecordingRef.current = finished;
        persistDeliveryRecordingRef.current(finished);
      }
      if (!transcriptionBusyRef.current && !transcriptionQueueRef.current.length) setMicrophoneState('idle');
    };
    recorder.start(250);
  }, [enqueueSnapshot]);
  useEffect(() => { startRecorderSegmentRef.current = startRecorderSegment; }, [startRecorderSegment]);

  const stopMicrophone = useCallback((abort = false) => {
    const recorder = mediaRecorderRef.current;
    if (microphoneRecordingTimeoutRef.current) {
      clearInterval(microphoneRecordingTimeoutRef.current);
      microphoneRecordingTimeoutRef.current = null;
    }
    if (audioFrameRef.current != null) cancelAnimationFrame(audioFrameRef.current);
    audioFrameRef.current = null;
    if (audioContextRef.current) { void audioContextRef.current.close(); audioContextRef.current = null; }
    setMicrophoneLevel(0);
    setVoiceActivityDetected(false);
    if (abort) {
      microphoneRequestVersion.current += 1;
      microphoneRequestInFlight.current = false;
      transcriptionQueueRef.current = [];
      if (recorder) {
        recorder.ondataavailable = null; recorder.onerror = null; recorder.onstop = null;
        try { if (recorder.state !== 'inactive') recorder.stop(); } catch { /* Already stopped. */ }
      }
      mediaRecorderRef.current = null;
      microphoneAudioChunksRef.current = [];
      stopMediaStream(microphoneStreamRef.current); microphoneStreamRef.current = null;
      if (deliveryRecordingActiveRef.current && deliveryRecordingIdRef.current) {
        deliveryAggregateRef.current = removeDeliveryRecording(deliveryAggregateRef.current, deliveryRecordingIdRef.current);
        try {
          window.localStorage.setItem(deliveryStorageKey(deliveryAggregateRef.current.sessionId), JSON.stringify(deliveryAggregateRef.current));
        } catch { /* The cancelled recording is also discarded from memory below. */ }
        setVocalDeliverySummary(buildVocalDeliverySummary(deliveryAggregateRef.current));
      }
      deliveryRecordingActiveRef.current = false;
      deliveryRecordingRef.current = null;
      deliveryRecordingIdRef.current = null;
      hiddenPagePauseRef.current = false;
      setMicrophonePaused(false); setMicrophoneState('idle');
      return;
    }
    if (recorder && recorder.state !== 'inactive') {
      setMicrophoneState('processing');
      try { recorder.stop(); } catch { /* Browser may already be stopping. */ }
    } else {
      stopMediaStream(microphoneStreamRef.current); microphoneStreamRef.current = null;
    }
  }, []);

  const startMicrophone = async () => {
    if (microphoneRequestInFlight.current || mediaRecorderRef.current || isCourtroomBusy || isSessionCompleted || (isRealSession && courtroomStage >= 5)) return;
    if (isAwaitingAI) { setMicrophoneError('Wait for the AI participant to finish generating a response before recording.'); setMicrophoneState('error'); return; }
    if (!isRealSession || !activeBackendSessionId || !getAuthToken()) { setSpeechFallbackActive(true); setMicrophoneState('error'); setMicrophoneError('Whisper voice input requires an authenticated live courtroom session. Text-only fallback is active.'); return; }
    if (typeof navigator === 'undefined' || !supportsAudioRecording(window)) { setMicrophoneState('error'); setSpeechFallbackActive(true); setMicrophoneError('Microphone recording is unsupported in this browser. Text-only fallback is active.'); return; }
    setMicrophoneError(null); microphoneRequestInFlight.current = true;
    speechService.cancel();
    setSpeakingTurnId(null);
    const requestVersion = ++microphoneRequestVersion.current; setMicrophoneState('requesting');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (requestVersion !== microphoneRequestVersion.current) { stopMediaStream(stream); return; }
      microphoneRequestInFlight.current = false;
      if (isCourtroomBusy || isSessionCompleted || courtroomStage >= 5) { stopMediaStream(stream); setMicrophoneState('idle'); return; }
      microphoneStreamRef.current = stream; activeSessionIdRef.current = activeBackendSessionId;
      deliveryRecordingSequenceRef.current += 1;
      const deliveryRecordingId = `${Date.now().toString(36)}-${deliveryRecordingSequenceRef.current}`;
      deliveryRecordingIdRef.current = deliveryRecordingId;
      deliveryRecordingRef.current = createDeliveryRecording(deliveryRecordingId, courtroomStage);
      deliveryRecordingActiveRef.current = true;
      hiddenPagePauseRef.current = false;
      persistDeliveryRecordingRef.current(deliveryRecordingRef.current);
      draftBaseRef.current = inputTextRef.current; lastAutoDraftRef.current = inputTextRef.current;
      speechSegmentsRef.current = []; segmentIndexRef.current = 0; segmentRevisionRef.current = 0;
      transcriptionQueueRef.current = []; setPendingSpeech(''); setRecordingElapsedMs(0);
      accumulatedRecordingMsRef.current = 0; activeRecordingSinceRef.current = Date.now(); currentSegmentStartedAtRef.current = Date.now();
      recordingStartedAtRef.current = Date.now(); setSpeechFallbackActive(false);
      try {
        const context = new AudioContext(); const analyser = context.createAnalyser(); analyser.fftSize = 256;
        context.createMediaStreamSource(stream).connect(analyser); audioContextRef.current = context;
        const samples = new Uint8Array(analyser.fftSize);
        const meter = () => {
          const now = performance.now();
          if (now - lastMicrophoneUiUpdateAtRef.current >= 100) {
            lastMicrophoneUiUpdateAtRef.current = now;
            analyser.getByteTimeDomainData(samples);
            const level = measureAudioFrame(samples);
            if (level) {
              const paused = microphonePausedRef.current;
              const aiSpeechActive = speechPlaybackStatusRef.current === 'speaking' || speechPlaybackStatusRef.current === 'queued';
              const voiceActive = level.rms >= Math.max(0.012, (deliveryRecordingRef.current?.noiseFloorRms ?? 0.005) * 2.5);
              const eligible = isEligibleAudioObservation({
                pageVisible: !document.hidden,
                micActive: deliveryRecordingActiveRef.current,
                paused,
                aiSpeechActive,
              });
              setMicrophoneLevel(paused ? 0 : Math.min(100, Math.round(level.rms * 350)));
              setVoiceActivityDetected(eligible && voiceActive);
              if (deliveryRecordingRef.current && deliveryRecordingIdRef.current) {
                const activeDurationMs = accumulatedRecordingMsRef.current + (paused ? 0 : Date.now() - activeRecordingSinceRef.current);
                const next = addDeliveryAudioFrame(deliveryRecordingRef.current, {
                  rms: level.rms,
                  peak: level.peak,
                  timestampMs: now,
                  activeDurationMs,
                  eligible,
                });
                deliveryRecordingRef.current = next;
                if (now - lastDeliveryPersistAtRef.current >= 1000) {
                  lastDeliveryPersistAtRef.current = now;
                  persistDeliveryRecordingRef.current(next);
                }
              }
            }
          }
          audioFrameRef.current = requestAnimationFrame(meter);
        };
        meter();
      } catch { setMicrophoneLevel(0); }
      setMicrophoneState('listening'); microphonePausedRef.current = false; setMicrophonePaused(false); startRecorderSegment();
      microphoneRecordingTimeoutRef.current = setInterval(() => {
        const elapsed = accumulatedRecordingMsRef.current + (microphonePausedRef.current ? 0 : Date.now() - activeRecordingSinceRef.current); setRecordingElapsedMs(elapsed);
        if (elapsed >= MAX_CONTINUOUS_RECORDING_MS) { setMicrophoneError('The 10 minute recording limit was reached. Your transcription is being finalized.'); stopMicrophone(); return; }
        const recorder = mediaRecorderRef.current;
        if (!recorder || recorder.state !== 'recording') return;
        const segmentElapsed = Date.now() - currentSegmentStartedAtRef.current;
        if (segmentElapsed >= AUDIO_SEGMENT_DURATION_MS - 500) { rollingSegmentRef.current = true; recorder.stop(); return; }
        if (shouldTakeTranscriptionSnapshot(segmentElapsed, lastSnapshotAtRef.current)) {
          // MediaRecorder already emits timesliced chunks every 250 ms. Snapshot
          // only those delivered chunks. requestData() plus a guessed timeout
          // could race ondataavailable and produce an incomplete WebM snapshot.
          lastSnapshotAtRef.current = segmentElapsed;
          enqueueSnapshot(false);
        }
      }, 500);
    } catch (error) {
      if (requestVersion !== microphoneRequestVersion.current) return;
      microphoneRequestInFlight.current = false; stopMediaStream(microphoneStreamRef.current); microphoneStreamRef.current = null;
      const denied = error instanceof DOMException && (error.name === 'NotAllowedError' || error.name === 'PermissionDeniedError');
      setMicrophoneError(denied ? 'Microphone permission was denied. Allow microphone access in browser settings. Text-only fallback is active.' : 'Microphone could not be started. Check browser permission and try again. Text-only fallback is active.');
      setSpeechFallbackActive(true); setMicrophoneState('error');
    }
  };

  const toggleMicrophonePause = () => {
    const recorder = mediaRecorderRef.current;
    if (!recorder) return;
    if (recorder.state === 'recording') { accumulatedRecordingMsRef.current += Date.now() - activeRecordingSinceRef.current; recorder.pause(); microphonePausedRef.current = true; setMicrophonePaused(true); setVoiceActivityDetected(false); }
    else if (recorder.state === 'paused') { activeRecordingSinceRef.current = Date.now(); currentSegmentStartedAtRef.current = Date.now(); recorder.resume(); microphonePausedRef.current = false; setMicrophonePaused(false); }
  };

  const retryTranscription = () => { setMicrophoneError(null); void drainTranscriptionQueue(); };

  useEffect(() => () => {
    microphoneRequestVersion.current += 1;
    microphoneRequestInFlight.current = false;
    if (microphoneRecordingTimeoutRef.current) clearInterval(microphoneRecordingTimeoutRef.current);
    const recorder = mediaRecorderRef.current;
    if (recorder) {
      recorder.onstop = null;
      recorder.onerror = null;
      recorder.ondataavailable = null;
      try { if (recorder.state !== 'inactive') recorder.stop(); } catch { /* Already stopped. */ }
    }
    mediaRecorderRef.current = null;
    microphoneAudioChunksRef.current = [];
    stopMediaStream(microphoneStreamRef.current);
    microphoneStreamRef.current = null;
    speechService.cancel();
  }, []);

  // â”€â”€ Orchestration result applier â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  /**
   * Applies the OrchestrationResultOut returned from POST /orchestrate.
   *
   * Key Phase 7 fix (DEF-7B-01):
   *   AI turns are now identified by String(t.id) â€” the canonical backend ID â€”
   *   instead of the previous `orch-turn-${t.id}` prefix. This matches the ID
   *   produced by adaptTurnToTranscriptEntry, so after a page refresh and
   *   syncSessionRecords(), addTranscriptEntry's deduplication guard correctly
   *   prevents the same turn appearing twice.
   */
  const opposingCounselName = (studentIsClaimant ? defendantParty?.counsel : claimantParty?.counsel) || 'Opposing Counsel';
  const firstWitnessName = studentWitness?.name || 'Witness';
  const secondWitnessName = opposingWitness?.name || 'Witness';
  const currentSpeakerNames = {
    counselName: opposingCounselName,
    firstWitnessName,
    secondWitnessName,
  };

  const applyOrchestrationResult = useCallback((
    orchResult: BackendOrchestrationResult,
    stageOverride: number | undefined,
    speakerNames: { counselName: string; firstWitnessName: string; secondWitnessName: string },
  ) => {
    if (!activeBackendSessionId || !isCurrentSession(activeBackendSessionId)) return;
    const activeStage = stageOverride ?? orchResult.current_stage ?? courtroomStage;
    if (orchResult?.turns_generated && orchResult.turns_generated.length > 0) {
      setLastSavedTurnId(null);
      setLastSavedTurnText(null);
      setTurnError(null);
      for (const t of orchResult.turns_generated) {
        const speakerId =
          t.speaker_type === 'judge'
            ? 'part-judge'
            : t.speaker_type === 'opposing_counsel'
            ? 'part-opp-counsel'
            : 'part-witness';

        const speakerName =
          t.speaker_type === 'judge'
            ? 'Presiding Judge'
            : t.speaker_type === 'opposing_counsel'
            ? speakerNames.counselName
            : (typeof t.metadata?.witness_name === 'string'
                ? t.metadata.witness_name
                : (activeStage === 3 ? speakerNames.secondWitnessName : speakerNames.firstWitnessName));

        const speakerRole =
          t.speaker_type === 'judge'
            ? 'Presiding Judge'
            : t.speaker_type === 'opposing_counsel'
            ? 'Opposing Counsel'
            : 'Sworn Witness';

        // Canonical ID: String(t.id) â€” matches adaptTurnToTranscriptEntry.
        const canonicalId = String(t.id);

        addTranscriptEntry({
          id: canonicalId,
          speakerId,
          speakerName,
          speakerRole,
          text: t.text,
          // Eligibility is computed from the persisted transcript contract,
          // which requires an explicit stage for the Judge opening.
          stage: String(t.stage_index),
          timestamp: new Date(t.created_at || Date.now()).toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
          }),
          generationSource: typeof t.metadata?.generation_source === 'string'
            ? t.metadata.generation_source
            : undefined,
          isKeyMoment: t.speaker_type === 'judge' && Boolean(orchResult.session_completed),
        });

        // Task 7F: speak the AI turn if synthesis is enabled.
        speakAiTurn(canonicalId, t.text, t.speaker_type);
      }
      const deferredWitnessRequest = orchResult.turns_generated.find(
        (turn) => turn.metadata?.procedural_action === 'witness_request_deferred',
      );
      if (deferredWitnessRequest) {
        setStageError('Witness request noted. Use Advance stage to complete the opening submissions and enter Examination-in-Chief.');
      }
    }

    if (orchResult?.objection) {
      const obj = orchResult.objection;
      const rulingEntry = {
        id: `obj-${obj.id}`,
        objectionId: String(obj.id),
        type: obj.objection_type,
        ruling: obj.ruling as 'pending' | 'sustained' | 'overruled',
        reasoning: obj.reasoning || obj.grounds,
        scoreImpact: 0,
        timestamp: obj.created_at,
      };
      addRecordedObjection(rulingEntry);
      setRecentRuling(rulingEntry);
    }

    if (orchResult?.active_speaker) {
      const speakerIdMap: Record<string, string> = {
        judge: 'part-judge',
        opposing_counsel: 'part-opp-counsel',
        witness: 'part-witness',
        learner: 'part-student',
      };
      setActiveSpeaker(speakerIdMap[orchResult.active_speaker] || 'part-student');
    }

    if (orchResult?.current_stage !== undefined && orchResult.current_stage !== courtroomStage) {
      setCourtroomStage(orchResult.current_stage);
    }

    if (orchResult?.session_completed) {
      setIsSessionCompleted(true);
      toast.info('The court proceeding has formally concluded.');
    }
  }, [
    activeBackendSessionId,
    courtroomStage,
    addTranscriptEntry, addRecordedObjection, setRecentRuling,
    setActiveSpeaker, setCourtroomStage, speakAiTurn,
  ]);

  const beginHearing = useCallback(async (
    sessionId: string,
    speakerNames: typeof currentSpeakerNames,
  ) => {
    if (beginRequestedSessionIds.current.has(sessionId)) return;
    beginRequestedSessionIds.current.add(sessionId);
    setStageError(null);
    setIsAwaitingAI(true);
    setActiveSpeaker('part-judge');
    try {
      const result = await httpCourtroomService.orchestrate(
        sessionId,
        { requested_action: 'begin' },
        { timeoutMs: 120_000 },
      );
      if (!isCurrentSession(sessionId)) return;
      if (!hasInitialJudgeInstruction(result)) {
        throw new Error('The backend returned no initial Judge instruction. The hearing has not started; please retry after the service is available.');
      }
      applyOrchestrationResult(result, 0, speakerNames);
    } catch (error) {
      if (!isCurrentSession(sessionId)) return;
      beginRequestedSessionIds.current.delete(sessionId);
      setActiveSpeaker('part-student');
      const message = error instanceof Error ? error.message : 'The Judge could not begin the hearing.';
      setStageError(`The opening instruction could not be generated: ${message}`);
    } finally {
      setIsAwaitingAI(false);
    }
  }, [applyOrchestrationResult, setActiveSpeaker]);

  // Start a new Stage 0 hearing only after the owner-validated session,
  // dossier, and active-hearing marker have all restored. Keeping this out of
  // the GET-only restoration effect avoids the race where the session is
  // classified as a docket before startCourtroomSession updates the marker.
  const beginInitialHearing = useEffectEvent((sessionId: string) => {
    void beginHearing(sessionId, currentSpeakerNames);
  });

  useEffect(() => {
    const candidate = activeSession || guestSession;
    if (
      !isRealSession ||
      !isAuthInitialized ||
      !isCourtroomActive ||
      isRestorationPending ||
      isDossierLoading ||
      !activeBackendSessionId ||
      !getAuthToken() ||
      isSessionCompleted ||
      courtroomStage !== 0 ||
      liveTranscript.length > 0 ||
      !shouldBeginInitialHearing({
        session: candidate,
        activeMarker: isCourtroomActive,
        transcriptLength: liveTranscript.length,
      })
    ) {
      return;
    }

    const sessionId = activeBackendSessionId;
    const startRequest = window.setTimeout(() => beginInitialHearing(sessionId), 0);
    return () => window.clearTimeout(startRequest);
  }, [
    activeSession, activeBackendSessionId, courtroomStage,
    guestSession, isAuthInitialized, isCourtroomActive, isDossierLoading,
    isRealSession, isRestorationPending, isSessionCompleted, liveTranscript.length,
  ]);

  // â”€â”€ Stage 5: Final Judgment â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const handleDeliverFinalJudgment = async () => {
    if (!isRealSession || !activeBackendSessionId || !getAuthToken() || isSessionCompleted) return;
    if (isCourtroomBusy) return;
    setIsAdvancingStage(true);
    setStageError(null);
    setActiveSpeaker('part-judge');
    try {
      // Allow 120 s for final judgment â€” Judge makes a single LLM call.
      const orchResult = await httpCourtroomService.orchestrate(
        activeBackendSessionId,
        {},
        { timeoutMs: 120_000 },
      );
      if (!isCurrentSession(activeBackendSessionId)) return;
      applyOrchestrationResult(orchResult, 5, currentSpeakerNames);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to deliver final judgment.';
      if (msg.includes('HTTP 409')) {
        setIsSessionCompleted(true);
      } else if (isTimeoutError(err)) {
        setStageError('The final judgment request timed out. Please try again.');
        toast.error('Final judgment timed out. Please try again.');
      } else {
        setStageError(msg);
        toast.error(msg);
      }
    } finally {
      setIsAdvancingStage(false);
    }
  };

  // â”€â”€ Stage advancement â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const handleAdvanceStage = async () => {
    if (isAdvancingStage || courtroomStage >= 5 || isCourtroomBusy) return;

    if (isRealSession) {
      const token = getAuthToken();
      if (!activeBackendSessionId || !token) {
        const msg = !token
          ? 'Your session token is missing or expired. Please sign in or restart your guest session.'
          : 'No active backend session found to advance.';
        setStageError(msg);
        toast.error(msg);
        return;
      }

      setIsAdvancingStage(true);
      setStageError(null);

      try {
        const result = await httpCourtroomService.advanceStage(activeBackendSessionId);
        if (!isCurrentSession(activeBackendSessionId)) return;
        setCourtroomStage(result.current_stage);
        const nextStageName = isRealSession
          ? getCourtroomStageMetadata(caseData, result.current_stage, selectedRole).stageName
          : COURTROOM_SCRIPT[result.current_stage]?.stageName || getCourtroomStageMetadata(null, result.current_stage).stageName;
        toast.success(
          `Advancing to Stage ${result.current_stage + 1}: ${nextStageName}`
        );
        if (result.current_stage === 5) {
          setActiveSpeaker('part-judge');
          const orchResult = await httpCourtroomService.orchestrate(
            activeBackendSessionId,
            {},
            { timeoutMs: 120_000 },
          );
          if (!isCurrentSession(activeBackendSessionId)) return;
          applyOrchestrationResult(orchResult, 5, currentSpeakerNames);
        }
      } catch (err: unknown) {
        const rawMsg = err instanceof Error ? err.message : 'Failed to advance courtroom stage.';
        let friendlyMsg = rawMsg;
        if (rawMsg.includes('HTTP 409')) {
          friendlyMsg = 'Cannot advance stage: this trial session is already completed or inactive.';
        } else if (rawMsg.includes('HTTP 403')) {
          friendlyMsg = 'You are not authorized to advance this trial session.';
        } else if (rawMsg.includes('HTTP 404')) {
          friendlyMsg = 'Trial session not found.';
        } else if (isTimeoutError(err)) {
          friendlyMsg = 'The stage advance request timed out. Please try again.';
        }
        setStageError(friendlyMsg);
        toast.error(friendlyMsg);
      } finally {
        setIsAdvancingStage(false);
      }
      return;
    }

    // Mock/demo flow
    advanceStage();
  };

  // â”€â”€ Enter Courtroom â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const handleEnterCourtroom = async () => {
    if (isRealSession && !fetchedDossier && !activeCaseFile) {
      toast.error('Case dossier has not loaded yet. Please wait or retry.');
      return;
    }

    let currentSessionId = activeBackendSessionId;
    if (isRealSession && !currentSessionId && getAuthToken()) {
      try {
        const slug =
          activeSimulation?.id && !activeSimulation.id.startsWith('sim-')
            ? activeSimulation.id
            : FOUNDATION_SLUG;
        const created = await httpCourtroomService.createSession(
          slug,
          selectedRole,
          selectedDifficulty
        );
        setActiveSession(created);
        currentSessionId = created.id;
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Unable to start backend trial session.';
        toast.error(msg);
        return;
      }
    }

    startCourtroomSession();

    if (isRealSession && currentSessionId) {
      const turns = await syncSessionRecords(currentSessionId);
      if (courtroomStage === 0 && (!turns || turns.length === 0)) {
        await beginHearing(currentSessionId, currentSpeakerNames);
      }
    }
  };

  // â”€â”€ Student turn submission â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  const submitStudentUtterance = async (submissionText: string) => {
    if (lastSavedTurnId || !submissionText.trim() || isSubmittingTurn || isAwaitingAI || isFinishingProceeding) return;
    if (isRealSession && (isSessionCompleted || courtroomStage >= 5)) return;
    const spokenRecordingId = deliveryRecordingIdRef.current;
    const recognizedSpeech = mergeTranscriptSegments(speechSegmentsRef.current).trim();
    const isUneditedRecognizedSpeech = Boolean(recognizedSpeech && submissionText.trim() === lastAutoDraftRef.current.trim());
    stopMicrophone(true);

    if (isRealSession) {
      const token = getAuthToken();
      if (!activeBackendSessionId || !token) {
        const msg = !token
          ? 'Your session token is missing or expired. Please sign in or restart your guest session.'
          : 'No active backend session found. Please return to the dashboard and launch the simulation again.';
        setTurnError(msg);
        toast.error(msg);
        return;
      }

      // â”€â”€ Phase 1: Persist the student turn â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
      setIsSubmittingTurn(true);
      setTurnError(null);
      setLastSavedTurnId(null);
      setLastSavedTurnText(null);
      setActiveSpeaker('part-student');

      let savedTurnId: string | null = null;

      try {
        const savedTurn = await httpCourtroomService.postTurn(activeBackendSessionId, submissionText);
        if (!isCurrentSession(activeBackendSessionId)) return;
        savedTurnId = savedTurn.id;
        if (spokenRecordingId) {
          const recorded = deliveryAggregateRef.current.recordings.find((item) => item.recordingId === spokenRecordingId);
          if (recorded && isUneditedRecognizedSpeech) persistDeliveryRecording(markDeliveryRecordingSubmitted(recorded));
          if (deliveryRecordingIdRef.current === spokenRecordingId) {
            deliveryRecordingRef.current = null;
            deliveryRecordingIdRef.current = null;
          }
        }
        setLastSavedTurnId(savedTurnId);
        setLastSavedTurnText(submissionText);
        addTranscriptEntry(savedTurn);

        inputTextRef.current = ''; setPendingSpeech(''); setInputText('');
      } catch (err: unknown) {
        const rawMsg = err instanceof Error ? err.message : 'Failed to submit argument.';
        let friendlyMsg = rawMsg;
        if (rawMsg.includes('HTTP 401')) {
          friendlyMsg = 'Authentication expired or invalid. Please sign in or restart your guest session.';
        } else if (rawMsg.includes('HTTP 404')) {
          friendlyMsg = 'Trial session not found or not owned by your current session.';
        } else if (rawMsg.includes('HTTP 409')) {
          setIsSessionCompleted(true);
          friendlyMsg = 'This trial session is already completed and can no longer accept new arguments.';
        } else if (isTimeoutError(err)) {
          friendlyMsg = 'Your submission timed out. Please check your connection and try again.';
        }
        setTurnError(friendlyMsg);
        toast.error(friendlyMsg);
        setIsSubmittingTurn(false);
        return;
      } finally {
        setIsSubmittingTurn(false);
      }

      // â”€â”€ Phase 2: AI orchestration â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
      const initialRespondingSpeaker = courtroomStage === 2 || courtroomStage === 3
        ? 'part-witness'
        : courtroomStage === 5
        ? 'part-judge'
        : 'part-opp-counsel';
      setActiveSpeaker(initialRespondingSpeaker);
      setIsAwaitingAI(true);

      try {
        // 120 s timeout: stage 0 chains two sequential LLM calls (OppCounsel + Judge).
        const orchResult = await httpCourtroomService.orchestrate(
          activeBackendSessionId,
          { user_prompt: submissionText },
          { timeoutMs: 120_000 },
        );
        if (!isCurrentSession(activeBackendSessionId)) return;
        applyOrchestrationResult(orchResult, undefined, currentSpeakerNames);
        setLastSavedTurnId(null);
        setLastSavedTurnText(null);
      } catch (orchErr: unknown) {
        const orchMsg = orchErr instanceof Error ? orchErr.message : 'AI courtroom participant failed to respond.';
        if (orchMsg.includes('HTTP 409')) {
          setIsSessionCompleted(true);
        } else if (isTimeoutError(orchErr)) {
          // The student turn was saved; retries request the missing AI response only.
          setTurnError(
            'The AI response timed out, but your saved submission is preserved. Use Retry AI Response to request only the missing participant turn; do not submit the argument again.'
          );
          toast.error('AI response timed out. Your submission was saved to the transcript.');
        } else {
          setTurnError(
            `AI response failed: ${orchMsg} Your saved submission is preserved. Use Retry AI Response to request only the missing participant turn; do not submit the argument again.`
          );
          toast.error('AI response could not be generated. Your submission is preserved.');
        }
      } finally {
        setIsAwaitingAI(false);
      }
      return;
    }

    // â”€â”€ Mock/demo flow â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    setActiveSpeaker('part-student');
    addTranscriptEntry({
      id: `student-tr-${Date.now()}`,
      speakerId: 'part-student',
      speakerName: 'You (Advocate)',
      speakerRole: selectedRole === 'plaintiff_counsel' ? 'Claimant Counsel' : 'Defendant Counsel',
      text: submissionText,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      isKeyMoment: true,
    });

    inputTextRef.current = ''; setPendingSpeech(''); setInputText('');
    setTimeout(() => {
      setActiveSpeaker('part-judge');
      addTranscriptEntry({
        id: `judge-ack-${Date.now()}`,
        speakerId: 'part-judge',
        speakerName: 'Presiding Judge',
        speakerRole: 'Commercial Court Judge',
        text: 'Submission noted for the record. Continue, Counsel.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
        isKeyMoment: false,
      });
      setActiveSpeaker('part-student');
    }, 1200);
  };

  const triggerStudentSubmission = (transcript: string) => {
    if (submissionInFlightRef.current) return;
    const privateRequest = classifyPrivateClientUtterance(transcript);
    if (privateRequest) {
      if (!clientConsultationAvailable) {
        setTurnError('Private client consultation is available only while an active courtroom session is in progress.');
        return;
      }
      if (privateRequest.kind === 'question') {
        clientConsultationQuestionNonce.current += 1;
        setClientConsultationQuestion({ question: privateRequest.question || transcript, nonce: clientConsultationQuestionNonce.current });
      } else {
        setClientConsultationQuestion(null);
      }
      inputTextRef.current = '';
      setInputText('');
      setPendingSpeech('');
      setClientConsultationOpen(true);
      return;
    }
    submissionInFlightRef.current = true;
    void submitStudentUtterance(transcript).finally(() => {
      submissionInFlightRef.current = false;
    });
  };

  const handleStudentSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (microphoneState === 'requesting') return;
    if (finalizeInFlightRef.current || submissionInFlightRef.current) return;
    if (isSubmittingTurn || isAwaitingAI || isFinishingProceeding || isSessionCompleted || Boolean(lastSavedTurnId)) return;
    finalizeInFlightRef.current = true;
    try {
      // If the microphone is still active, finalize it first so the complete spoken
      // argument and its delivery metrics are captured (no words or pace data lost),
      // then submit the recognized text. The wait is bounded so a slow or stalled
      // transcription can never leave the Submit button permanently blocked.
      if (microphoneState === 'listening' && mediaRecorderRef.current) {
        stopMicrophone();
      }
      if (
        mediaRecorderRef.current ||
        transcriptionBusyRef.current ||
        transcriptionQueueRef.current.length ||
        microphoneState === 'listening' ||
        microphoneState === 'processing'
      ) {
        const started = Date.now();
        while (
          (mediaRecorderRef.current || transcriptionBusyRef.current || transcriptionQueueRef.current.length) &&
          Date.now() - started < 8000
        ) {
          await new Promise((resolve) => setTimeout(resolve, 150));
        }
      }
      const raw = inputTextRef.current;
      if (!raw.trim()) return;
      triggerStudentSubmission(raw);
    } finally {
      finalizeInFlightRef.current = false;
    }
  };

  const handleFinishStudentSubmission = () => {
    if (isCourtroomBusy) return;
    if (mediaRecorderRef.current && microphoneState === 'listening') {
      stopMicrophone();
      return;
    }
    if (microphoneState === 'requesting' || microphoneState === 'processing') return;
    if (!inputTextRef.current.trim()) return;
    triggerStudentSubmission(inputTextRef.current);
  };

  const handleRetryAiResponse = async () => {
    if (!isRealSession || !activeBackendSessionId || isCourtroomBusy || isSessionCompleted) return;
    setTurnError(null);
    setIsAwaitingAI(true);
    try {
      // The student turn is already persisted. Re-run orchestration against the
      // existing transcript; never post the learner text a second time.
      const result = await httpCourtroomService.orchestrate(
        activeBackendSessionId,
        { user_prompt: lastSavedTurnText || studentTurns[studentTurns.length - 1]?.text },
        { timeoutMs: 120_000 },
      );
      if (!isCurrentSession(activeBackendSessionId)) return;
      applyOrchestrationResult(result, undefined, currentSpeakerNames);
      const refreshedTurns = await syncSessionRecords(activeBackendSessionId);
      if (refreshedTurns === null) {
        throw new Error('The AI response may be saved, but the hearing transcript could not be refreshed. Reload to resync before retrying.');
      }
      if (!isCurrentSession(activeBackendSessionId)) return;
      setLastSavedTurnId(null);
      setLastSavedTurnText(null);
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : 'The AI response could not be generated.';
      setTurnError(`AI response retry failed: ${message} Your saved argument is unchanged; you can retry again.`);
      toast.error('The AI response could not be generated. Your saved argument is preserved.');
    } finally {
      setIsAwaitingAI(false);
    }
  };

  const handleFinishProceeding = async () => {
    if (isFinishingProceeding || isCourtroomBusy) return;
    if (isRealSession) {
      if (!activeBackendSessionId || !getAuthToken()) {
        toast.error('Your active courtroom session could not be verified. Please return to the docket and reopen it.');
        return;
      }
      if (!isSessionCompleted && !isEvaluationEligible) {
        setEvaluationEligibilityBlocked(true);
        setEvaluationFailureMessage(evaluationEligibility.missing.join('; '));
        setEvaluationReportUnavailable(true);
        return;
      }
      if (!isSessionCompleted && !window.confirm(
    `End this proceeding at Stage ${courtroomStage + 1} of 6 and evaluate the Student Advocate's recorded submissions? An early evaluation does not count toward level progress.`
      )) return;
      setEvaluationReportUnavailable(false);
      setEvaluationEligibilityBlocked(false);
      setIsFinishingProceeding(true);
      stopMicrophone(true);
      try {
        // Start a deferred, resumable evaluation and move straight to the
        // report page, which tracks genuine per-criterion progress. The
        // evaluation continues on the server if the student navigates away,
        // and survives a refresh or a backend restart. Eligibility/validation
        // errors are still raised here before anything is enqueued.
        const job = await httpCourtroomService.startEvaluation(activeBackendSessionId);
        const startedEarly = String(job.session_status || '').startsWith('EARLY');
        setIsSessionCompleted(true);
        setIsEarlyEvaluationPending(false);
        speechService.cancel();
        toast.success(job.report_ready
          ? 'Your evaluation is ready. Opening your performance report…'
          : startedEarly
            ? 'Early evaluation started. Tracking its progress on your report page…'
            : 'Evaluation started. Tracking its progress on your report page…');
        router.push(`/performance?sessionId=${encodeURIComponent(activeBackendSessionId)}`);
      } catch (error) {
        const errorMessage = error instanceof Error ? error.message : String(error);
        const requestError = error instanceof CourtroomEvaluationRequestError ? error : null;
        const phase = requestError?.phase || 'unknown';
        const method = requestError?.method || 'unknown method';
        const endpoint = requestError?.endpoint || 'unknown endpoint';
        const status = requestError?.status == null ? 'no HTTP response' : `HTTP ${requestError.status}`;
        const body = process.env.NODE_ENV === 'development' && requestError?.responseBody ? ` Response body: ${requestError.responseBody}` : '';
        console.error(
          `[Courtly evaluation] session ${activeBackendSessionId} ${phase} request ${method} ${endpoint} failed (${status}). ${errorMessage}${body}`,
        );
        const eligibilityBlocked = error instanceof CourtroomEvaluationRequestError
          && error.phase === 'submit'
          && /HTTP 409:\s*The saved transcript is not yet eligible for evaluation/i.test(errorMessage);
        setEvaluationEligibilityBlocked(eligibilityBlocked);
        if (eligibilityBlocked) {
          // Participation validation runs before the backend locks the session.
          // Leave the hearing open so the student can meet the listed requirements.
          setEvaluationFailureMessage(errorMessage.replace(/^HTTP 409:\s*/i, ''));
          setIsSessionCompleted(false);
          setIsEarlyEvaluationPending(false);
          try {
            setLiveTranscript(await httpCourtroomService.getTranscript(activeBackendSessionId));
          } catch {
            // Keep the current saved transcript visible if the refresh request fails.
          }
        } else {
          // Distinguish a transient connectivity/restart failure from a genuine
          // evaluation error so the student sees a specific, actionable message
          // instead of one generic notice. The saved transcript is preserved in
          // every case and the same finalization path stays retryable without
          // replaying submissions. A queued/running evaluation is NOT an error
          // and never reaches here — it opens the report progress page above.
          const noResponse = requestError?.status == null;
          const looksOffline = noResponse && /unable to connect|failed to fetch|network\s*error|load failed/i.test(errorMessage);
          const looksTimedOut = /timed out|timeout/i.test(errorMessage);
          const serverError = typeof requestError?.status === 'number' && requestError.status >= 500;
          if (looksOffline) {
            setEvaluationFailureMessage('Couldn’t reach the evaluation service — the Courtly server may be starting up or briefly unavailable. Your hearing and all submissions are saved. Wait a few seconds, then press Retry Evaluation.');
          } else if (looksTimedOut) {
            setEvaluationFailureMessage('The evaluation service is taking longer than usual to respond. Your hearing is saved and no score is recorded. Press Retry Evaluation to try again.');
          } else if (serverError) {
            setEvaluationFailureMessage(`The evaluation service reported a temporary error (HTTP ${requestError?.status}). Your hearing is saved and no score is recorded. Press Retry Evaluation.`);
          } else {
            setEvaluationFailureMessage('Evaluation could not be completed or retrieved right now. Your recorded hearing is preserved and no score is shown unless a genuine report is saved. Retry Evaluation to check again.');
          }
          setIsSessionCompleted(true);
          setIsEarlyEvaluationPending(true);
        }
        setEvaluationReportUnavailable(true);
      } finally {
        setIsFinishingProceeding(false);
      }
      return;
    }
    speechService.cancel();
    toast.success('Proceeding concluded. Reviewing performance evaluation...');
    router.push('/performance');
  };

  const formatTimer = (secs: number) => {
    const mins = Math.floor(secs / 60);
    const remainder = secs % 60;
    return `${mins.toString().padStart(2, '0')}:${remainder.toString().padStart(2, '0')}`;
  };

  // â”€â”€ Loading state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  if (isRealSession && (isRestorationPending || isDossierLoading)) {
    return (
      <div className="flex flex-col h-[calc(100vh-4rem)] items-center justify-center bg-background text-foreground gap-4">
        <Loader2 className="w-8 h-8 animate-spin text-primary" />
        <p className="text-sm font-medium text-foreground">
          {isRestorationPending ? 'Restoring your courtroom session…' : 'Retrieving case dossier…'}
        </p>
        <p className="text-xs text-muted-foreground">Loading Nova Systems v. Solis Logistics</p>
      </div>
    );
  }

  // â”€â”€ Error state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
  if (isRealSession && dossierError && !fetchedDossier && !activeCaseFile) {
    return (
      <div className="flex flex-col h-[calc(100vh-4rem)] items-center justify-center bg-background text-foreground gap-6 max-w-md mx-auto text-center px-4">
        <div className="w-14 h-14 rounded-2xl bg-destructive/10 flex items-center justify-center">
          <AlertTriangle className="w-7 h-7 text-destructive" />
        </div>
        <div className="space-y-2">
          <h2 className="font-serif text-xl font-bold text-foreground">Case Dossier Unavailable</h2>
          <p className="text-sm text-muted-foreground leading-relaxed">
            Unable to retrieve the Nova Systems v. Solis Logistics case file from the server.
          </p>
          <p className="text-xs text-muted-foreground font-mono bg-muted/60 rounded px-3 py-2 mt-2">
            {dossierError}
          </p>
        </div>
        <div className="flex gap-3">
          <Button variant="outline" size="sm" onClick={fetchDossier} className="gap-2 text-xs">
            <RefreshCw className="w-3.5 h-3.5" />
            Retry
          </Button>
          <Button variant="ghost" size="sm" onClick={() => router.push('/dashboard')} className="text-xs">
            Return to Dashboard
          </Button>
        </div>
        <p className="text-[11px] text-muted-foreground">
          Ensure the backend server is running at{' '}
          <span className="font-mono">{getApiBaseUrl()}</span>
        </p>
      </div>
    );
  }

  return (
    <div className="courtroom-app-shell flex flex-col bg-background text-foreground overflow-hidden">
      <header className="court-topbar">
        <button type="button" className="court-brand" onClick={() => router.push('/dashboard')} aria-label="Courtly dashboard">
          <span className="court-brand-mark"><Scale size={19} /></span>
          <span>courtly<span className="court-brand-period">.</span></span>
        </button>
        <nav className="court-primary-nav" aria-label="Main navigation">
          <button type="button" onClick={() => router.push('/dashboard')}><LayoutDashboard size={15} />Dashboard</button>
          <button type="button" onClick={() => router.push('/workspace')}><BriefcaseBusiness size={15} />Cases</button>
          <button type="button" className="is-current" aria-current="page"><Gavel size={15} />Courtroom</button>
          <button type="button" onClick={() => router.push('/progress')}><BarChart3 size={15} />Progress</button>
          <button type="button" onClick={() => router.push('/performance')}><ScrollText size={15} />Reports</button>
        </nav>
        <div className="court-topbar-session">
          <span className="court-level-chip">{String(selectedDifficulty).replaceAll('_', ' ')}</span>
          <span className="court-session-clock"><Clock size={14} />{formatTimer(sessionTimerSeconds)}</span>
          <button type="button" className="court-icon-button" onClick={() => isCourtroomActive ? (isCourtroomPaused ? resumeCourtroomSession() : pauseCourtroomSession()) : undefined} aria-label={isCourtroomPaused ? 'Resume hearing' : 'Pause hearing'} title={isCourtroomPaused ? 'Resume hearing' : 'Pause hearing'} disabled={!isCourtroomActive || isSessionCompleted}>
            {isCourtroomPaused ? <Play size={15} /> : <Pause size={15} />}
          </button>
          <button type="button" className="court-icon-button" onClick={() => { const next = !speechSynthesisEnabled; setSpeechSynthesisEnabled(next); speechService.setMuted(!next); }} aria-label={speechSynthesisEnabled ? 'Mute spoken court audio' : 'Enable spoken court audio'} title={speechSynthesisEnabled ? 'Mute spoken court audio' : 'Enable spoken court audio'}>
            {speechSynthesisEnabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
          </button>
          <button type="button" className="court-icon-button" onClick={() => speechService.cancel()} aria-label="Stop spoken response" title="Stop spoken response"><Square size={14} /></button>
          <button type="button" className="court-icon-button" onClick={() => document.getElementById('presentation-analysis')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })} aria-label="Go to live webcam panel" title="Live webcam"><Video size={16} /></button>
          <button type="button" className="court-icon-button" onClick={openCaseFileModal} aria-label="Open case file" title="Case file"><Settings2 size={15} /></button>
        </div>
      </header>
      {restorationError && (
        <div role="alert" className="mx-auto mt-3 w-full max-w-6xl rounded border border-destructive/40 bg-destructive/10 px-4 py-2 text-sm text-destructive">
          The saved hearing could not be restored: {restorationError}
        </div>
      )}
      {!isRealSession && (
        <div
          role="status"
          data-testid="courtroom-demo-mode-banner"
          className="mx-auto mt-2 w-full max-w-6xl rounded border border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-900"
        >
          Demo mode is active. Courtroom responses are scripted; Ollama inference and real evaluation are not being used.
        </div>
      )}

      {/* â”€â”€ VIEW A: COURTROOM SETUP â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */}
      {!isCourtroomActive ? (
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 max-w-6xl mx-auto w-full space-y-8">

          <div className="space-y-2 border-b border-border pb-6">
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="font-mono text-xs">
                {caseData?.caseNumber || 'Level 1 · Foundation'}
              </Badge>
              <Badge variant="secondary" className="text-xs">
                {caseData?.proceedingType || 'Commercial Bench Trial'}
              </Badge>
              <span className="text-xs text-muted-foreground">• {caseData?.jurisdiction || 'Fictional educational jurisdiction'}</span>
            </div>
            <h1 className="font-serif text-3xl sm:text-4xl font-bold text-foreground">
              {caseData?.title || 'Nova Systems v. Solis Logistics'}
            </h1>
            <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed max-w-3xl">
              {caseData?.summary ||
                'A commercial dispute arising from a delayed and damaged shipment of optical sensors. Nova Systems Ltd (Claimant) seeks damages from Solis Logistics Corp (Defendant) for breach of the Master Freight Agreement.'}
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">

            {/* Left: Role & Audio Settings */}
            <div className="space-y-6">

              <div className="space-y-2.5">
                <span className="text-xs font-semibold text-foreground uppercase tracking-wider">Select Your Advocacy Role</span>
                <div className="space-y-2">
                  <button
                    type="button"
                    onClick={() => setSelectedRole('plaintiff_counsel')}
                    className={`w-full p-3.5 rounded-xl border text-left transition-all ${
                      selectedRole === 'plaintiff_counsel'
                        ? 'border-primary bg-primary/5 ring-1 ring-primary'
                        : 'border-border hover:bg-muted/40'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="font-semibold text-xs text-foreground">Claimant / Plaintiff Counsel</div>
                      <Badge variant="default" className="text-[9px]">Recommended</Badge>
                    </div>
                    <p className="text-[11px] text-muted-foreground mt-1">
                      {claimantParty
                        ? `Represent ${claimantParty.name}. ${claimantParty.description}`
                        : 'Represent Nova Systems Ltd. Prove material breach of the freight agreement and claim damages.'}
                    </p>
                  </button>

                  <button
                    type="button"
                    onClick={() => setSelectedRole('defendant_counsel')}
                    className={`w-full p-3.5 rounded-xl border text-left transition-all ${
                      selectedRole === 'defendant_counsel'
                        ? 'border-primary bg-primary/5 ring-1 ring-primary'
                        : 'border-border hover:bg-muted/40'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="font-semibold text-xs text-foreground">Defendant Counsel</div>
                      <Badge variant="outline" className="text-[9px]">Alternative</Badge>
                    </div>
                    <p className="text-[11px] text-muted-foreground mt-1">
                      {defendantParty
                        ? `Represent ${defendantParty.name}. ${defendantParty.description}`
                        : 'Represent Solis Logistics Corp. Argue force majeure and absence of timely notice.'}
                    </p>
                  </button>
                </div>
              </div>

              <div className="space-y-2.5">
                <span className="text-xs font-semibold text-foreground uppercase tracking-wider">Judicial Rigor & Difficulty</span>
                <div className="grid grid-cols-3 gap-2">
                  {['beginner', 'intermediate', 'advanced', 'expert', 'expert_plus'].map((lvl) => (
                    <button
                      key={lvl}
                      type="button"
                      onClick={() => setSelectedDifficulty(lvl)}
                      className={`py-2 px-3 rounded-lg border text-center text-xs font-medium capitalize transition-all ${
                        selectedDifficulty === lvl
                          ? 'border-primary bg-primary/10 text-primary font-semibold'
                          : 'border-border text-muted-foreground hover:bg-muted/50'
                      }`}
                    >
                      {lvl === 'expert_plus' ? 'Expert+' : lvl}
                    </button>
                  ))}
                </div>
              </div>

              <div className="p-4 rounded-xl border border-border bg-muted/20 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
                    <Mic className="w-4 h-4 text-primary" />
                    <span>Voice Mode</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={isVoiceMode}
                    onChange={(e) => setVoiceMode(e.target.checked)}
                    className="h-4 w-4 rounded accent-primary"
                  />
                </div>
                <p className="text-[11px] text-muted-foreground">
                  When enabled, AI Judge and Opposing Counsel responses are spoken aloud via browser speech synthesis.
                </p>
                <div className="pt-2 border-t border-border flex items-center justify-between text-xs">
                  <span className="text-muted-foreground">Speech Audio Out</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setSpeechSynthesisEnabled(!speechSynthesisEnabled)}
                    className="h-7 px-2 text-xs gap-1"
                  >
                    {speechSynthesisEnabled
                      ? <Volume2 className="w-3.5 h-3.5 text-primary" />
                      : <VolumeX className="w-3.5 h-3.5" />}
                    <span>{speechSynthesisEnabled ? 'Enabled' : 'Muted'}</span>
                  </Button>
                </div>
              </div>

              <Button
                size="lg"
                onClick={handleEnterCourtroom}
                disabled={isRealSession && isDossierLoading}
                className="w-full h-12 text-sm font-semibold gap-2 bg-gradient-to-r from-primary to-primary/90 shadow-md"
              >
                {isRealSession && isDossierLoading ? (
                  <><Loader2 className="w-4 h-4 animate-spin" /><span>Loading Dossier…</span></>
                ) : (
                  <><Gavel className="w-4 h-4" /><span>Enter Courtroom & Begin Hearing</span><ArrowRight className="w-4 h-4" /></>
                )}
              </Button>
            </div>

            {/* Right: Dossier Preview */}
            <div className="lg:col-span-2 space-y-6">

              {caseData?.parties && caseData.parties.length > 0 && (
                <div className="p-5 rounded-xl border border-border bg-card space-y-3">
                  <span className="font-semibold text-xs text-foreground uppercase tracking-wider">Parties to the Proceedings</span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {caseData.parties.map((party) => (
                      <div key={party.id} className="p-3 rounded-lg bg-muted/40 border border-border/60 space-y-1">
                        <div className="flex items-center gap-2">
                          <Badge variant="outline" className="text-[9px]">{party.role}</Badge>
                          <span className="font-semibold text-xs text-foreground">{party.name}</span>
                        </div>
                        {party.description && (
                          <p className="text-[11px] text-muted-foreground">{party.description}</p>
                        )}
                        {party.counsel && (
                          <p className="text-[11px] text-muted-foreground">Counsel: {party.counsel}</p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="p-5 rounded-xl border border-border bg-card space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-xs text-foreground uppercase tracking-wider">Agreed Facts & Chronology</span>
                  <Button variant="ghost" size="sm" onClick={openCaseFileModal} className="h-7 text-xs text-primary">
                    View Full Docket
                  </Button>
                </div>
                <div className="space-y-2 text-xs text-muted-foreground">
                  {caseData?.facts && caseData.facts.length > 0 ? (
                    caseData.facts.map((fact) => (
                      <div key={fact.id} className="p-2.5 rounded-lg bg-muted/40 border border-border/60">
                        {fact.isAgreed && (
                          <span className="text-[9px] font-semibold text-emerald-600 uppercase tracking-wider mr-2">Agreed ·</span>
                        )}
                        {fact.description}
                      </div>
                    ))
                  ) : (
                    <p className="text-muted-foreground italic">No agreed facts available from the backend dossier.</p>
                  )}
                </div>
              </div>

              {caseData?.legalIssues && caseData.legalIssues.length > 0 && (
                <div className="p-5 rounded-xl border border-border bg-card space-y-3">
                  <span className="font-semibold text-xs text-foreground uppercase tracking-wider">Key Legal Issues in Dispute</span>
                  <ul className="space-y-2">
                    {caseData.legalIssues.map((issue, idx) => (
                      <li key={idx} className="flex items-start gap-2 text-xs text-muted-foreground">
                        <span className="mt-0.5 w-4 h-4 rounded-full bg-primary/10 text-primary flex items-center justify-center font-bold text-[9px] shrink-0">
                          {idx + 1}
                        </span>
                        {issue}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {caseData?.witnesses && caseData.witnesses.length > 0 && (
                <div className="p-5 rounded-xl border border-border bg-card space-y-3">
                  <span className="font-semibold text-xs text-foreground uppercase tracking-wider">Witnesses Scheduled to Give Evidence</span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {caseData.witnesses.map((w) => (
                      <div key={w.id} className="p-3 rounded-lg bg-muted/40 border border-border/60 space-y-1">
                        <div className="font-semibold text-xs text-foreground">{w.name}</div>
                        <div className="text-[10px] text-primary font-medium">{w.role}</div>
                        {w.background && <p className="text-[11px] text-muted-foreground">{w.background}</p>}
                        {w.statementSummary && (
                          <p className="text-[11px] text-muted-foreground italic">&ldquo;{w.statementSummary}&rdquo;</p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {caseData?.evidence && caseData.evidence.length > 0 && (
                <div className="space-y-3">
                  <span className="font-semibold text-xs text-foreground uppercase tracking-wider">Exhibits in Case Bundle</span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {caseData.evidence.map((item) => {
                      const isAdmitted = admittedEvidenceIds.includes(item.id);
                      return (
                        <div
                          key={item.id}
                          onClick={() => openEvidenceViewer(item)}
                          className="p-3.5 rounded-xl border border-border bg-card hover:border-primary/50 hover:shadow-xs transition-all cursor-pointer space-y-1.5"
                        >
                          <div className="flex items-center justify-between">
                            <Badge variant="outline" className="font-mono text-[10px]">
                              {item.exhibitNumber || item.referenceNumber || item.id}
                            </Badge>
                            <div className="flex items-center gap-1.5">
                              {isAdmitted && <Badge variant="default" className="text-[9px]">Presented</Badge>}
                              {item.date && <span className="text-[10px] text-muted-foreground">{item.date}</span>}
                            </div>
                          </div>
                          <div className="font-semibold text-xs text-foreground line-clamp-1">{item.title}</div>
                          <p className="text-[11px] text-muted-foreground line-clamp-2">{item.description}</p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

      ) : (
        /* â”€â”€ VIEW B: LIVE COURTROOM â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        <div className="courtroom-workspace">
          <aside className="court-left-rail" aria-label="Courtroom navigation">
            <div className="court-case-card">
              <span className="court-eyebrow">Active matter</span>
              <h1>{caseData?.title || activeSimulation?.title || 'Court session'}</h1>
              <p>{caseData?.proceedingType || 'Commercial hearing'}</p>
              <div className="court-case-meta"><span>{caseData?.caseNumber || 'Case file'}</span><span>{caseData?.jurisdiction || 'Jurisdiction pending'}</span></div>
              <div className="court-role-line"><span className="court-role-dot" />{selectedRole === 'plaintiff_counsel' ? `Counsel for ${claimantParty?.name || 'Claimant'}` : `Counsel for ${defendantParty?.name || 'Defendant'}`}</div>
            </div>
            <div className="court-rail-label">Proceedings</div>
            <nav className="court-side-nav" aria-label="Case sections">
              <button type="button" className="is-current"><Gavel size={16} /><span>Courtroom</span></button>
              <button type="button" onClick={() => setClientConsultationOpen(true)} disabled={!clientConsultationAvailable}><MessageSquareText size={16} /><span>Consult client privately</span><ChevronRight size={13} /></button>
              <button type="button" onClick={openCaseFileModal}><ScrollText size={16} /><span>Case brief</span><ChevronRight size={13} /></button>
              <button type="button" onClick={() => setRightPanelTab('evidence')}><FileText size={16} /><span>Exhibits</span><small>{caseData?.evidence?.length || 0}</small></button>
              <button type="button" onClick={() => setRightPanelTab('notes')}><UsersRound size={16} /><span>Witnesses</span><small>{caseData?.witnesses?.length || 0}</small></button>
              <button type="button" onClick={() => setRightPanelTab('objections')}><Gavel size={16} /><span>Objections</span><small>{recordedObjections.length}</small></button>
              <button type="button" onClick={openCaseFileModal}><NotebookPen size={16} /><span>Notes & docket</span><ChevronRight size={13} /></button>
            </nav>
            <div className="court-client-card">
              <span className="court-eyebrow">Client representative</span>
              <div className="court-client-identity"><Image className="court-client-avatar" src="/assets/courtroom/characters/client-representative.png" alt="Illustrative client portrait; dossier identities are shown as written" width={64} height={64} sizes="32px" /><div><strong>{clientOrganisationName || assignedClientName}</strong><span>{clientContactName ? `${clientContactLabel}: ${clientContactName}${clientContactRole ? ` · ${clientContactRole}` : ''}` : 'No eligible human witness named'}</span></div></div>
              <button type="button" onClick={() => setClientConsultationOpen(true)} disabled={!clientConsultationAvailable}>Consult Client <ArrowRight size={13} /></button>
            </div>
          </aside>

          <nav className="court-stage-timeline" aria-label="Hearing stages">
            {COURTROOM_STAGES.map((stage, index) => (
              <div key={stage} className={`court-stage-step ${index < courtroomStage ? 'is-complete' : ''} ${index === courtroomStage ? 'is-current' : ''}`} aria-current={index === courtroomStage ? 'step' : undefined}>
                <span className="court-stage-marker" aria-hidden="true" />
                <span>{stage}</span>
              </div>
            ))}
          </nav>

          <main className="court-main-column">
            <section className="court-scene-wrap" aria-label="Live courtroom">
              <div className="court-scene-photo" role="img" aria-label="Warm walnut courtroom with judge, opposing counsel, witness, advocate and client at their places" />
              <div className="court-scene-shade" />
              <div className="court-scene-header"><div><span className="court-live-indicator"><i />{isSessionCompleted ? 'HEARING CLOSED' : isCourtroomPaused ? 'HEARING PAUSED' : 'LIVE HEARING'}</span><span className="court-scene-stage" title={currentStageDesc}>{currentStageName}</span></div><button type="button" className="court-pause-control" onClick={() => isCourtroomPaused ? resumeCourtroomSession() : pauseCourtroomSession()} disabled={!isCourtroomActive || isSessionCompleted}>{isCourtroomPaused ? <Play size={14} /> : <Pause size={14} />}{isCourtroomPaused ? 'Resume' : 'Pause'}</button></div>
              <div className={`court-nameplate court-nameplate-judge ${(judgeIsSpeaking && (activeSpeakerId === 'part-judge')) || (isAwaitingAI && activeSpeakerId === 'part-judge') ? 'is-speaking' : ''}`}><span className="court-nameplate-icon"><Gavel size={14} /></span><span><strong>Presiding Judge</strong><small>{caseData?.court || 'Commercial Court'}</small></span>{isAwaitingAI && activeSpeakerId === 'part-judge' && <span className="court-speaking-pill">Deliberating</span>}</div>
              {isAwaitingAI && <div className="court-ai-status"><Loader2 size={15} className="animate-spin" />{getAiWaitingMessage(courtroomStage)}</div>}
            </section>

            <div className="court-participant-strip" aria-label="Hearing participants">
              <div className={`court-participant ${(counselIsSpeaking || isAwaitingAI) && activeSpeakerId === 'part-opp-counsel' ? 'is-speaking' : ''}`}><strong>{selectedRole === 'plaintiff_counsel' ? defendantParty?.counsel || 'Opposing Counsel' : claimantParty?.counsel || 'Opposing Counsel'}</strong><small>{selectedRole === 'plaintiff_counsel' ? 'Defendant counsel' : 'Claimant counsel'}</small></div>
              <div className={`court-participant ${(witnessIsSpeaking || isAwaitingAI) && activeSpeakerId === 'part-witness' ? 'is-speaking' : ''}`}><strong>{activeWitness?.name || 'Witness'}</strong><small>{activeWitness?.role || 'Listed witness'}</small></div>
              <div className={`court-participant ${activeSpeakerId === 'part-student' ? 'is-speaking' : ''}`}><strong>You · Advocate</strong><small>{selectedRole === 'plaintiff_counsel' ? `Counsel for ${claimantParty?.name || 'Claimant'}` : `Counsel for ${defendantParty?.name || 'Defendant'}`}</small></div>
              <div className="court-participant"><strong>{clientOrganisationName || assignedClientName || 'Client'}</strong><small>{clientContactName ? `Your client · ${clientContactName}` : 'Your client'}</small></div>
            </div>

            <section className="court-transcript-panel" aria-label="Chronological hearing transcript">
              <div className="court-panel-heading"><div><span className="court-panel-kicker"><span className="court-live-dot" />COURT RECORD</span><h2>Live transcript</h2></div><span className="court-transcript-count">{liveTranscript.length} entries</span></div>
              <div ref={transcriptListRef} className="court-transcript-list" role="log" aria-label="Hearing transcript entries" aria-live="polite" aria-relevant="additions text">
                {liveTranscript.length === 0 && !isAwaitingAI && <div className="court-transcript-empty"><ScrollText size={19} /><span>The official transcript will appear here as the hearing progresses.</span></div>}
                {liveTranscript.map((entry) => <article key={entry.id} className={`court-transcript-entry speaker-${entry.speakerId?.replace('part-', '') || 'unknown'}`}><span className="court-transcript-avatar" aria-hidden="true">{(entry.speakerName || '?').trim().charAt(0).toUpperCase()}</span><div className="court-transcript-body"><div className="court-transcript-entry-head"><strong>{entry.speakerName}</strong>{entry.generationSource === 'deterministic_recovery' && <span className="court-key-moment" data-testid="counsel-recovery-provenance">Grounded procedural recovery</span>}<time>{entry.timestamp}</time>{entry.speakerId !== 'part-student' && <Button type="button" size="sm" variant="ghost" aria-label={`Replay ${entry.speakerName}`} title="Replay voice response" onClick={() => replayTranscriptEntry(entry)} disabled={!speechSynthesisEnabled || speechPlaybackStatus === 'unavailable'}><Volume2 size={13} /></Button>}</div><p>{entry.text}</p>{entry.isKeyMoment && <span className="court-key-moment"><Sparkles size={12} />Marked as an evaluation moment</span>}</div></article>)}
                {isAwaitingAI && <div className="court-transcript-wait"><Loader2 size={14} className="animate-spin" />{getAiWaitingMessage(courtroomStage)}</div>}
              </div>
            </section>

            <section className="court-interaction-dock" aria-label="Submission and microphone">
              {turnError && <div className="court-inline-alert"><AlertTriangle size={14} /><span>{turnError}{lastSavedTurnId && !isSubmittingTurn && !isAwaitingAI ? ` Your argument is saved as turn ${lastSavedTurnId}.` : ''}</span>{lastSavedTurnId && !isSubmittingTurn && !isAwaitingAI && <Button type="button" size="sm" variant="outline" onClick={handleRetryAiResponse} className="h-7 text-[10px]">Retry AI Response</Button>}{!lastSavedTurnId && <button type="button" onClick={() => setTurnError(null)} aria-label="Dismiss turn error"><X size={14} /></button>}</div>}
              {microphoneError && <p className="court-inline-alert" role="status">{microphoneError}</p>}
              {speechFallbackActive && <p className="court-inline-alert" role="status" data-testid="speech-text-fallback">Text-only fallback active. Type and submit your argument.</p>}
              <div className="court-submission-row">
                <Button type="button" size="sm" variant={microphoneState === 'listening' ? 'destructive' : 'outline'} title={microphoneState === 'listening' ? 'Stop recording' : 'Start voice input'} aria-label={microphoneState === 'listening' ? 'Stop microphone recording' : 'Start microphone recording'} disabled={((isCourtroomBusy || isSessionCompleted || Boolean(lastSavedTurnId) || (isRealSession && courtroomStage >= 5)) && microphoneState !== 'listening') || microphoneState === 'requesting' || microphoneState === 'processing' || Boolean(pendingSpeech.trim())} onClick={() => { if (microphoneState === 'listening') stopMicrophone(); else void startMicrophone(); }} className={`court-record-button ${microphoneState === 'listening' ? 'is-recording' : ''}`}>{microphoneState === 'requesting' || microphoneState === 'processing' ? <Loader2 size={16} className="animate-spin" /> : <Mic size={16} />}{microphoneState === 'listening' ? 'Stop microphone' : microphoneState === 'requesting' ? 'Requesting…' : 'Start microphone'}</Button>
                <div className="court-submit-fields">
                  <p className="court-type-alternative">Speak continuously or type your submission.</p>
                  <form onSubmit={handleStudentSubmit} className="court-submit-form"><Textarea value={inputText} onChange={(event) => { inputTextRef.current = event.target.value; setInputText(event.target.value); if (turnError) setTurnError(null); }} disabled={isSubmittingTurn || isAwaitingAI || isFinishingProceeding || isSessionCompleted || Boolean(lastSavedTurnId) || (isRealSession && courtroomStage >= 5)} placeholder={isSessionCompleted ? 'This proceeding has concluded.' : isAwaitingAI ? getAiWaitingMessage(courtroomStage) : 'Present your submission to the court...'} rows={2} aria-label="Courtroom submission, including live recognized speech" data-testid="typed-submission" /><Button type="submit" disabled={!inputText.trim() || isSubmittingTurn || isAwaitingAI || isFinishingProceeding || isSessionCompleted || Boolean(lastSavedTurnId) || (isRealSession && courtroomStage >= 5) || microphoneState === 'requesting'} className="court-submit-button">{isSubmittingTurn || isAwaitingAI || microphoneState === 'processing' ? <Loader2 size={15} className="animate-spin" /> : <><Send size={14} />Submit</>}</Button></form>
              {microphoneState === 'listening' && <div className="mt-2 flex items-center gap-2" data-testid="microphone-meter"><span className="text-xs text-muted-foreground">{microphonePaused ? 'Paused' : `Live ${Math.floor(recordingElapsedMs / 60000)}:${String(Math.floor(recordingElapsedMs / 1000) % 60).padStart(2, '0')}`}</span><div role="meter" aria-label="Microphone input level" aria-valuemin={0} aria-valuemax={100} aria-valuenow={microphoneLevel} className="h-1.5 flex-1 overflow-hidden rounded bg-slate-700"><div className="h-full bg-emerald-400 transition-[width]" style={{ width: `${microphoneLevel}%` }} /></div><Button type="button" size="sm" variant="outline" onClick={toggleMicrophonePause}>{microphonePaused ? <Play size={13} /> : <Pause size={13} />}{microphonePaused ? 'Resume microphone' : 'Pause microphone'}</Button><Button type="button" size="sm" onClick={handleFinishStudentSubmission} className="court-finish-recording">Stop & transcribe</Button><Button type="button" size="sm" variant="outline" onClick={() => { if (inputTextRef.current === lastAutoDraftRef.current) { inputTextRef.current = draftBaseRef.current; setInputText(draftBaseRef.current); } stopMicrophone(true); setPendingSpeech(''); speechSegmentsRef.current = []; }}>Cancel</Button></div>}
                  {microphoneState === 'processing' && <Button type="button" size="sm" variant="outline" onClick={() => { if (inputTextRef.current === lastAutoDraftRef.current) { inputTextRef.current = draftBaseRef.current; setInputText(draftBaseRef.current); } stopMicrophone(true); setPendingSpeech(''); speechSegmentsRef.current = []; }}>Cancel recording</Button>}
                  {pendingSpeech && <div className="mt-2 rounded border border-amber-500/40 p-2 text-xs" data-testid="pending-recognized-speech"><span>New recognized words (your edited draft was kept): </span>{pendingSpeech}<Button type="button" size="sm" variant="outline" className="ml-2" onClick={() => { const merged = appendTranscriptWithoutOverlap(inputTextRef.current, pendingSpeech); inputTextRef.current = merged; setInputText(merged); setPendingSpeech(''); lastAutoDraftRef.current = merged; }}>Append recognized words</Button></div>}
                  {microphoneError && hasRetryableAudio && <Button type="button" size="sm" variant="outline" onClick={retryTranscription}>Retry transcription</Button>}
                </div>
              </div>
              <div className="court-microphone-status" aria-live="polite">{microphoneState === 'requesting' && 'Requesting microphone permission...'}{microphoneState === 'listening' && 'Recording continuously. Recognition updates as speech is processed.'}{microphoneState === 'processing' && 'Whisper is transcribing the latest audio segment...'}{microphoneState === 'error' && microphoneError}</div>
              {microphoneState === 'listening' && <p className="mt-1 text-[10px] leading-relaxed text-slate-400" role="status" data-testid="live-vocal-delivery">Voice activity: {microphonePaused ? 'paused' : voiceActivityDetected ? 'detected' : 'not detected'}. Recognized-speech pace: {vocalDeliverySummary.speakingPaceWpm === null ? 'insufficient observations' : `approximately ${vocalDeliverySummary.speakingPaceWpm} words per minute`}. These are microphone and transcript estimates, not legal-performance marks.</p>}
              {(microphoneState === 'listening' || microphoneState === 'processing') && <p className="ml-0 text-[9px] leading-tight text-slate-400">Audio is processed in a queue, with transcript snapshots currently taken about every 10 seconds. Recording auto-stops and finalizes at the 10-minute safety limit. You can pause, stop, cancel, edit the recognized words, or type instead.</p>}
            </section>
          </main>

          <aside className="court-right-rail" aria-label="Camera, client and case details">
            <section className="court-camera-card" id="presentation-analysis" aria-label="Live camera and presentation">
              {activeBackendSessionId != null ? <PresentationAnalysis sessionId={String(activeBackendSessionId)} stage={courtroomStage} studentSpeaking={microphoneState === 'listening' && !microphonePaused && voiceActivityDetected} aiSpeechActive={speechPlaybackStatus === 'speaking' || speechPlaybackStatus === 'queued'} cameraSessionOwner={cameraSessionOwner} cameraAllowed={isCourtroomActive && !isSessionCompleted} /> : <><div className="court-right-card-head"><span><Video size={14} />Live camera &amp; presentation</span><span className="court-camera-off"><i />Waiting</span></div><p className="court-bundle-empty">Camera analysis is available after a session starts.</p></>}
            </section>

            <section className="court-client-compact" aria-label="Client participation">
              <Image src="/assets/courtroom/characters/client-representative.png" alt="Illustrative client portrait" width={48} height={48} sizes="40px" className="court-client-compact-avatar" />
              <div className="court-client-compact-copy"><span className="court-eyebrow">Your client</span><strong>{clientOrganisationName || assignedClientName}</strong><small>{clientContactName ? `${clientContactLabel}: ${clientContactName}${clientContactRole ? ` · ${clientContactRole}` : ''}` : 'No eligible human witness named'}</small></div>
              <div className="court-client-compact-actions"><Button type="button" size="sm" className="court-client-primary" disabled={!clientConsultationAvailable} onClick={() => setClientConsultationOpen(true)}><MessageSquareText size={14} />Consult privately</Button><Button type="button" size="sm" variant="outline" className="court-client-secondary" disabled={!isRealSession || isCourtroomBusy || isSessionCompleted} onClick={() => triggerStudentSubmission('Your Honour, I would like to call my client to testify.')}><UsersRound size={14} />Call representative</Button></div>
            </section>

            <section className="court-case-file"><div className="court-right-card-head"><span><BriefcaseBusiness size={14} />Case file</span><button type="button" onClick={openCaseFileModal} aria-label="Open full case file"><ArrowRight size={14} /></button></div>
              <Tabs value={rightPanelTab} onValueChange={(value) => setRightPanelTab(value as 'case' | 'evidence' | 'notes' | 'objections')}>
                <TabsList className="court-bundle-tabs">
                  <TabsTrigger value="case"><FileText size={14} /><span className="court-tab-copy"><strong>Case brief</strong><small>Overview and disputed issues</small></span><ChevronRight size={13} /></TabsTrigger>
                  <TabsTrigger value="evidence"><FileText size={14} /><span className="court-tab-copy"><strong>Exhibits <span className="court-tab-count">{caseData?.evidence?.length || 0}</span></strong><small>Contracts and supporting records</small></span><ChevronRight size={13} /></TabsTrigger>
                  <TabsTrigger value="notes"><UsersRound size={14} /><span className="court-tab-copy"><strong>Witnesses <span className="court-tab-count">{caseData?.witnesses?.length || 0}</span></strong><small>People listed in this matter</small></span><ChevronRight size={13} /></TabsTrigger>
                  <TabsTrigger value="objections"><Gavel size={14} /><span className="court-tab-copy"><strong>Objections <span className="court-tab-count">{recordedObjections.length}</span></strong><small>Recorded challenges and rulings</small></span><ChevronRight size={13} /></TabsTrigger>
                </TabsList>
                <div className="court-bundle-content">
                  <TabsContent value="case" className="court-bundle-pane"><div className="court-case-summary"><span>{caseData?.caseNumber || 'Case record'}</span><p>{caseData?.summary || 'Review the case file for the facts and issues before the court.'}</p>{caseData?.legalIssues?.slice(0, 3).map((issue, index) => <div key={`${issue}-${index}`}><span>{index + 1}</span>{issue}</div>)}</div><button type="button" className="court-open-docket" onClick={openCaseFileModal}>Open full case file <ArrowRight size={13} /></button></TabsContent>
                  <TabsContent value="evidence" className="court-bundle-pane">{!caseData?.evidence?.length ? <p className="court-bundle-empty">No exhibits are attached to this case.</p> : caseData.evidence.map((item) => <button type="button" key={item.id} className="court-exhibit-row" onClick={() => openEvidenceViewer(item)}><span className="court-exhibit-code">{item.exhibitNumber || item.referenceNumber || item.id}</span><span className="court-exhibit-copy"><strong>{item.title}</strong><small>{item.date || 'Case exhibit'}</small></span><span className={`court-exhibit-status ${admittedEvidenceIds.includes(item.id) ? 'is-admitted' : ''}`}>{admittedEvidenceIds.includes(item.id) ? 'Presented' : 'View'}</span></button>)}</TabsContent>
                  <TabsContent value="notes" className="court-bundle-pane">{!caseData?.witnesses?.length ? <p className="court-bundle-empty">No witnesses are listed for this case.</p> : caseData.witnesses.map((witness) => <div key={witness.id} className="court-witness-row"><span className="court-witness-avatar"><UsersRound size={15} /></span><span><strong>{witness.name}</strong><small>{witness.role}</small></span></div>)}</TabsContent>
                  <TabsContent value="objections" className="court-bundle-pane">{recordedObjections.length === 0 ? <p className="court-bundle-empty">No objections have been recorded.</p> : recordedObjections.map((objection) => <article key={objection.id} className="court-objection-row"><strong>{objection.type} · {objection.ruling}</strong><p>{objection.reasoning}</p></article>)}</TabsContent>
                </div>
              </Tabs>
            </section>

            <div className="court-procedure-panel" aria-label="Procedural controls">
              <div className="court-procedure-actions">
                <Button size="sm" variant="outline" onClick={openObjectionModal} disabled={isSessionCompleted || isCourtroomBusy || Boolean(lastSavedTurnId)} className="court-secondary-action"><Gavel size={13} />Raise objection</Button>
                {caseData?.evidence?.length ? <Button size="sm" variant="outline" disabled={isCourtroomBusy || Boolean(lastSavedTurnId)} className="court-secondary-action" onClick={() => { const item = caseData.evidence.find((e) => !admittedEvidenceIds.includes(e.id)) || caseData.evidence[0]; setRightPanelTab('evidence'); openEvidenceViewer(item); }}><FileText size={13} />Tender exhibit</Button> : null}
                {isRealSession && courtroomStage === 5 && !isSessionCompleted && <Button size="sm" variant="outline" onClick={handleDeliverFinalJudgment} disabled={isCourtroomBusy} className="court-secondary-action"><Scale size={13} />Conclude hearing</Button>}
                <Button size="sm" onClick={handleAdvanceStage} disabled={courtroomStage >= 5 || isCourtroomBusy || isSessionCompleted || Boolean(lastSavedTurnId)} className="court-advance-button">{isAdvancingStage ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />} {isAdvancingStage ? 'Advancing' : 'Advance stage'}</Button>
                <button type="button" className="court-docket-link" onClick={openCaseFileModal}><BookOpen size={14} />Docket</button>
              </div>
              {stageError && <div className="court-inline-alert"><AlertTriangle size={14} /><span>{stageError}</span><button type="button" onClick={() => setStageError(null)} aria-label="Dismiss stage error"><X size={14} /></button></div>}
              {isSessionCompleted && <div className="court-session-complete"><Check size={15} />{isEarlyEvaluationPending ? 'Hearing closed; evaluation pending' : 'Hearing concluded'}<button type="button" onClick={handleFinishProceeding}>{isEarlyEvaluationPending ? 'Retry Evaluation' : 'View evaluation'} <ArrowRight size={13} /></button></div>}
              {isRealSession && !isSessionCompleted && activeBackendSessionId && <div className="court-evaluation-status" data-testid="evaluation-eligibility"><strong>Evaluation readiness: {isEvaluationEligible ? (courtroomStage >= 5 ? 'Ready for final evaluation' : 'Ready — early (provisional feedback only)') : 'More participation needed'}</strong><small>Judge opening: {evaluationEligibility.judgeOpening ? 'saved' : 'needed'} · Student submissions: {evaluationEligibility.studentSubmissions}/2 · Counsel responses: {evaluationEligibility.counselResponses}/1</small>{!isEvaluationEligible && <small>To continue: {evaluationEligibility.missing.join(' · ')}</small>}<Button size="sm" variant="outline" onClick={handleFinishProceeding} disabled={isCourtroomBusy || !isEvaluationEligible}>{isFinishingProceeding ? 'Evaluating…' : 'End session & evaluate'}</Button></div>}
              {speechSynthesisEnabled && <div className="court-voice-status" role="status" data-testid="court-voice-status"><span>{speechPlaybackStatus === 'speaking' ? 'AI voice is speaking' : speechPlaybackStatus === 'queued' ? `AI voice queued${speechQueueCount ? ` (${speechQueueCount} waiting)` : ''}` : speechPlaybackStatus === 'unavailable' ? 'Voice playback unavailable; transcript text is available.' : speechPlaybackStatus === 'muted' ? 'Voice playback is muted' : 'AI voice ready'}</span>{(speechPlaybackStatus === 'speaking' || speechPlaybackStatus === 'queued') && <Button type="button" size="sm" variant="outline" className="h-7 px-2 text-xs" onClick={() => { speechService.cancel(); setSpeakingTurnId(null); }}>Stop AI speech</Button>}</div>}
            </div>
          </aside>
        </div>      )}

      <PrivateClientConsultationPanel
        sessionId={activeBackendSessionId == null ? null : String(activeBackendSessionId)}
        open={clientConsultationOpen}
        available={clientConsultationAvailable}
        initialQuestion={clientConsultationQuestion}
        onClose={() => setClientConsultationOpen(false)}
        onIdentity={handleClientIdentity}
      />

      {isFinishingProceeding && (
        <div
          role="status"
          aria-live="polite"
          className="fixed inset-0 z-[100] flex items-center justify-center bg-background/90 px-4 backdrop-blur-sm"
        >
          <div className="w-full max-w-md rounded-2xl border border-border bg-card p-8 text-center shadow-2xl">
            <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/10 text-primary">
              <Scale className="h-8 w-8 animate-pulse" />
            </div>
            <h2 className="font-serif text-xl font-bold text-foreground">Reviewing your proceeding</h2>
            <p className="mt-3 min-h-6 text-sm text-muted-foreground">
              {EVALUATION_LOADING_MESSAGE}
            </p>
            <Loader2 className="mx-auto mt-5 h-5 w-5 animate-spin text-primary" aria-hidden="true" />
            <p className="mt-4 text-xs text-muted-foreground">Your saved transcript is being assessed.</p>
          </div>
        </div>
      )}

      {!isFinishingProceeding && evaluationReportUnavailable && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="evaluation-unavailable-title"
          className="fixed inset-0 z-[100] flex items-center justify-center bg-background/90 px-4 backdrop-blur-sm"
        >
          <div className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 shadow-2xl sm:p-8">
            <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-muted text-muted-foreground">
              <Scale className="h-6 w-6" />
            </div>
            <h2 id="evaluation-unavailable-title" className="font-serif text-xl font-bold text-foreground">
              Evaluation report unavailable
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              {evaluationEligibilityBlocked
                ? `This hearing is not eligible for evaluation yet: ${evaluationFailureMessage} Continue the hearing, then try again.`
                : evaluationFailureMessage}
            </p>
            <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button variant="outline" onClick={() => setEvaluationReportUnavailable(false)}>
                {evaluationEligibilityBlocked ? 'Continue Hearing' : 'Back to Courtroom'}
              </Button>
              {!evaluationEligibilityBlocked && (
                <Button onClick={handleFinishProceeding} disabled={isCourtroomBusy}>
                  Retry Evaluation
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Global Courtroom Modals */}
      <ObjectionModal />
      <EvidenceViewerModal />
      <CaseFileModal />
    </div>
  );
}
