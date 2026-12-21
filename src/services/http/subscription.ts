import { apiFetch } from './client';
import type { CourtlySubscription, SubscriptionPlansResponse } from '../interfaces';

export class HttpSubscriptionService {
  getPlans(): Promise<SubscriptionPlansResponse> {
    return apiFetch('/api/v1/subscriptions/plans');
  }

  getCurrent(): Promise<CourtlySubscription> {
    return apiFetch('/api/v1/subscriptions/me');
  }

  activateDemo(): Promise<CourtlySubscription> {
    return apiFetch('/api/v1/admin/subscriptions/demo-activation', { method: 'POST' });
  }

  assign(userId: number, tier: 'free' | 'pro', activeDays = 30): Promise<CourtlySubscription> {
    return apiFetch(`/api/v1/admin/users/${userId}/subscription`, {
      method: 'PUT',
      body: JSON.stringify({ tier, active_days: activeDays }),
    });
  }
}

export const httpSubscriptionService = new HttpSubscriptionService();
