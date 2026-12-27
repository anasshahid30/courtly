// ============================================================
// COURTLY — HTTP Courtroom Service
// Phase 7: orchestrate() and advanceStage() accept optional ApiFetchOptions
// so callers can pass a custom timeoutMs for long-running LLM requests.
// ============================================================

import { ApiRequestError, apiFetch, type ApiFetchOptions } from './client';
import {
  adaptSessionToSimulationSession,
  adaptTurnToTranscriptEntry,
  adaptObjectionToJudicialRuling,
  adaptSessionReportToPerformanceReport,
  type BackendSessionResponse,
  type BackendTurnResponse,
  type BackendObjectionResponse,
  type BackendSessionReportResponse,
} from './adapters';
import type {
  BackendObjectionRulingResponse,
  BackendOrchestrationResult,
  CourtroomService,
  OrchestrationStepPayload,
} from '../interfaces';
import type {
  JudicialRuling,
  PerformanceReport,
  SimulationSession,
  TranscriptEntry,
} from '@/types';

export interface EvaluationJobStatus {
  session_id: number;
  status: 'none' | 'queued' | 'running' | 'succeeded' | 'failed';
  criteria_total: number;
  criteria_completed: number;
  current_criterion: string | null;
  error: string | null;
  report_ready: boolean;
  session_status: string;
  evaluation_async?: boolean;
}

export interface PendingEvaluations {
  in_progress: Array<{ session_id: number; status: string; criteria_total: number; criteria_completed: number; current_criterion: string | null }>;
  ready: Array<{ session_id: number; status: string; criteria_total: number; criteria_completed: number; current_criterion: string | null }>;
  failed: Array<{ session_id: number; status: string; error: string | null }>;
}

interface BackendStageAdvanceResponse {
  current_stage: number;
  stage: number;
}

interface BackendPresentedEvidenceResponse {
  id: number;
  session_id: number;
  evidence_id: string;
  title: string;
  presented_at: string;
}

export interface AudioTranscriptionResponse {
  text: string;
  language: string;
  duration_seconds: number;
}

export class HttpCourtroomService implements CourtroomService {
  async transcribeCalibrationAudio(audio: Blob): Promise<AudioTranscriptionResponse> {
    return apiFetch<AudioTranscriptionResponse>('/api/v1/voice/calibrate', {
      method: 'POST',
      headers: { 'Content-Type': audio.type || 'audio/webm' },
      body: audio,
      timeoutMs: 120_000,
    });
  }

  async transcribeAudio(sessionId: string, audio: Blob): Promise<AudioTranscriptionResponse> {
    return apiFetch<AudioTranscriptionResponse>(`/api/v1/sessions/${sessionId}/transcribe`, {
      method: 'POST',
      headers: { 'Content-Type': audio.type || 'audio/webm' },
      body: audio,
      timeoutMs: 120_000,
    });
  }

  async createSession(
    simulationId: string,
    role?: string,
    difficulty?: string
  ): Promise<SimulationSession> {
    const data = await apiFetch<BackendSessionResponse>('/api/v1/sessions', {
      method: 'POST',
      body: JSON.stringify({
        case_slug: simulationId,
        student_side: role === 'defendant_counsel' ? 'defendant_counsel' : 'plaintiff_counsel',
      }),
    });

    return adaptSessionToSimulationSession(data, role, difficulty);
  }

  async getSession(sessionId: string): Promise<SimulationSession | null> {
    try {
      const data = await apiFetch<BackendSessionResponse>(`/api/v1/sessions/${sessionId}`);
      return adaptSessionToSimulationSession(data);
    } catch (error) {
      // A missing/expired session is a normal restoration outcome. Preserve
      // other errors so the UI can distinguish a backend outage from 404.
      if (error instanceof Error && error.message.includes('HTTP 404:')) return null;
      throw error;
    }
  }

  async postTurn(sessionId: string, text: string): Promise<TranscriptEntry> {
    const data = await apiFetch<BackendTurnResponse>(`/api/v1/sessions/${sessionId}/turns`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    });

