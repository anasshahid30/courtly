'use client';

import { FormEvent, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { ArrowLeft, ArrowRight, Loader2, MessageCircle, Send, Square, Volume2, VolumeX } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { useAppStore } from '@/lib/store';
import { speechService } from '@/lib/audio';
import { getAuthToken } from '@/services/http';
import { httpClientConsultationService, type ClientConsultationExchange } from '@/services/http/client-consultation';
import { courtroomService, simulationService } from '@/services';
import type { CaseFile, Simulation, SimulationSession } from '@/types';

export default function ClientConsultationPage() {
  const router = useRouter();
  const {
    activeSession,
    activeSimulation,
    activeCaseFile,
    setActiveSession,
    setActiveSimulation,
    setActiveCaseFile,
    startCourtroomSession,
    speechSynthesisEnabled,
    setSpeechSynthesisEnabled,
  } = useAppStore();
  const [session, setSession] = useState<SimulationSession | null>(activeSession);
  const [simulation, setSimulation] = useState<Simulation | null>(activeSimulation);
  const [caseFile, setCaseFile] = useState<CaseFile | null>(activeCaseFile);
  const [clientName, setClientName] = useState('');
  const [exchanges, setExchanges] = useState<ClientConsultationExchange[]>([]);
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pendingRequest = useRef<{ question: string; id: string } | null>(null);

  useEffect(() => () => speechService.cancel(), []);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const id = new URLSearchParams(window.location.search).get('sessionId');
      if (!id || !/^\d+$/.test(id)) {
        setError('A valid Courtly session is required. Return to the dashboard to choose a case.');
        setLoading(false);
        return;
      }
      if (!getAuthToken()) {
        setError('Your session has expired. Sign in or continue as a guest again from the dashboard.');
        setLoading(false);
        return;
      }
      try {
        const restored = await courtroomService.getSession(id);
        if (!restored) throw new Error('This case session is no longer available.');
        const [caseData, simulationData, history] = await Promise.all([
          simulationService.getCaseFile(restored.simulationId, restored.id),
          simulationService.getSimulationById(restored.simulationId),
          httpClientConsultationService.get(id),
        ]);
        if (!caseData || !simulationData) throw new Error('The case preparation file is unavailable.');
        if (cancelled) return;
        setSession(restored);
        setCaseFile(caseData);
        setSimulation(simulationData);
        setClientName(history.client_name);
        setExchanges(history.exchanges);
        setActiveSession(restored);
        setActiveCaseFile(caseData);
        setActiveSimulation(simulationData);
      } catch (loadError) {
        if (!cancelled) setError(loadError instanceof Error ? loadError.message : 'Unable to load this consultation.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => { cancelled = true; };
  }, [setActiveCaseFile, setActiveSession, setActiveSimulation]);

  const submitQuestion = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const submitted = question.trim();
    if (!session || !submitted || sending) return;
    setSending(true);
    setError(null);
    try {
      if (!pendingRequest.current || pendingRequest.current.question !== submitted) {
        pendingRequest.current = { question: submitted, id: crypto.randomUUID() };
      }
      const exchange = await httpClientConsultationService.ask(session.id, submitted, pendingRequest.current.id);
      setExchanges((previous) => previous.some((item) => item.request_id === exchange.request_id)
        ? previous
        : [...previous, exchange]);
      setClientName(exchange.client_name);
      if (speechSynthesisEnabled) speechService.speak(exchange.answer, 'client');
      setQuestion('');
      pendingRequest.current = null;
    } catch (submitError) {
      const message = submitError instanceof Error ? submitError.message : 'Client response could not be generated.';
      setError(message);
      toast.error('The client response was not saved. You can retry your question.');
    } finally {
      setSending(false);
    }
  };

  const proceedToCourtroom = () => {
    if (!session) return;
    startCourtroomSession(session.simulationId, session);
    router.push('/courtroom');
  };

  if (loading) {
    return <main className="mx-auto flex min-h-[60vh] max-w-5xl items-center justify-center p-6"><Loader2 className="mr-2 h-5 w-5 animate-spin" />Loading your case consultation…</main>;
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6 md:p-8">
      <Button variant="ghost" onClick={() => router.push('/dashboard')}><ArrowLeft className="mr-2 h-4 w-4" />Dashboard</Button>
      <header className="space-y-2">
        <p className="text-sm text-muted-foreground">Optional pretrial preparation</p>
        <div className="flex flex-wrap items-center justify-between gap-2"><h1 className="text-2xl font-semibold">Client consultation</h1><div className="flex gap-2"><Button type="button" variant="outline" size="sm" onClick={() => { const next = !speechSynthesisEnabled; setSpeechSynthesisEnabled(next); speechService.setMuted(!next); }} aria-label={speechSynthesisEnabled ? 'Mute client voice playback' : 'Enable client voice playback'}>{speechSynthesisEnabled ? <Volume2 className="mr-2 h-4 w-4" /> : <VolumeX className="mr-2 h-4 w-4" />}{speechSynthesisEnabled ? 'Voice on' : 'Voice off'}</Button><Button type="button" variant="outline" size="sm" onClick={() => speechService.cancel()} aria-label="Stop client voice playback"><Square className="mr-2 h-4 w-4" />Stop voice</Button></div></div>
        <p className="text-muted-foreground">{caseFile?.title || simulation?.title || 'Courtly case'} · {clientName || 'Assigned client representative'}</p>
        <p className="text-sm text-muted-foreground">This conversation is saved separately and is not included in your courtroom transcript or evaluation.</p>
      </header>

      {error && <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive">{error}</div>}

      {caseFile?.preparationGuide?.overview && (
        <section className="rounded-xl border border-border bg-card p-5 space-y-2">
          <h2 className="font-semibold">Case preparation</h2>
          <p className="text-sm leading-relaxed text-muted-foreground">{caseFile.preparationGuide.overview}</p>
          {caseFile.preparationMaterials?.length ? (
            <div className="grid gap-3 pt-2 md:grid-cols-2">
              {caseFile.preparationMaterials.map((material) => (
                <article key={material.title} className="rounded-lg border border-border p-3">
                  <h3 className="text-sm font-medium">{material.title}</h3>
                  <p className="mt-1 text-xs text-primary">{material.sourceStatus}</p>
                  <p className="mt-2 text-sm text-muted-foreground">{material.summary}</p>
                </article>
              ))}
            </div>
          ) : null}
        </section>
      )}

      <section className="rounded-xl border border-border bg-card p-5 space-y-4">
        <h2 className="flex items-center gap-2 font-semibold"><MessageCircle className="h-4 w-4" />Ask the client</h2>
        <div className="max-h-[42vh] space-y-4 overflow-y-auto" aria-live="polite">
          {exchanges.length === 0 && <p className="text-sm text-muted-foreground">Ask about the client&apos;s situation, known records, concerns, or desired outcome. The client will say when the dossier does not establish an answer.</p>}
          {exchanges.map((exchange) => (
            <div key={exchange.request_id} className="space-y-2">
              <div className="ml-auto max-w-[85%] rounded-lg bg-primary/10 p-3 text-sm">{exchange.question}</div>
              <div className="max-w-[85%] rounded-lg border border-border bg-muted/30 p-3 text-sm leading-relaxed">
                <div className="mb-1 flex items-center justify-between gap-2"><p className="text-xs font-medium text-primary">{exchange.client_name}</p><Button type="button" size="sm" variant="ghost" aria-label={`Replay ${exchange.client_name}`} onClick={() => speechService.speak(exchange.answer, 'client')} disabled={!speechSynthesisEnabled || speechService.getStatus() === 'unavailable'}><Volume2 className="h-3.5 w-3.5" /></Button></div>{exchange.answer}
              </div>
            </div>
          ))}
        </div>
        <form className="space-y-3" onSubmit={(event) => void submitQuestion(event)}>
          <Textarea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            maxLength={1200}
            rows={3}
            placeholder="Ask the client a question…"
            disabled={sending || !session}
            aria-label="Question for the client"
          />
          <Button type="submit" disabled={sending || !question.trim() || !session}>
            {sending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}
            Ask client
          </Button>
        </form>
      </section>

      <div className="flex flex-wrap justify-end gap-3">
        <Button variant="outline" onClick={() => router.push('/dashboard')}>Continue case preparation</Button>
        <Button onClick={proceedToCourtroom} disabled={!session}>
          Proceed to courtroom <ArrowRight className="ml-2 h-4 w-4" />
        </Button>
      </div>
    </main>
  );
}
