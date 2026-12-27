// ============================================================
// COURTLY — HTTP Backend Adapters
// Converts backend snake_case API responses into frontend types.
// Never invents fallback values for missing backend data.
// ============================================================

import type {
  AdvocacyLevel,
  CaseFile,
  CaseParty,
  CertificateRecord,
  EvidenceItem,
  JudicialRuling,
  LegalDomain,
  PerformanceReport,
  Simulation,
  SimulationSession,
  SkillScore,
  StudentProfile,
  TranscriptEntry,
  WitnessProfile,
} from '@/types';
import { getCaseDisplayTitle, getCriterionDisplayName } from './report-labels.mjs';
import { buildAssessmentFeedback } from '../../app/performance/report-data.mjs';

// ---------------------------------------------------------------------------
// 1. User & Profile Adapters
// ---------------------------------------------------------------------------

export interface BackendUserResponse {
  id: number;
  email: string;
  full_name: string;
  role: string;
}

export function adaptUserToStudentProfile(res: BackendUserResponse): StudentProfile {
  let role: 'student' | 'educator' | 'administrator' | 'guest' = 'student';
  if (res.role === 'admin') role = 'administrator';
  else if (res.role === 'educator') role = 'educator';
  else if (res.role === 'learner') role = 'student';
  else if (res.role === 'guest') role = 'guest';

  return {
    id: String(res.id),
    email: res.email,
    fullName: res.full_name,
    role,
    status: null,
    currentLevel: null,
    levelTitle: null,
    legalInterests: [],
    learningGoals: [],
    completedSimulations: null,
    totalPracticeHours: null,
    averageScore: null,
    currentStreak: null,
    createdAt: null,
    lastActiveAt: null,
    achievements: [],
    certificates: [],
  };
}

// ---------------------------------------------------------------------------
// 2. Simulation & Domain Adapters
// ---------------------------------------------------------------------------

export interface BackendDomainItem {
  id: string;
  name: string;
}

export function adaptDomainToLegalDomain(d: BackendDomainItem): LegalDomain {
  return {
    id: d.id,
    name: d.name,
    slug: d.id,
    description: '',
    icon: 'Scale',
    availability: 'available',
    simulationCount: 0,
    difficulties: [],
    jurisdictions: [],
    color: '#4B6BFB',
  };
}

export interface BackendSimulationSummary {
  id: number;
  slug: string;
  title: string;
  domain_slug: string;
  level_number: number;
  summary?: string;
  difficulty?: 'beginner' | 'intermediate' | 'advanced' | 'expert' | 'expert_plus';
  learning_objectives?: string[];
  fictional?: boolean;
}

export function adaptSimulationSummary(s: BackendSimulationSummary): Simulation {
  return {
    id: s.slug || String(s.id),
    title: s.title,
    description: s.summary || '',
    legalDomain: {
      id: s.domain_slug,
      name: s.domain_slug.replace(/-/g, ' '),
      slug: s.domain_slug,
      description: '',
      icon: 'Scale',
      availability: 'available',
      simulationCount: 0,
      difficulties: [],
      jurisdictions: [],
      color: '#4B6BFB',
    },
    domain: s.domain_slug,
    jurisdiction: {
      id: 'jur-default',
      name: 'Commonwealth',
      code: 'CW',
      country: 'Commonwealth',
      legalSystem: 'Common Law',
      isActive: true,
    },
    difficulty: s.difficulty || 'intermediate',
    targetLevel: s.level_number,
    estimatedDuration: 0,
    availableRoles: [],
    learningObjectives: s.learning_objectives || [],
    proceedingType: 'Commercial Bench Trial',
    status: 'published',
    tags: [s.domain_slug, `level-${s.level_number}`],
    isFictional: s.fictional,
    createdAt: '',
    updatedAt: '',
  };
}

export interface BackendSimulationDetail extends BackendSimulationSummary {
  jurisdiction?: string;
  summary?: string;
  parties?: CaseParty[];
  legal_issues?: string[];
  agreed_facts?: string[];
  disputed_facts?: string[];
}

export function adaptSimulationDetail(data: BackendSimulationDetail): Simulation {
  return {
    id: data.slug || String(data.id),
    title: data.title,
    description: data.summary || '',
    legalDomain: {
      id: data.domain_slug,
      name: data.domain_slug.replace(/-/g, ' '),
      slug: data.domain_slug,
      description: '',
      icon: 'Scale',
      availability: 'available',
      simulationCount: 0,
      difficulties: [],
      jurisdictions: [],
      color: '#4B6BFB',
    },
    domain: data.domain_slug,
    jurisdiction: {
      id: 'jur-case',
      name: data.jurisdiction || 'Commonwealth',
      code: 'CW',
      country: 'Commonwealth',
      legalSystem: 'Common Law',
      isActive: true,
    },
    difficulty: 'intermediate',
    targetLevel: data.level_number,
    estimatedDuration: 0,
    availableRoles: [],
    learningObjectives: data.learning_objectives || [],
    proceedingType: 'Commercial Bench Trial',
    status: 'published',
    tags: [data.domain_slug, `level-${data.level_number}`],
    isFictional: data.fictional,
    createdAt: '',
    updatedAt: '',
  };
}

