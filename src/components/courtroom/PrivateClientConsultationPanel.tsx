'use client';

import { FormEvent, useEffect, useRef, useState } from 'react';
import { Loader2, MessageCircle, Send, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import {
  httpClientConsultationService,
  type ClientConsultationExchange,
} from '@/services/http/client-consultation';

type Props = {
  sessionId: string | null;
  open: boolean;
  available: boolean;
  initialQuestion: { question: string; nonce: number } | null;
  onClose: () => void;
  onIdentity: (clientName: string, contactName: string | null, contactRole: string | null, label: string) => void;
};

export function PrivateClientConsultationPanel({
  sessionId,
  open,
  available,
  initialQuestion,
  onClose,
  onIdentity,
}: Props) {
  const [clientName, setClientName] = useState('Your client');
  const [representative, setRepresentative] = useState<string | null>(null);
  const [representativeRole, setRepresentativeRole] = useState<string | null>(null);
  const [contactLabel, setContactLabel] = useState('');
  const [exchanges, setExchanges] = useState<ClientConsultationExchange[]>([]);
  const [questionDraft, setQuestionDraft] = useState<{ nonce: number; value: string } | null>(null);
  const currentQuestionNonce = initialQuestion?.nonce ?? 0;
  const question = questionDraft?.nonce === currentQuestionNonce
    ? questionDraft.value
    : initialQuestion?.question || '';
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pendingRequest = useRef<{ question: string; id: string } | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    let active = true;
    void httpClientConsultationService.get(sessionId)
      .then((history) => {
        if (!active) return;
        setClientName(history.client_name);
        const contactName = history.client_representative ?? history.eligible_client_witness_name ?? null;
        const contactRole = history.client_representative
          ? history.client_representative_role
          : history.eligible_client_witness_role;
        const label = history.client_representative ? 'Authorized representative' : 'Dossier-listed witness';
        setRepresentative(contactName);
        setRepresentativeRole(contactRole ?? null);
        setContactLabel(label);
        setExchanges(history.exchanges);
        onIdentity(history.client_name, contactName, contactRole ?? null, label);
      })
      .catch((loadError: unknown) => {
        if (active) setError(loadError instanceof Error ? loadError.message : 'Client consultation could not be loaded.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [sessionId, onIdentity]);

  const submitQuestion = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const submitted = question.trim();
    if (!sessionId || !available || !submitted || sending) return;
    setSending(true);
    setError(null);
    if (!pendingRequest.current || pendingRequest.current.question !== submitted) {
      pendingRequest.current = { question: submitted, id: crypto.randomUUID() };
    }
    try {
      const exchange = await httpClientConsultationService.ask(sessionId, submitted, pendingRequest.current.id);
      setExchanges((previous) => previous.some((item) => item.request_id === exchange.request_id)
        ? previous
        : [...previous, exchange]);
      setClientName(exchange.client_name);
      setQuestionDraft({ nonce: currentQuestionNonce, value: '' });
      pendingRequest.current = null;
    } catch (submitError: unknown) {
      setError(submitError instanceof Error ? submitError.message : 'The private client response could not be saved.');
    } finally {
      setSending(false);
    }
  };

  return (
    <section
      className={`fixed bottom-20 right-4 z-[80] flex max-h-[min(72vh,560px)] w-[min(390px,calc(100vw-24px))] flex-col overflow-hidden rounded-xl border border-amber-300/25 bg-slate-950 shadow-2xl shadow-black/50 ${open ? '' : 'hidden'}`}
      aria-label="Private client consultation"
      aria-hidden={!open}
      data-testid="private-client-consultation"
    >
      <header className="flex items-center justify-between gap-3 border-b border-slate-700 px-4 py-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100"><MessageCircle size={15} />Private client consultation</h2>
          <p className="mt-1 text-[11px] text-slate-400">{clientName}{representative ? ` · ${contactLabel}: ${representative}` : ''}{representativeRole ? `, ${representativeRole}` : ''}</p>
        </div>
        <Button type="button" size="sm" variant="ghost" aria-label="Close client consultation" onClick={onClose}><X size={16} /></Button>
      </header>
      <p className="border-b border-slate-800 px-4 py-2 text-[11px] leading-relaxed text-slate-400">
        Private to you and your client. These exchanges are kept outside the public courtroom transcript.
      </p>
      {!available && <p className="px-4 pt-3 text-xs text-amber-200">Consultation is unavailable after the hearing concludes.</p>}
      {error && <p role="alert" className="mx-4 mt-3 rounded border border-red-500/30 bg-red-950/40 p-2 text-xs text-red-200">{error}</p>}
      <div className="min-h-16 flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite" data-testid="private-client-history">
        {loading && <p className="flex items-center gap-2 text-xs text-slate-400"><Loader2 size={13} className="animate-spin" />Restoring private exchanges…</p>}
        {!loading && exchanges.length === 0 && <p className="text-xs leading-relaxed text-slate-400">Ask about known events, disputed facts, business concerns, desired remedies, or settlement instructions stated in the case record.</p>}
        {exchanges.map((exchange) => (
          <article key={exchange.request_id} className="space-y-2">
            <p className="ml-auto max-w-[90%] rounded-lg bg-blue-900/40 p-2.5 text-xs text-slate-100">{exchange.question}</p>
            <p className="max-w-[90%] rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-xs leading-relaxed text-slate-200"><strong className="mb-1 block text-[10px] text-amber-200">{exchange.client_name}</strong>{exchange.answer}</p>
          </article>
        ))}
      </div>
      <form onSubmit={(event) => void submitQuestion(event)} className="space-y-2 border-t border-slate-700 p-3">
        <Textarea
          value={question}
          onChange={(event) => setQuestionDraft({ nonce: currentQuestionNonce, value: event.target.value })}
          rows={2}
          maxLength={1200}
          aria-label="Private question for your client"
          placeholder="Ask your client privately…"
          disabled={!available || loading || sending || !sessionId}
        />
        <Button type="submit" size="sm" disabled={!available || loading || sending || !question.trim() || !sessionId}>
          {sending ? <Loader2 size={14} className="mr-2 animate-spin" /> : <Send size={14} className="mr-2" />}
          Ask client privately
        </Button>
      </form>
    </section>
  );
}
