// ============================================================
// COURTLY — HTTP Authentication Service
// ============================================================

import { apiFetch, setAuthToken, setCsrfToken } from './client';
import { adaptUserToStudentProfile, type BackendUserResponse } from './adapters';
import type { AuthService, GuestAuthResponse } from '../interfaces';
import type { SimulationSession, StudentProfile } from '@/types';

interface CsrfResponse { csrf_token: string }

async function activateCookieSession(): Promise<void> {
  const response = await apiFetch<CsrfResponse>('/api/v1/auth/csrf');
  setCsrfToken(response.csrf_token);
  setAuthToken('cookie-session');
}

export type { GuestAuthResponse };

export class HttpAuthService implements AuthService {
  async createGuestSession(caseSlug: string = 'contract_breach_demo'): Promise<GuestAuthResponse> {
    const res = await apiFetch<GuestAuthResponse>('/api/v1/auth/guest', {
      method: 'POST',
      body: JSON.stringify({ case_slug: caseSlug }),
    });

    if (res) await activateCookieSession();

    return res;
  }

  async register(data: Partial<StudentProfile> & { password?: string }): Promise<StudentProfile> {
    if (!data.password) throw new Error('A password is required to register');
    const res = await apiFetch<BackendUserResponse>('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        email: data.email,
        password: data.password,
        full_name: data.fullName || 'New Learner',
      }),
    });

    return adaptUserToStudentProfile(res);
  }

  async login({ email, password }: { email: string; password?: string }): Promise<StudentProfile> {
    await apiFetch<{ token_type: string; access_token?: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        email,
        password,
      }),
    });

    await activateCookieSession();

    const user = await this.getCurrentUser();
    if (!user) {
      throw new Error('Authentication succeeded but failed to fetch user profile');
    }
    return user;
  }

  async getCurrentUser(): Promise<StudentProfile | null> {
    const res = await apiFetch<BackendUserResponse>('/api/v1/auth/me');
    return adaptUserToStudentProfile(res);
  }

  async logout(): Promise<void> {
    await apiFetch<null>('/api/v1/auth/logout', { method: 'POST' });
    setAuthToken(null);
  }

  async loginAsGuest(caseSlug: string = 'contract_breach_demo'): Promise<{
    user: StudentProfile;
    session: SimulationSession;
  }> {
    const res = await apiFetch<GuestAuthResponse>('/api/v1/auth/guest', {
      method: 'POST',
      body: JSON.stringify({ case_slug: caseSlug }),
    });

    await activateCookieSession();

    const rawUser = res.user || res.guest_user;
    if (!rawUser) {
      throw new Error('No user returned in guest authentication response');
    }
    const user = adaptUserToStudentProfile(rawUser as BackendUserResponse);
    const session: SimulationSession = {
      id: String(res.session_id),
      simulationId: res.case_slug,
      userId: String(rawUser.id),
      isGuestSession: true,
      userRole: 'plaintiff_counsel',
      difficulty: 'beginner',
      status: 'active',
      currentStageIndex: 0,
      transcript: [],
      startedAt: new Date().toISOString(),
    };

    return { user, session };
  }

  async updateProfile(data: Partial<StudentProfile>): Promise<StudentProfile> {
    const res = await apiFetch<BackendUserResponse>('/api/v1/auth/me', {
      method: 'PUT',
      body: JSON.stringify({
        ...(data.fullName !== undefined ? { full_name: data.fullName } : {}),
        ...(data.email !== undefined ? { email: data.email } : {}),
      }),
    });
    return adaptUserToStudentProfile(res);
  }

  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await apiFetch<null>('/api/v1/auth/me/password', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
  }
}

export const httpAuthService = new HttpAuthService();