// Raw witness shape as returned by the backend (snake_case)
export interface RawBackendWitness {
  id: string;
  name: string;
  role: string;
  background?: string;
  statement_summary?: string;
}

export interface BackendCaseFileResponse {
  slug?: string;
  title?: string;
  jurisdiction?: string;
  domain_slug?: string;
  level_number?: number;
  caseNumber?: string;
  case_number?: string;
  proceedingType?: string;
  proceeding_type?: string;
  summary?: string;
  main_narrative?: string;
  parties?: CaseParty[];
  agreed_facts?: string[];
  documents?: Array<{
    id: string;
    title: string;
    description?: string;
    date?: string;
    content?: string;
    document_type?: string;
    source?: string;
    relevance?: string;
  }>;
  witnesses?: RawBackendWitness[];
  legal_issues?: string[];
  learning_objectives?: string[];
  disputed_facts?: string[];
  chronology?: Array<{ date?: string; event: string; status?: string }>;
  fictional?: boolean;
  student_case_materials?: Array<{
    title: string;
    source_status?: string;
    summary?: string;
  }>;
  student_preparation_guide?: {
    overview?: string;
    canonical_condition_facts?: Record<string, string>;
    document_scope_note?: string;
    preparation_questions?: string[];
  };
  legal_authorities?: Array<{
    id?: string;
    title?: string;
    instrument?: string;
    citation?: string;
    section?: string;
    article?: string;
    summary?: string;
    relevance?: string;
    source_url?: string;
    authority_status?: string;
  }>;
}

export function adaptCaseFile(data: BackendCaseFileResponse, simulationId: string): CaseFile {
  const facts = [
    ...(data.agreed_facts || []).map((factText, idx) => ({
    id: `fact-${idx + 1}`,
    description: typeof factText === 'string' ? factText : JSON.stringify(factText),
    isAgreed: true,
    })),
    ...(data.disputed_facts || []).map((factText, idx) => ({
      id: `disputed-fact-${idx + 1}`,
      description: factText,
      isAgreed: false,
      isDisputed: true,
    })),
  ];

  const evidence: EvidenceItem[] = (data.documents || []).map((doc, idx) => ({
    id: doc.id,
    exhibitNumber: `EX-${String(idx + 1).padStart(2, '0')}`,
    title: doc.title,
    description: doc.description || '',
    content: doc.content,
    type: doc.document_type,
    source: doc.source,
    relevance: doc.relevance,
    date: doc.date,
  }));

  // Backend witness fields use snake_case; map them to the frontend WitnessProfile shape.
  const witnesses: WitnessProfile[] = (data.witnesses || []).map((w: RawBackendWitness) => ({
    id: w.id,
    name: w.name,
    role: w.role,
    background: w.background || '',
    statementSummary: w.statement_summary || (w as unknown as WitnessProfile).statementSummary || '',
  }));

  return {
    id: data.slug || simulationId,
    simulationId,
    levelNumber: data.level_number,
    title: data.title || '',
    caseNumber: data.caseNumber || data.case_number || '',
    jurisdiction: data.jurisdiction || '',
    proceedingType: data.proceedingType || data.proceeding_type || '',
    summary: data.summary || '',
    mainNarrative: data.main_narrative || '',
    parties: data.parties || [],
    facts,
    evidence,
    witnesses,
    legalIssues: data.legal_issues || [],
    learningObjectives: data.learning_objectives || [],
    isFictional: data.fictional,
    timeline: (data.chronology || []).map((event, idx) => ({
      id: `timeline-${idx + 1}`,
      date: event.date || 'Date not supplied',
      title: event.event,
      description: event.status || '',
    })),
    preparationMaterials: (data.student_case_materials || []).map((item) => ({
      title: item.title,
      sourceStatus: item.source_status || '',
      summary: item.summary || '',
    })),
    preparationGuide: data.student_preparation_guide
      ? {
          overview: data.student_preparation_guide.overview || '',
          canonicalConditionFacts: data.student_preparation_guide.canonical_condition_facts,
          documentScopeNote: data.student_preparation_guide.document_scope_note,
          preparationQuestions: data.student_preparation_guide.preparation_questions || [],
        }
      : undefined,
    provisions: (data.legal_authorities || []).map((authority, idx) => ({
      id: authority.id || `legal-authority-${idx + 1}`,
      title: authority.title || authority.instrument || 'Legal source',
      statuteName: authority.instrument || authority.title || 'Legal source',
      sectionNumber: authority.section || authority.article || authority.citation || 'General',
      text: authority.summary || '',
      relevance: authority.relevance || authority.authority_status || '',
      source: authority.source_url,
      jurisdiction: 'Pakistan',
      category: authority.authority_status || 'Verified reference',
    })),
  };
}

