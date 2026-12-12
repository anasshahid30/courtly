// ============================================================
// COURTLY — HTTP Legal Research (RAG) Service
// ============================================================

import { apiFetch, getAuthToken } from './client';
import type { ResearchService } from '../interfaces';
import type {
  LegalCitation,
  LegalDocument,
  ResearchMessage,
  ResearchSession,
} from '@/types';

export interface BackendRAGDocumentItem {
  document_id: string;
  title: string;
  domain: string;
  jurisdiction: string;
  document_type: string;
  issuing_authority: string;
  verification_status: string;
  source_url?: string;
  source_type: string;
  authority_level: string;
  is_synthetic: boolean;
  document_hash: string;
  ingestion_ts: string;
  chunk_count: number;
}

export interface BackendRAGRetrievalResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  passage: string;
  section: string | null;
  page_number: number | null;
  jurisdiction: string;
  document_type: string;
  issuing_authority: string;
  source_url: string;
  verification_status: string;
  ingestion_permission: string;
  domain: string;
  source_type: string;
  authority_level: string;
  is_synthetic: boolean;
  synthetic_disclaimer: string;
  similarity_score: number;
  source_reference: string;
}

export interface BackendRAGRetrievalResponse {
  query: string;
  results: BackendRAGRetrievalResult[];
  total_retrieved: number;
  rag_available: boolean;
  unavailable_reason: string | null;
  rag_mode: string;
  is_mock: boolean;
}

export interface BackendRAGStatus {
  rag_enabled: boolean;
  rag_available: boolean;
  rag_mode: string;
  is_mock: boolean;
  unavailable_reason: string | null;
  embedding_provider: string;
  embedding_model: string;
  embedding_dimension: number;
  hybrid_enabled: boolean;
  document_count: number;
  chunk_count: number;
  index_compatible: boolean;
  index_provider?: string | null;
  index_model?: string | null;
  index_dimension?: number | null;
  index_identity?: string | null;
}

function adaptRAGDocToLegalDocument(doc: BackendRAGDocumentItem): LegalDocument {
  const isSynthetic = Boolean(doc.is_synthetic);
  const documentType = doc.document_type || (isSynthetic ? 'synthetic_educational' : 'unknown');
  const normalizedType = documentType.toLowerCase();
  const sourceType: LegalDocument['sourceType'] = normalizedType.includes('legislation') || normalizedType === 'statute'
    ? 'statute'
    : normalizedType.includes('judgment') || normalizedType.includes('case_law')
      ? 'judicial_decision'
      : normalizedType.includes('regulation')
        ? 'regulation'
        : isSynthetic
          ? 'practice_material'
          : 'commentary';
  const verified = doc.verification_status === 'VERIFIED';
  return {
    id: doc.document_id,
    title: doc.title,
    sourceType,
    documentType,
    jurisdiction: isSynthetic ? 'Synthetic Educational' : doc.jurisdiction,
    issuingAuthority: doc.issuing_authority || undefined,
    legalDomain: doc.domain.replace(/_/g, ' '),
    verificationStatus: isSynthetic ? 'unverified' : verified ? 'verified' : 'pending_review',
    legalStatus: isSynthetic ? 'educational_commentary' : 'unverified',
    lifecycle: 'indexed',
    tags: [doc.domain, doc.source_type, doc.authority_level],
    summary: isSynthetic
      ? `SYNTHETIC EDUCATIONAL MATERIAL — NOT AN ACTUAL LEGAL AUTHORITY. Indexed chunks: ${doc.chunk_count}.`
      : `${verified ? 'Verified' : 'UNVERIFIED'} ${documentType} source. ${doc.issuing_authority || 'Issuing authority unknown.'} Indexed chunks: ${doc.chunk_count}.`,
    citation: isSynthetic
      ? `[Educational Note] ${doc.title} (${doc.document_id})`
      : doc.title,
  };
}

