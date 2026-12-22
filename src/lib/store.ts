// ============================================================
// COURTLY — Zustand Global Application Store
// ============================================================

import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type {
  StudentProfile, Simulation, SimulationSession, TranscriptEntry,
  EvidenceItem, JudicialRuling, CaseFile, PerformanceReport,
  AdvocacyLevel, Achievement, CertificateRecord
} from '@/types';
import { mockStudent, mockSimulations, mockCaseFiles, mockPerformanceReport } from '@/data/mock-data';
import { mockAdvocacyLevels, mockAchievements, mockCertificates } from '@/data/learning-levels';
import { retainOwnedSession } from '@/app/courtroom/session-restoration.mjs';
import { IS_MOCK_MODE } from '@/lib/runtime-mode';

const USE_MOCKS = IS_MOCK_MODE;
const EMPTY_REAL_USER: StudentProfile = {
  id: '',
  email: '',
  fullName: '',
  role: 'student',
  legalInterests: [],
  learningGoals: [],
};

interface AppState {
  // User & Auth State
  currentUser: StudentProfile;
  isAuthenticated: boolean;
  isGuestMode: boolean;
  isAuthInitialized: boolean;

  // Guest Session & Transfer State
  guestSession: SimulationSession | null;
  guestPerformance: PerformanceReport | null;
  isTransferModalOpen: boolean;
  openTransferModal: () => void;
  closeTransferModal: () => void;
  setGuestSession: (session: SimulationSession | null) => void;

  setCurrentUser: (user: StudentProfile) => void;
  setAuthenticated: (status: boolean) => void;
  finishAuthInitialization: () => void;
  setValidatedAuth: (user: StudentProfile | null, guestSession?: SimulationSession | null) => void;
  clearAuthSession: () => void;
  setGuestMode: (isGuest: boolean) => void;
  updateUserPreferences: (prefs: Partial<StudentProfile>) => void;
  loginAsGuest: () => void;
  loginAsStudent: (studentData?: Partial<StudentProfile>) => void;
  transferGuestDataToAccount: () => void;

  // 5-Level Progression & Certifications
  currentLevel: number;
  levelProgressPercentage: number;
  levels: AdvocacyLevel[];
  achievements: Achievement[];
  certificates: CertificateRecord[];
  updateMilestoneStatus: (levelNum: number, milestoneId: string, completed: boolean) => void;

  // Modals & Sheets
  isAuthModalOpen: boolean;
  authModalMode: 'login' | 'register' | 'admin';
  openAuthModal: (mode?: 'login' | 'register' | 'admin') => void;
  closeAuthModal: () => void;

  isOnboardingOpen: boolean;
  openOnboarding: () => void;
  closeOnboarding: () => void;

  isObjectionModalOpen: boolean;
  openObjectionModal: () => void;
  closeObjectionModal: () => void;

  isEvidenceViewerOpen: boolean;
  selectedEvidenceItem: EvidenceItem | null;
  openEvidenceViewer: (item: EvidenceItem) => void;
  closeEvidenceViewer: () => void;

  isCaseFileModalOpen: boolean;
  openCaseFileModal: () => void;
  closeCaseFileModal: () => void;

  // Active Simulation & Courtroom State
  activeSimulation: Simulation | null;
  activeCaseFile: CaseFile | null;
  activeSession: SimulationSession | null;
  selectedRole: string;
  selectedDifficulty: string;
  isVoiceMode: boolean;
  isMicMuted: boolean;
  audioSpeechVolume: number;
  speechSynthesisEnabled: boolean;

  // Live Courtroom Execution
  courtroomStage: number; // 0 to 5
  isCourtroomActive: boolean;
  isCourtroomPaused: boolean;
  activeSpeakerId: string; // 'part-judge', 'part-opp-counsel', 'part-student', 'part-witness'
  liveTranscript: TranscriptEntry[];
  admittedEvidenceIds: string[];
  recordedObjections: JudicialRuling[];
  sessionTimerSeconds: number;
  recentRuling: JudicialRuling | null;

  // Actions
  setActiveSimulation: (sim: Simulation | null) => void;
  setActiveCaseFile: (caseFile: CaseFile | null) => void;
  setActiveSession: (session: SimulationSession | null) => void;
  setLiveTranscript: (entries: TranscriptEntry[]) => void;
  setSelectedRole: (role: string) => void;
  setSelectedDifficulty: (difficulty: string) => void;
  setVoiceMode: (isVoice: boolean) => void;
  setMicMuted: (isMuted: boolean) => void;
  setSpeechSynthesisEnabled: (enabled: boolean) => void;

