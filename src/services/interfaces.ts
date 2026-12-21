// ============================================================
// COURTLY — Service Interfaces
// ============================================================

import type {
  StudentProfile, Simulation, SimulationSession,
  TranscriptEntry, JudicialRuling, CaseFile,
  LegalDocument, LegalCitation, ResearchSession, ResearchMessage,
  PerformanceReport, LegalDomain, Jurisdiction, Notification, CertificateRecord
} from '@/types';

export interface GuestAuthResponse {
  access_token?: string | null;
  token_type: string;
  expires_in: number;
  session_id: number;
  case_slug: string;
  level_number: number;
  guest_id?: number;
  guest_user?: {
    id: number;
    email: string;
    full_name: string;
    role: string;
  };
  level?: number;
  status?: string;
  current_stage?: number;
  user?: {
    id: number;
    email: string;
    full_name: string;
    role: string;
  };
}

export interface AuthService {
  getCurrentUser(): Promise<StudentProfile | null>;
  login(credentials: { email: string; password?: string }): Promise<StudentProfile>;
  register(data: Partial<StudentProfile> & { password?: string }): Promise<StudentProfile>;
  logout(): Promise<void>;
  updateProfile(data: Partial<StudentProfile>): Promise<StudentProfile>;
  changePassword?(currentPassword: string, newPassword: string): Promise<void>;
  createGuestSession?(caseSlug?: string): Promise<GuestAuthResponse>;
}

export interface SimulationService {
  getDomains(): Promise<LegalDomain[]>;
  getJurisdictions(): Promise<Jurisdiction[]>;
  getSimulations(filters?: { domain?: string; difficulty?: string; search?: string }): Promise<Simulation[]>;
  getSimulationById(id: string): Promise<Simulation | null>;
  getCaseFile(simulationId: string, activeSessionId?: string): Promise<CaseFile | null>;
}

export interface OrchestrationStepPayload {
  user_prompt?: string | null;
  requested_action?: string | null;
  witness_id?: string | null;
}

export interface BackendOrchestrationTurn {
  id: number;
  sequence_no: number;
  speaker_type: string;
  stage_index: number;
  text: string;
  created_at: string;
  metadata?: Record<string, unknown> | null;
}

export interface BackendOrchestrationObjection {
  id: number;
  turn_id: number;
  objection_type: string;
  grounds: string;
  ruling: 'pending' | 'sustained' | 'overruled';
  reasoning?: string | null;
  created_at: string;
}

export interface BackendOrchestrationResult {
  session_id: number;
  current_stage: number;
  current_stage_name: string;
  active_speaker: string;
  next_expected_speaker: string;
  turns_generated: BackendOrchestrationTurn[];
  objection?: BackendOrchestrationObjection | null;
  is_stage_complete: boolean;
  session_completed: boolean;
}

export interface BackendObjectionRulingResponse {
  objection_id: number;
  turn_id: number;
  objection_type: string;
  grounds: string;
  ruling: 'sustained' | 'overruled' | 'pending';
  reasoning?: string | null;
  judge_turn_id: number;
  judge_spoken_text: string;
  procedural_action?: string | null;
}

export interface CourtroomService {
  createSession(simulationId: string, role?: string, difficulty?: string): Promise<SimulationSession>;
  getSession(sessionId: string): Promise<SimulationSession | null>;
  submitObjection(sessionId: string, objectionType: string, grounds: string, turnId?: number): Promise<JudicialRuling>;
  evaluateObjection?(sessionId: string, objectionId: number | string): Promise<BackendObjectionRulingResponse>;
  tenderEvidence(sessionId: string, evidenceId: string): Promise<boolean>;
  recordTranscript(sessionId: string, entry: Omit<TranscriptEntry, 'id' | 'timestamp'>): Promise<TranscriptEntry>;
  completeSession(sessionId: string, scores?: unknown): Promise<PerformanceReport>;
  postTurn?(sessionId: string, text: string): Promise<TranscriptEntry>;
  getTranscript?(sessionId: string): Promise<TranscriptEntry[]>;
  advanceStage?(sessionId: string): Promise<{ current_stage: number; stage: number }>;
  getReport?(sessionId: string): Promise<PerformanceReport | null>;
  orchestrate?(
    sessionId: string,
    payload?: OrchestrationStepPayload,
    fetchOptions?: Record<string, unknown>,
  ): Promise<BackendOrchestrationResult>;
}

