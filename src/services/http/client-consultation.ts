import { apiFetch } from './client';

export interface ClientConsultationExchange {
  exchange_no: number;
  request_id: string;
  client_name: string;
  question: string;
  answer: string;
  created_at: string;
}

export interface ClientConsultationHistory {
  session_id: number;
  client_name: string;
  client_representative: string | null;
  client_representative_role: string | null;
  eligible_client_witness_name: string | null;
  eligible_client_witness_role: string | null;
  exchanges: ClientConsultationExchange[];
}

export const httpClientConsultationService = {
  get(sessionId: string): Promise<ClientConsultationHistory> {
    return apiFetch<ClientConsultationHistory>(`/api/v1/sessions/${sessionId}/client-consultation`);
  },
  ask(sessionId: string, question: string, requestId: string): Promise<ClientConsultationExchange> {
    return apiFetch<ClientConsultationExchange>(`/api/v1/sessions/${sessionId}/client-consultation`, {
      method: 'POST',
      body: JSON.stringify({ question, request_id: requestId }),
    });
  },
};