    return adaptTurnToTranscriptEntry(data);
  }

  async getTranscript(sessionId: string): Promise<TranscriptEntry[]> {
    const list = await apiFetch<BackendTurnResponse[]>(`/api/v1/sessions/${sessionId}/turns`);
    return [...list]
      .sort((left, right) => left.sequence_no - right.sequence_no)
      .map(adaptTurnToTranscriptEntry);
  }

  async submitObjection(
    sessionId: string,
    objectionType: string,
    grounds: string,
    turnId?: number
  ): Promise<JudicialRuling> {
    const body: Record<string, unknown> = {
      objection_type: objectionType,
      grounds,
    };
    if (turnId !== undefined && turnId !== null) {
      body.turn_id = turnId;
    }

    const data = await apiFetch<BackendObjectionResponse>(
      `/api/v1/sessions/${sessionId}/objections`,
      {
        method: 'POST',
        body: JSON.stringify(body),
      }
    );

    return adaptObjectionToJudicialRuling(data);
  }

  async evaluateObjection(
    sessionId: string,
    objectionId: number | string
  ): Promise<BackendObjectionRulingResponse> {
    return apiFetch<BackendObjectionRulingResponse>(
      `/api/v1/sessions/${sessionId}/objections/${objectionId}/evaluate`,
      {
        method: 'POST',
      }
    );
  }

  async getObjections(sessionId: string): Promise<JudicialRuling[]> {
    const list = await apiFetch<BackendObjectionResponse[]>(
      `/api/v1/sessions/${sessionId}/objections`
    );
    return list.map(adaptObjectionToJudicialRuling);
  }

  async advanceStage(sessionId: string): Promise<BackendStageAdvanceResponse> {
    return apiFetch<BackendStageAdvanceResponse>(`/api/v1/sessions/${sessionId}/advance`, {
      method: 'POST',
    });
  }

  async orchestrate(
    sessionId: string,
    payload?: OrchestrationStepPayload,
    fetchOptions?: ApiFetchOptions,
  ): Promise<BackendOrchestrationResult> {
    return apiFetch<BackendOrchestrationResult>(`/api/v1/sessions/${sessionId}/orchestrate`, {
      method: 'POST',
      body: JSON.stringify(payload || {}),
      ...fetchOptions,
    });
  }

  async getReport(sessionId: string): Promise<PerformanceReport | null> {
    try {
      return await this.getReportOrThrow(sessionId);
    } catch {
      return null;
    }
  }

  async getReportOrThrow(sessionId: string): Promise<PerformanceReport> {
    const data = await apiFetch<BackendSessionReportResponse>(`/api/v1/sessions/${sessionId}/report`);
    return adaptSessionReportToPerformanceReport(data, sessionId);
  }

  /**
   * Start a deferred (asynchronous) evaluation. Returns immediately with a job
   * status; the backend runs the SAME validated rubric in a durable background
   * job, so the student can leave the page while it runs. Eligibility/validation
   * errors (e.g. 409) are still raised here before anything is enqueued.
   */
  async startEvaluation(sessionId: string): Promise<EvaluationJobStatus> {
    try {
      return await apiFetch<EvaluationJobStatus>(
        `/api/v1/sessions/${sessionId}/complete?defer=true`,
        { method: 'POST' },
      );
    } catch (error) {
      throw new CourtroomEvaluationRequestError('submit', sessionId, error);
    }
  }

  /** Durable evaluation progress (criteria completed of eight), safe to poll. */
  async getEvaluationStatus(sessionId: string): Promise<EvaluationJobStatus> {
    return apiFetch<EvaluationJobStatus>(`/api/v1/sessions/${sessionId}/evaluation`);
  }

  /** Mark a finished evaluation as seen so its 'ready' notice stops recurring. */
  async acknowledgeEvaluation(sessionId: string): Promise<void> {
    try {
      await apiFetch(`/api/v1/sessions/${sessionId}/evaluation/acknowledge`, { method: 'POST' });
    } catch {
      /* Acknowledgement is best-effort; the report remains viewable regardless. */
    }
  }

  /** Running evaluations and finished-but-unseen reports for the current student. */
  async getPendingEvaluations(): Promise<PendingEvaluations> {
    return apiFetch<PendingEvaluations>(`/api/v1/me/evaluations/pending`);
  }

  async tenderEvidence(sessionId: string, evidenceId: string): Promise<boolean> {
    await apiFetch<BackendPresentedEvidenceResponse>(
      `/api/v1/sessions/${sessionId}/evidence`,
      {
        method: 'POST',
        body: JSON.stringify({ evidence_id: evidenceId }),
      }
    );
    return true;
  }

  async getPresentedEvidence(sessionId: string): Promise<string[]> {
    const list = await apiFetch<BackendPresentedEvidenceResponse[]>(
      `/api/v1/sessions/${sessionId}/evidence`
    );
    return list.map((item) => item.evidence_id);
  }

  async recordTranscript(
    sessionId: string,
    entry: Omit<TranscriptEntry, 'id' | 'timestamp'>
  ): Promise<TranscriptEntry> {
    return this.postTurn(sessionId, entry.text);
  }

  async completeSession(sessionId: string, scores?: unknown): Promise<PerformanceReport> {
    try {
      await apiFetch(`/api/v1/sessions/${sessionId}/complete`, {
        method: 'POST',
        ...(scores === undefined ? {} : { body: JSON.stringify(scores) }),
      });
    } catch (error) {
      throw new CourtroomEvaluationRequestError('submit', sessionId, error);
    }

    try {
      return await this.getReportOrThrow(sessionId);
    } catch (error) {
      throw new CourtroomEvaluationRequestError('report', sessionId, error);
    }
  }
}

export class CourtroomEvaluationRequestError extends Error {
  public readonly method: string;
  public readonly endpoint: string;
  public readonly status: number | null;
  public readonly responseBody: string | null;

  constructor(
    public readonly phase: 'submit' | 'report',
    public readonly sessionId: string,
    cause: unknown,
  ) {
    super(cause instanceof Error ? cause.message : String(cause));
    this.name = 'CourtroomEvaluationRequestError';
    const requestError = cause instanceof ApiRequestError ? cause : null;
    this.method = requestError?.method || (phase === 'submit' ? 'POST' : 'GET');
    this.endpoint = requestError?.url || `/api/v1/sessions/${sessionId}/${phase === 'submit' ? 'complete' : 'report'}`;
    this.status = requestError?.status ?? null;
    this.responseBody = requestError?.responseBody || null;
  }
}

export const httpCourtroomService = new HttpCourtroomService();