  startCourtroomSession: (simId?: string, sessionData?: SimulationSession | null) => void;
  pauseCourtroomSession: () => void;
  resumeCourtroomSession: () => void;
  advanceStage: () => void;
  setCourtroomStage: (stage: number) => void;
  setActiveSpeaker: (speakerId: string) => void;
  addTranscriptEntry: (entry: TranscriptEntry) => void;
  admitEvidence: (evidenceId: string) => void;
  setAdmittedEvidenceIds: (ids: string[]) => void;
  setRecordedObjections: (objections: JudicialRuling[]) => void;
  addRecordedObjection: (objection: JudicialRuling) => void;
  setRecentRuling: (ruling: JudicialRuling | null) => void;
  tickTimer: () => void;
  resetCourtroomSession: () => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      // User & Auth defaults
      currentUser: USE_MOCKS ? mockStudent : EMPTY_REAL_USER,
      isAuthenticated: USE_MOCKS,
      isGuestMode: false,
      isAuthInitialized: USE_MOCKS,

      // Guest Temporary Session
      guestSession: null,
      guestPerformance: null,
      isTransferModalOpen: false,
      openTransferModal: () => set({ isTransferModalOpen: true }),
      closeTransferModal: () => set({ isTransferModalOpen: false }),
      setGuestSession: (session) => set({ guestSession: session }),

      setCurrentUser: (user) => set({ currentUser: user, isAuthenticated: true, isGuestMode: false, isAuthInitialized: true }),
      setAuthenticated: (status) => {
        if (USE_MOCKS) set({ isAuthenticated: status, isGuestMode: !status });
        else if (!status) set({ isAuthenticated: false, isGuestMode: false, currentUser: EMPTY_REAL_USER });
      },
      finishAuthInitialization: () => set({ isAuthInitialized: true }),
      setValidatedAuth: (user, session = null) => {
        const isGuestUser = user?.role === 'guest';
        // Rehydrated guest pointers may predate auth bootstrap. Preserve a
        // pointer only when it belongs to the just-validated backend user;
        // /sessions/{id} then independently confirms ownership before resume.
        const retainedSession = retainOwnedSession({
          user,
          validatedSession: session,
          activeSession: get().activeSession,
          guestSession: get().guestSession,
        });
        const verifiedGuest = isGuestUser && retainedSession?.isGuestSession === true;
        set({
          currentUser: user || EMPTY_REAL_USER,
          // A backend-validated guest token is guest access even when its
          // token-bound session pointer was lost locally. The dashboard can
          // then create a fresh guest session; it must never classify guests
          // as authenticated students or create an unbound /sessions record.
          isAuthenticated: Boolean(user && !isGuestUser),
          isGuestMode: Boolean(isGuestUser),
          guestSession: verifiedGuest ? retainedSession : null,
          activeSession: retainedSession,
          ...(!retainedSession ? {
            isCourtroomActive: false,
            courtroomStage: 0,
            liveTranscript: [],
            admittedEvidenceIds: [],
            recordedObjections: [],
          } : {}),
          isAuthInitialized: true,
        });
      },
      clearAuthSession: () => set({
        currentUser: USE_MOCKS ? mockStudent : EMPTY_REAL_USER,
        isAuthenticated: USE_MOCKS,
        isGuestMode: false,
        guestSession: null,
        activeSession: null,
        isCourtroomActive: false,
        courtroomStage: 0,
        liveTranscript: [],
        admittedEvidenceIds: [],
        recordedObjections: [],
        // On a shared computer the next person must not see the last account's hearing or records.
        guestPerformance: null,
        recentRuling: null,
        selectedEvidenceItem: null,
        sessionTimerSeconds: 0,
        isEvidenceViewerOpen: false,
        isCaseFileModalOpen: false,
        isObjectionModalOpen: false,
        isTransferModalOpen: false,
        ...(USE_MOCKS ? {} : { activeSimulation: null, activeCaseFile: null, levels: [], certificates: [] }),
        isAuthInitialized: true,
      }),
      setGuestMode: (isGuest) => set({
        isGuestMode: isGuest,
        isAuthenticated: USE_MOCKS ? !isGuest : false,
      }),

      loginAsGuest: () => {
        set({
          isGuestMode: true,
          isAuthenticated: false,
        });
      },

      loginAsStudent: (studentData) => {
        set((state) => ({
          currentUser: { ...state.currentUser, ...(studentData || {}) },
          isAuthenticated: true,
          isGuestMode: false,
        }));
      },

      transferGuestDataToAccount: () => {
        const { guestPerformance, currentUser } = get();
        if (guestPerformance) {
          // Merge guest session to account
          set((state) => ({
            currentUser: {
              ...state.currentUser,
              completedSimulations: (state.currentUser.completedSimulations ?? 0) + 1,
            },
            guestSession: null,
            guestPerformance: null,
            isTransferModalOpen: false,
          }));
        }
      },

