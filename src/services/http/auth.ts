// ============================================================
// COURTLY — HTTP Authentication Service
// ============================================================

import { apiFetch, setAuthToken } from './client';
import { adaptUserToStudentProfile, type BackendUserResponse } from './adapters';
import type { AuthService, GuestAuthResponse } from '../interfaces';
import type { SimulationSession, StudentProfile } from '@/types';

interface LoginResponse {
  access_token: string;
  token_type: string;
}

export type { GuestAuthResponse };

export class HttpAuthService implements AuthService {
  async createGuestSession(caseSlug: string = 'contract_breach_demo'): Promise<GuestAuthResponse> {
    const res = await apiFetch<GuestAuthResponse>('/api/v1/auth/guest', {
      method: 'POST',
      body: JSON.stringify({ case_slug: caseSlug }),
    });

    if (res?.access_token) {
      setAuthToken(res.access_token);
    }

    return res;
  }

  async register(data: Partial<StudentProfile> & { password?: string }): Promise<StudentProfile> {
    const res = await apiFetch<BackendUserResponse>('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        email: data.email,
        password: data.password || 'CourtlySecure123!',
        full_name: data.fullName || 'New Learner',
      }),
    });

    return adaptUserToStudentProfile(res);
  }

  async login({ email, password }: { email: string; password?: string }): Promise<StudentProfile> {
    const res = await apiFetch<LoginResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        email,
        password: password || 'CourtlySecure123!',
      }),
    });

    setAuthToken(res.access_token);

    const user = await this.getCurrentUser();
    if (!user) {
      throw new Error('Authentication succeeded but failed to fetch user profile');
    }
    return user;
  }

  async getCurrentUser(): Promise<StudentProfile | null> {
    try {
      const res = await apiFetch<BackendUserResponse>('/api/v1/auth/me');
      return adaptUserToStudentProfile(res);
    } catch {
      return null;
    }
  }

  async logout(): Promise<void> {
    setAuthToken(null);
  }

  async loginAsGuest(): Promise<{
    user: StudentProfile;
    session: SimulationSession;
    accessToken: string;
  }> {
    const res = await apiFetch<GuestAuthResponse>('/api/v1/auth/guest', {
      method: 'POST',
      body: JSON.stringify({ case_slug: 'contract_breach_demo' }),
    });

    setAuthToken(res.access_token);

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

    return { user, session, accessToken: res.access_token };
  }

  async updateProfile(data: Partial<StudentProfile>): Promise<StudentProfile> {
    const current = await this.getCurrentUser();
    if (!current) {
      throw new Error('No authenticated user');
    }
    return { ...current, ...data };
  }
}

export const httpAuthService = new HttpAuthService();
