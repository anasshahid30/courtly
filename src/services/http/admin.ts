import { apiFetch } from './client';

export type AdminTab = 'overview' | 'users' | 'sessions' | 'cases' | 'certificates' | 'appeals' | 'system';

export interface AdminSystemHealthResponse {
  status: string;
  generated_at: string;
  services: Record<string, { state: string; endpoint?: string }>;
  simulation_model: {
    name: string;
    model_id: string;
    runtime: string;
    quantization: string;
    context_window: number;
    available: boolean;
    model_present: boolean;
    serves: string[];
  };
  evaluation_model: {
    name: string;
    model_id: string;
    base: string;
    endpoint_reachable: boolean;
    residency: string;
    residency_label: string;
    configured_evaluator_mode: string;
    serves: string[];
    note: string;
  };
  historical_benchmarks: {
    label: string;
    evaluator_7b: Record<string, unknown>;
    simulation_3b_rehearsal: Record<string, unknown>;
  };
}

export interface AdminOverviewResponse {
  status: string;
  admin_email: string;
  role: string;
  overview: {
    total_registered_users: number;
    student_accounts: number;
    active_subscriptions: number;
    free_accounts: number;
    pro_accounts: number;
    total_hearings: number;
    completed_hearings: number;
    early_ended_hearings: number;
    in_progress_hearings: number;
    certificates_issued: number;
    evaluation_status_counts: Record<string, number>;
    evaluation_failures_persisted: boolean;
  };
  recent_activity: Array<Record<string, unknown>>;
}

export interface AdminPageResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type AdminUserRecord = {
  id: number;
  email: string;
  full_name: string;
  role: 'learner' | 'educator' | 'admin';
  subscription: { tier: 'free' | 'pro'; status: string; source: string; starts_at: string | null; expires_at: string | null };
  practice_activity: { hearing_count: number; recent_hearings: Array<Record<string, unknown>> };
  academic_progress: { levels_passed: number; levels_total: number; certificates_issued: number };
  account_status_management: string;
};

export type AdminSessionRecord = {
  session_id: number;
  student_id: number;
  student_name: string;
  student_email: string;
  case_slug: string;
  case_title: string | null;
  level_number: number;
  student_role: string;
  status: string;
  current_stage: number;
  created_at: string | null;
  completed_early: boolean;
  evaluation_status: string;
  assessment_coverage: number;
  scored_criteria_count: number;
  overall_score: number | null;
  passed: boolean | null;
  transcript_included: false;
  private_client_consultation_included: false;
};

class HttpAdminService {
  getOverview(): Promise<AdminOverviewResponse> {
    return apiFetch('/api/v1/admin/dashboard');
  }

  getUsers(params: { q?: string; role?: string; tier?: string; subscriptionStatus?: string }): Promise<AdminPageResponse<AdminUserRecord>> {
    const search = new URLSearchParams();
    if (params.q) search.set('q', params.q);
    if (params.role) search.set('role', params.role);
    if (params.tier) search.set('subscription_tier', params.tier);
    if (params.subscriptionStatus) search.set('subscription_status', params.subscriptionStatus);
    return apiFetch(`/api/v1/admin/users?${search.toString()}`);
  }

  getSessions(params: { q?: string; status?: string; evaluationStatus?: string; level?: string }): Promise<AdminPageResponse<AdminSessionRecord>> {
    const search = new URLSearchParams();
    if (params.q) search.set('q', params.q);
    if (params.status) search.set('status', params.status);
    if (params.evaluationStatus) search.set('evaluation_status', params.evaluationStatus);
    if (params.level) search.set('level_number', params.level);
    return apiFetch(`/api/v1/admin/sessions?${search.toString()}`);
  }

  getCases(): Promise<Array<Record<string, unknown>>> {
    return apiFetch('/api/v1/admin/cases');
  }

  getCertificates(query = ''): Promise<AdminPageResponse<Record<string, unknown>>> {
    return apiFetch(`/api/v1/admin/certificates${query ? `?q=${encodeURIComponent(query)}` : ''}`);
  }

  getAppeals(status = 'open'): Promise<Array<Record<string, unknown>>> {
    return apiFetch(`/api/v1/admin/appeals?status=${encodeURIComponent(status)}`);
  }

  getSystemHealth(): Promise<AdminSystemHealthResponse> {
    return apiFetch('/api/v1/admin/system-health');
  }

  resolveAppeal(id: number, decision: 'upheld' | 'rejected', resolutionNote: string): Promise<Record<string, unknown>> {
    return apiFetch(`/api/v1/admin/appeals/${id}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ decision, resolution_note: resolutionNote || null }),
    });
  }
}

export const httpAdminService = new HttpAdminService();