      updateUserPreferences: (prefs) =>
        set((state) => ({ currentUser: { ...state.currentUser, ...prefs } })),

      // 5-Level Progression Defaults
      currentLevel: USE_MOCKS ? 3 : 1,
      levelProgressPercentage: USE_MOCKS ? 68 : 0,
      levels: USE_MOCKS ? mockAdvocacyLevels : [],
      achievements: USE_MOCKS ? mockAchievements : [],
      certificates: USE_MOCKS ? mockCertificates : [],

      updateMilestoneStatus: (levelNum, milestoneId, completed) => {
        set((state) => ({
          levels: state.levels.map((lvl) =>
            lvl.levelNumber === levelNum
              ? {
                  ...lvl,
                  milestones: lvl.milestones.map((m) =>
                    m.id === milestoneId ? { ...m, isCompleted: completed } : m
                  ),
                }
              : lvl
          ),
        }));
      },

      // Modals
      isAuthModalOpen: false,
      authModalMode: 'login',
      openAuthModal: (mode = 'login') => set({ isAuthModalOpen: true, authModalMode: mode }),
      closeAuthModal: () => set({ isAuthModalOpen: false }),

      isOnboardingOpen: false,
      openOnboarding: () => set({ isOnboardingOpen: true }),
      closeOnboarding: () => set({ isOnboardingOpen: false }),

      isObjectionModalOpen: false,
      openObjectionModal: () => set({ isObjectionModalOpen: true }),
      closeObjectionModal: () => set({ isObjectionModalOpen: false }),

      isEvidenceViewerOpen: false,
      selectedEvidenceItem: null,
      openEvidenceViewer: (item) => set({ isEvidenceViewerOpen: true, selectedEvidenceItem: item }),
      closeEvidenceViewer: () => set({ isEvidenceViewerOpen: false, selectedEvidenceItem: null }),

      isCaseFileModalOpen: false,
      openCaseFileModal: () => set({ isCaseFileModalOpen: true }),
      closeCaseFileModal: () => set({ isCaseFileModalOpen: false }),

      // Active Simulation Defaults
      activeSimulation: USE_MOCKS ? mockSimulations[0] : null,
      activeCaseFile: USE_MOCKS ? mockCaseFiles[0] : null,
      activeSession: null,
      selectedRole: 'plaintiff_counsel',
      selectedDifficulty: 'intermediate',
      isVoiceMode: true,
      isMicMuted: false,
      audioSpeechVolume: 1.0,
      speechSynthesisEnabled: true,

      // Live Courtroom Execution Defaults
      courtroomStage: 0,
      isCourtroomActive: false,
      isCourtroomPaused: false,
      activeSpeakerId: 'part-judge',
      liveTranscript: [],
      admittedEvidenceIds: [],
      recordedObjections: [],
      sessionTimerSeconds: 0,
      recentRuling: null,

      setActiveSimulation: (sim) => {
        const caseFile = sim && USE_MOCKS
          ? mockCaseFiles.find((c) => c.simulationId === sim.id) || mockCaseFiles[0]
          : null;
        set({ activeSimulation: sim, activeCaseFile: caseFile });
      },
      setActiveCaseFile: (caseFile) => set({ activeCaseFile: caseFile }),
      setActiveSession: (session) => set({ activeSession: session }),
      setLiveTranscript: (entries) => set({ liveTranscript: entries }),
      setSelectedRole: (role) => set({ selectedRole: role }),
      setSelectedDifficulty: (difficulty) => set({ selectedDifficulty: difficulty }),
      setVoiceMode: (isVoice) => set({ isVoiceMode: isVoice }),
      setMicMuted: (isMuted) => set({ isMicMuted: isMuted }),
      setSpeechSynthesisEnabled: (enabled) => set({ speechSynthesisEnabled: enabled }),

      startCourtroomSession: (simId, sessionData) => {
        const isReal = get().isGuestMode || !IS_MOCK_MODE;
        const sim = isReal
          ? (get().activeSimulation?.id === simId ? get().activeSimulation : get().activeSimulation)
          : (simId ? mockSimulations.find((s) => s.id === simId) || mockSimulations[0] : get().activeSimulation || mockSimulations[0]);
        // For guest / real-data sessions the activeCaseFile is already set by the courtroom page
        // before this is called. Only fall back to mock for non-guest demo flows.
        const existingCaseFile = get().activeCaseFile;
        const caseFile = existingCaseFile || (isReal ? null : mockCaseFiles.find((c) => c.simulationId === sim?.id) || mockCaseFiles[0]);
        set({
          activeSimulation: sim,
          activeCaseFile: caseFile,
          ...(sessionData ? { activeSession: sessionData } : {}),
          isCourtroomActive: true,
          isCourtroomPaused: false,
          courtroomStage: isReal ? get().courtroomStage : 0,
          sessionTimerSeconds: isReal ? get().sessionTimerSeconds : 0,
          activeSpeakerId: 'part-judge',
          liveTranscript: isReal ? get().liveTranscript : [],
          admittedEvidenceIds: isReal ? get().admittedEvidenceIds : [],
          recordedObjections: isReal ? get().recordedObjections : [],
          recentRuling: isReal ? get().recentRuling : null,
        });
      },