function adaptRAGResultToCitation(r: BackendRAGRetrievalResult): LegalCitation {
  return {
    id: r.chunk_id,
    title: r.section ? `${r.document_title} — ${r.section}` : r.document_title,
    sourceName: r.is_synthetic ? 'Synthetic Educational Corpus' : r.source_type,
    jurisdiction: r.is_synthetic ? 'Synthetic Educational' : r.jurisdiction,
    citationString: r.source_reference,
    relevanceScore: r.similarity_score,
    summaryText: r.passage,
    url: r.source_url || undefined,
    verificationStatus: r.is_synthetic
      ? 'unverified'
      : r.verification_status === 'VERIFIED'
        ? 'verified'
        : 'pending_review',
  };
}

export class HttpResearchService implements ResearchService {
  async getStatus(): Promise<BackendRAGStatus> {
    return apiFetch<BackendRAGStatus>('/api/v1/rag/status');
  }

  async searchRAG(
    query: string,
    filters?: { domain?: string; jurisdiction?: string; top_k?: number }
  ): Promise<BackendRAGRetrievalResponse> {
    return apiFetch<BackendRAGRetrievalResponse>('/api/v1/rag/search', {
      method: 'POST',
      body: JSON.stringify({
        query,
        domain: filters?.domain || undefined,
        jurisdiction: filters?.jurisdiction || undefined,
        top_k: filters?.top_k || 5,
      }),
    });
  }

  async getDocuments(domain?: string, query?: string): Promise<LegalDocument[]> {
    if (!getAuthToken()) return [];
    const qs = domain && domain !== 'all' ? `?domain=${encodeURIComponent(domain)}` : '';
    const docs = await apiFetch<BackendRAGDocumentItem[]>(`/api/v1/rag/documents${qs}`);
    let mapped = docs.map(adaptRAGDocToLegalDocument);
    if (query && query.trim()) {
      const q = query.trim().toLowerCase();
      mapped = mapped.filter(
        (d) =>
          d.title.toLowerCase().includes(q) ||
          d.legalDomain.toLowerCase().includes(q) ||
          (d.summary || '').toLowerCase().includes(q)
      );
    }
    return mapped;
  }

  async getDocumentById(id: string): Promise<LegalDocument | null> {
    const docs = await this.getDocuments();
    return docs.find((d) => d.id === id) || null;
  }

  async searchLegalSources(query: string, domain?: string): Promise<LegalCitation[]> {
    const res = await this.searchRAG(query, { domain });
    return res.results.map(adaptRAGResultToCitation);
  }

  async queryAssistant(_sessionId: string, prompt: string): Promise<ResearchMessage> {
    const res = await this.searchRAG(prompt);
    const citations = res.results.map(adaptRAGResultToCitation);

    if (!res.rag_available) {
      return {
        id: `msg-${Date.now()}`,
        role: 'assistant',
        content: res.unavailable_reason || 'Legal RAG retrieval is currently unavailable.',
        timestamp: new Date().toISOString(),
        citations: [],
      };
    }

    if (res.results.length === 0) {
      return {
        id: `msg-${Date.now()}`,
        role: 'assistant',
        content:
          'No sufficiently relevant passages were found in the indexed educational corpus for this query. Try broadening your contract or evidence terms.',
        timestamp: new Date().toISOString(),
        citations: [],
      };
    }

    const summaryLines = res.results.map(
      (r, idx) =>
        `[${idx + 1}] ${r.source_reference} (Score: ${(r.similarity_score * 100).toFixed(0)}%)\n${r.passage}`
    );

    return {
      id: `msg-${Date.now()}`,
      role: 'assistant',
      content:
        (res.results.every((result) => result.is_synthetic)
          ? 'Retrieved synthetic educational material; it is not legal authority.\n\n'
          : res.results.some((result) => result.jurisdiction.toLowerCase() !== 'pakistan')
            ? 'Retrieved material includes foreign or non-Pakistani sources. Do not treat those as Pakistani law.\n\n'
            : res.results.some((result) => result.verification_status !== 'VERIFIED')
              ? 'Retrieved material includes unverified sources; it does not establish a legal rule.\n\n'
              : 'Retrieved verified source passages. These are references, not legal advice.\n\n') +
        summaryLines.join('\n\n'),
      timestamp: new Date().toISOString(),
      citations,
    };
  }

  async getResearchSessions(): Promise<ResearchSession[]> {
    return [];
  }
}

export const httpResearchService = new HttpResearchService();
