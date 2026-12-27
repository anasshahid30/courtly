// ============================================================
// COURTLY — HTTP Contact Service
// Public contact-form submission against the real backend endpoint.
// ============================================================

import { apiFetch } from './client';

export type ContactSubject =
  | 'general_enquiry'
  | 'technical_support'
  | 'subscription_enquiry'
  | 'academic_institutional'
  | 'feedback'
  | 'other';

export interface ContactSubmission {
  name: string;
  email: string;
  subject: ContactSubject;
  message: string;
}

export interface ContactSubmitResponse {
  status: string;
  id: number;
}

/**
 * Submits a contact message to the backend. Resolves only on a successful
 * (2xx) persisted insertion; throws ApiRequestError otherwise so the caller
 * can surface a genuine error instead of a fake success.
 */
export async function submitContactMessage(
  data: ContactSubmission,
): Promise<ContactSubmitResponse> {
  return apiFetch<ContactSubmitResponse>('/api/v1/contact', {
    method: 'POST',
    body: JSON.stringify(data),
    timeoutMs: 20_000,
  });
}