export interface ResearchService {
  getDocuments(domain?: string, query?: string): Promise<LegalDocument[]>;
  getDocumentById(id: string): Promise<LegalDocument | null>;
  searchLegalSources(query: string, domain?: string): Promise<LegalCitation[]>;
  queryAssistant(sessionId: string, prompt: string): Promise<ResearchMessage>;
  getResearchSessions(): Promise<ResearchSession[]>;
}

export interface BackendLevelProgressItem {
  level_number: number;
  level?: number;
  status: string;
  unlocked?: boolean;
  best_score: number | null;
  attempts?: number;
}

export interface BackendOverallProgress {
  levels_passed: number;
  certificate_eligible: boolean;
}

export interface CourtlySubscription {
  tier: 'free' | 'pro';
  status: string;
  starts_at: string | null;
  expires_at: string | null;
  source: string;
  accessible_level_numbers: number[];
  demo_all_levels: boolean;
}

export interface SubscriptionPlan {
  tier: 'free' | 'pro';
  name: string;
  levels: number[];
  features: string[];
  price: { amount: number; currency: string } | null;
}

export interface SubscriptionPlansResponse {
  plans: SubscriptionPlan[];
  pricing_configured: boolean;
  payment_provider_enabled: boolean;
  demo_activation_available: boolean;
}

export interface BackendSessionHistoryRecord {
  session_id: number;
  case_slug: string;
  case_title: string | null;
  level_number: number;
  student_role?: string;
  current_stage?: number;
  status: string;
  created_at: string | null;
  overall_score: number | null;
  passed: boolean | null;
  criterion_scores: Array<{
    criterion_code: string;
    score: number | null;
    explanation: string;
    feedback?: string | null;
    assessment_status?: 'assessed' | 'insufficient_evidence' | 'not_observed' | 'not_assessed';
    evidence_quote?: string | null;
    assessment_method?: string;
    rubric_version?: string;
    behaviour_breakdown?: {
      behaviours?: Array<{
        behaviour_id: string;
        title: string;
        allocation: number;
        status: string;
        earned_points: number | null;
        evidence_quotes?: string[];
        reason?: string;
      }>;
    } | unknown[] | null;
  }>;
  completed_early?: boolean;
  assessment_available?: boolean;
  assessment_coverage?: number;
  scored_criteria_count?: number;
  provisional?: boolean;
  assessment_method?: string;
  rubric_version?: string;
}

export interface BackendUserProgress {
  levels: BackendLevelProgressItem[];
  overall: BackendOverallProgress;
}

export interface PerformanceService {
  getReport(sessionId: string): Promise<PerformanceReport | null>;
  getUserReports(userId: string): Promise<PerformanceReport[]>;
  getAggregateStats(userId: string): Promise<{
    completedSimulations: number;
    totalHours: number;
    averageScore: number;
    skillAverages: Record<string, number>;
  }>;
  getProgress?(): Promise<BackendUserProgress>;
  getLevels?(): Promise<unknown>;
}

export interface CertificateService {
  claim(): Promise<CertificateRecord>;
  getMine?(): Promise<CertificateRecord[]>;
  verify(code: string): Promise<CertificateRecord>;
}

export interface NotificationService {
  getNotifications(): Promise<Notification[]>;
  markAsRead(id: string): Promise<void>;
  markAllAsRead(): Promise<void>;
}