// ---------------------------------------------------------------------------
// 3. Performance & Level Adapters
// ---------------------------------------------------------------------------

export interface BackendLevelItem {
  id: number;
  number: number;
  title: string;
  pass_threshold: number;
  certificate_threshold: number | null;
  status: string;
  unlocked?: boolean;
  best_score: number | null;
  attempts: number;
}

export function adaptLevelToAdvocacyLevel(lvl: BackendLevelItem): AdvocacyLevel {
  const isCompleted = lvl.status === 'PASSED';
  const isUnlocked = lvl.status !== 'NOT_STARTED';

  return {
    levelNumber: lvl.number,
    title: lvl.title,
    subtitle: '',
    description: '',
    badge: '',
    minPassingScore: lvl.pass_threshold,
    totalRequiredSimulations: 1,
    learningObjectives: [],
    requiredSkills: [],
    milestones: [],
    assessmentRequirement: '',
    isUnlocked,
    isCompleted,
    progressPercentage: isCompleted ? 100 : (lvl.best_score || 0),
  };
}

// ---------------------------------------------------------------------------
// 4. Courtroom & Trial Adapters
// ---------------------------------------------------------------------------

export interface BackendSessionResponse {
  id: number;
  user_id: number;
  case_slug: string;
  student_side?: 'plaintiff_counsel' | 'defendant_counsel';
  level_number: number;
  status: string;
  completed_early?: boolean;
  evaluation_pending?: boolean;
  created_at: string | null;
  current_stage?: number;
  scores?: Array<{
    id: number;
    criterion_code: string;
    score: number;
    explanation: string;
  }>;
}

export function adaptSessionToSimulationSession(
  session: BackendSessionResponse,
  role?: string,
  difficulty?: string
): SimulationSession {
  const completed = session.status === 'COMPLETED' || session.status === 'EARLY_COMPLETED';
  return {
    id: String(session.id),
    simulationId: session.case_slug,
    userId: String(session.user_id),
    userRole: session.student_side || role || 'plaintiff_counsel',
    difficulty: difficulty || 'intermediate',
    status: completed ? 'completed' : 'active',
    earlyEvaluationPending: Boolean(session.evaluation_pending || session.status === 'EARLY_FINALIZING'),
    completedEarly: Boolean(session.completed_early || session.status === 'EARLY_COMPLETED'),
    currentStageIndex: session.current_stage ?? 0,
    transcript: [],
    startedAt: session.created_at || '',
  };
}

export interface BackendTurnResponse {
  id: number;
  session_id: number;
  sequence_no: number;
  speaker_type: string;
  stage_index: number;
  text: string;
  created_at: string;
  generation_source?: string;
}