      pauseCourtroomSession: () => set({ isCourtroomPaused: true }),
      resumeCourtroomSession: () => set({ isCourtroomPaused: false }),
      advanceStage: () => set((state) => ({ courtroomStage: Math.min(state.courtroomStage + 1, 5) })),
      setCourtroomStage: (stage) => set({ courtroomStage: stage }),
      setActiveSpeaker: (speakerId) => set({ activeSpeakerId: speakerId }),
      addTranscriptEntry: (entry) =>
        set((state) => ({
          liveTranscript: state.liveTranscript.some((existing) => existing.id === entry.id)
            ? state.liveTranscript
            : [...state.liveTranscript, entry],
        })),
      admitEvidence: (evidenceId) =>
        set((state) => ({
          admittedEvidenceIds: state.admittedEvidenceIds.includes(evidenceId)
            ? state.admittedEvidenceIds
            : [...state.admittedEvidenceIds, evidenceId],
        })),
      setAdmittedEvidenceIds: (ids) => set({ admittedEvidenceIds: Array.from(new Set(ids)) }),
      setRecordedObjections: (objections) =>
        set({
          recordedObjections: objections.filter(
            (obj, idx, arr) => arr.findIndex((o) => o.id === obj.id) === idx
          ),
        }),
      addRecordedObjection: (objection) =>
        set((state) => ({
          recordedObjections: state.recordedObjections.some((o) => o.id === objection.id)
            ? state.recordedObjections
            : [...state.recordedObjections, objection],
        })),
      setRecentRuling: (ruling) => set({ recentRuling: ruling }),
      tickTimer: () => set((state) => ({ sessionTimerSeconds: state.sessionTimerSeconds + 1 })),
      resetCourtroomSession: () =>
        set({
          isCourtroomActive: false,
          isCourtroomPaused: false,
          courtroomStage: 0,
          sessionTimerSeconds: 0,
          activeSpeakerId: 'part-judge',
          liveTranscript: [],
          recentRuling: null,
        }),
    }),
    {
      name: 'courtly_store',
      // Guest hearings use the real backend even in builds whose default
      // mode is mock. Persist their opaque session pointer so a refresh can
      // restore the owner-verified transcript instead of creating a new one.
      partialize: (state) => USE_MOCKS && !state.isGuestMode
        ? {
            currentUser: state.currentUser,
            isAuthenticated: state.isAuthenticated,
            isGuestMode: state.isGuestMode,
            currentLevel: state.currentLevel,
            levelProgressPercentage: state.levelProgressPercentage,
            selectedRole: state.selectedRole,
            selectedDifficulty: state.selectedDifficulty,
            isVoiceMode: state.isVoiceMode,
            speechSynthesisEnabled: state.speechSynthesisEnabled,
          }
        : {
            guestSession: state.guestSession,
            activeSession: state.activeSession,
            isCourtroomActive: state.isCourtroomActive,
            selectedRole: state.selectedRole,
            selectedDifficulty: state.selectedDifficulty,
            isVoiceMode: state.isVoiceMode,
            speechSynthesisEnabled: state.speechSynthesisEnabled,
          },
      merge: (persistedState, currentState) => {
        const merged = { ...currentState, ...(persistedState as Partial<AppState>) };
        if (USE_MOCKS) return merged;
        return {
          ...merged,
          currentUser: EMPTY_REAL_USER,
          isAuthenticated: false,
          isGuestMode: false,
          isAuthInitialized: false,
          currentLevel: 1,
          levelProgressPercentage: 0,
          levels: [],
          achievements: [],
          certificates: [],
          activeSimulation: null,
          activeCaseFile: null,
          // Retain the opaque backend session pointer and active-hearing flag
          // until auth is validated; the courtroom restores authoritative data.
          activeSession: merged.activeSession || null,
          isCourtroomActive: Boolean(merged.isCourtroomActive),
          guestPerformance: null,
          admittedEvidenceIds: [],
        };
      },
    }
  )
);