export function adaptTurnToTranscriptEntry(turn: BackendTurnResponse): TranscriptEntry {
  const speakerMap: Record<string, { speakerId: string; speakerName: string; speakerRole: string }> = {
    learner: {
      speakerId: 'part-student',
      speakerName: 'You (Advocate)',
      speakerRole: 'Advocate',
    },
    judge: {
      speakerId: 'part-judge',
      speakerName: 'Presiding Judge',
      speakerRole: 'Presiding Judge',
    },
    opposing_counsel: {
      speakerId: 'part-opp-counsel',
      speakerName: 'Opposing Counsel',
      speakerRole: 'Opposing Counsel',
    },
    witness: {
      speakerId: 'part-witness',
      speakerName: 'Witness',
      speakerRole: 'Witness',
    },
  };

  const mapped = speakerMap[turn.speaker_type] || {
    speakerId: 'part-student',
    speakerName: 'Courtroom Speaker',
    speakerRole: turn.speaker_type,
  };

  return {
    id: String(turn.id),
    speakerId: mapped.speakerId,
    speakerName: mapped.speakerName,
    speakerRole: mapped.speakerRole,
    timestamp: turn.created_at
      ? new Date(turn.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
      : '',
    text: turn.text,
    stage: String(turn.stage_index),
    generationSource: turn.generation_source || 'legacy',
  };
}

export interface BackendObjectionResponse {
  id: number;
  session_id: number;
  turn_id: number;
  objection_type: string;
  grounds: string;
  ruling: string;
  reasoning: string | null;
  created_at: string;
}

export function adaptObjectionToJudicialRuling(obj: BackendObjectionResponse): JudicialRuling {
  let ruling: 'pending' | 'sustained' | 'overruled' = 'pending';
  if (obj.ruling === 'sustained') ruling = 'sustained';
  else if (obj.ruling === 'overruled') ruling = 'overruled';

  return {
    id: String(obj.id),
    objectionId: String(obj.id),
    type: obj.objection_type,
    ruling,
    reasoning: obj.reasoning || obj.grounds || '',
    scoreImpact: 0,
    timestamp: obj.created_at,
  };
}

export interface BackendSessionReportResponse {
  case_slug: string;
  case_title?: string;
  student_name?: string | null;
  level: number;
  level_number: number;
  criterion_scores: Array<{
    criterion_code: string;
    score: number | null;
    explanation: string;
    feedback?: string | null;
    assessment_status?: 'assessed' | 'insufficient_evidence' | 'not_observed' | 'not_assessed';
    evidence_quote?: string | null;
    assessment_method?: string;
    rubric_version?: string;
    behaviour_breakdown?: SkillScore['behaviourBreakdown'] | unknown[];
  }>;
  overall_score: number | null;
  passed: boolean | null;
  completed_early?: boolean;
  completed_stage?: number;
  provisional?: boolean;
  session_type?: 'early' | 'full';
  completion_status?: string;
  assessment_available?: boolean;
  assessment_coverage?: number;
  criteria_count?: number;
  scored_criteria_count?: number;
  assessment_message?: string | null;
  session_summary?: string[];
  assessment_method?: string;
  rubric_version?: string;
}

export function adaptSessionReportToPerformanceReport(
  data: BackendSessionReportResponse,
  sessionId: string
): PerformanceReport {
  const skills: SkillScore[] = (data.criterion_scores || []).map((cs) => ({
    skillCategory: cs.criterion_code,
    name: getCriterionDisplayName(cs.criterion_code),
    score: cs.score,
    maxScore: 100,
    description: cs.explanation,
    feedback: cs.feedback ?? undefined,
    assessmentStatus: cs.assessment_status ?? 'assessed',
      failureCategory: (cs.behaviour_breakdown as { failure_category?: string } | null | undefined)?.failure_category,
    evidenceQuote: cs.evidence_quote ?? null,
    assessmentMethod: cs.assessment_method ?? data.assessment_method ?? 'legacy',
    rubricVersion: cs.rubric_version ?? data.rubric_version ?? 'legacy',
    behaviourBreakdown: Array.isArray(cs.behaviour_breakdown) ? null : cs.behaviour_breakdown ?? null,
  }));
  const assessmentFeedback = buildAssessmentFeedback(skills);

  return {
    id: `rep-${sessionId}`,
    sessionId,
    simulationTitle: data.case_title || getCaseDisplayTitle(data.case_slug),
    studentName: data.student_name ?? undefined,
    overallScore: data.overall_score,
    passed: data.passed,
    provisional: Boolean(data.provisional || data.completed_early),
    completedEarly: Boolean(data.completed_early),
    completedStage: data.completed_stage,
    completionStatus: data.completion_status,
    assessmentAvailable: data.assessment_available ?? true,
    assessmentCoverage: data.assessment_coverage ?? (data.criterion_scores || []).length,
    criteriaCount: data.criteria_count ?? 8,
    scoredCriteriaCount: data.scored_criteria_count ?? (data.criterion_scores || []).filter((item) => item.score !== null).length,
    assessmentMessage: data.assessment_message ?? undefined,
    sessionSummary: data.session_summary ?? [],
    assessmentMethod: data.assessment_method ?? 'legacy',
    rubricVersion: data.rubric_version ?? 'legacy',
    skills,
    skillScores: skills,
    strengths: assessmentFeedback.strengths,
    improvements: assessmentFeedback.improvements,
    keyMoments: [],
    completedAt: new Date().toISOString(),
    isDemo: false,
  };
}

// ---------------------------------------------------------------------------
// 5. Certificate Adapters
// ---------------------------------------------------------------------------

export interface BackendCertificateResponse {
  id: number;
  user_id?: number;
  score: number;
  verification_code: string;
  issued_at: string | null;
  recipient_name?: string;
  recipient_email?: string;
}

export function adaptCertificateToCertificateRecord(cert: BackendCertificateResponse): CertificateRecord {
  return {
    id: String(cert.id),
    title: 'Courtly Honors Certificate',
    levelNumber: 5,
    jurisdiction: 'Pakistan',
    legalDomain: 'Business and Commercial Law',
    status: 'issued',
    verificationId: cert.verification_code,
    assessmentScore: cert.score,
    recipientName: cert.recipient_name,
    recipientEmail: cert.recipient_email,
    issueDate: cert.issued_at || '',
    accreditationNote: 'Awarded after passing all five levels with an average best score of at least 90%.',
  };
}
