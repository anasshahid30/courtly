'use client';

import React, { useEffect, useMemo, useState } from 'react';
import { useAppStore } from '@/lib/store';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { FileText, Users, Search, Bookmark, Download, Printer, NotebookPen, Check } from 'lucide-react';
import { apiFetchBlob } from '@/services/http/client';

export function CaseFileModal() {
  const {
    isCaseFileModalOpen, closeCaseFileModal, activeCaseFile, activeSimulation,
    activeSession, guestSession, admittedEvidenceIds,
  } = useAppStore();
  const [activeTab, setActiveTab] = useState('overview');
  const [documentSearch, setDocumentSearch] = useState('');
  const [selectedDocumentId, setSelectedDocumentId] = useState('');
  const [bookmarkedDocumentIds, setBookmarkedDocumentIds] = useState<string[]>([]);
  const [documentNotes, setDocumentNotes] = useState<Record<string, string>>({});
  const [loadedCaseId, setLoadedCaseId] = useState('');
  const [downloadError, setDownloadError] = useState('');
  const [downloading, setDownloading] = useState(false);

  const caseKey = activeCaseFile?.id || activeSimulation?.id || 'case';
  const selectedDocument = activeCaseFile?.evidence.find((doc) => doc.id === selectedDocumentId) || activeCaseFile?.evidence[0];
  const filteredDocuments = useMemo(() => {
    const query = documentSearch.trim().toLocaleLowerCase();
    if (!activeCaseFile) return [];
    return activeCaseFile.evidence.filter((doc) => !query || [doc.title, doc.description, doc.content, doc.id, doc.type]
      .some((value) => value?.toLocaleLowerCase().includes(query)));
  }, [activeCaseFile, documentSearch]);

  useEffect(() => {
    if (!activeCaseFile || typeof window === 'undefined') return;
    let cancelled = false;
    const caseFile = activeCaseFile;
    const timer = window.setTimeout(() => {
      if (cancelled) return;
      const key = `courtly:case-study:${caseFile.id}`;
      const parse = <T,>(name: string, fallback: T): T => {
        try {
          const value = window.localStorage.getItem(`${key}:${name}`);
          return value ? JSON.parse(value) as T : fallback;
        } catch {
          return fallback;
        }
      };
      const bookmarks = parse<string[]>('bookmarks', []);
      const notes = parse<Record<string, string>>('notes', {});
      const savedDocument = window.localStorage.getItem(`${key}:last-document`);
      setBookmarkedDocumentIds(bookmarks);
      setDocumentNotes(notes);
      setSelectedDocumentId(
        caseFile.evidence.some((doc) => doc.id === savedDocument)
          ? savedDocument || ''
          : caseFile.evidence[0]?.id || '',
      );
      setDocumentSearch('');
      setDownloadError('');
      setLoadedCaseId(caseFile.id);
    }, 0);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [activeCaseFile]);

  useEffect(() => {
    if (typeof window === 'undefined' || !activeCaseFile || loadedCaseId !== activeCaseFile.id) return;
    const key = `courtly:case-study:${activeCaseFile.id}`;
    window.localStorage.setItem(`${key}:bookmarks`, JSON.stringify(bookmarkedDocumentIds));
    window.localStorage.setItem(`${key}:notes`, JSON.stringify(documentNotes));
    if (selectedDocumentId) window.localStorage.setItem(`${key}:last-document`, selectedDocumentId);
  }, [activeCaseFile, bookmarkedDocumentIds, documentNotes, selectedDocumentId, loadedCaseId]);

  const downloadPdf = async (path: string, filename: string) => {
    if (downloading) return;
    setDownloading(true);
    setDownloadError('');
    try {
      const blob = await apiFetchBlob(path);
      const url = URL.createObjectURL(blob);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : 'The PDF could not be downloaded.');
    } finally {
      setDownloading(false);
    }
  };

  const printSelectedDocument = () => {
    if (!selectedDocument) return;
    const printWindow = window.open('', '_blank');
    if (!printWindow) {
      setDownloadError('Allow pop-ups to print this document.');
      return;
    }
    // Build the print document with DOM APIs and textContent only. No HTML
    // string is written or parsed, so untrusted document text can never inject
    // markup or script — eliminating the XSS sink entirely (no document.write,
    // no innerHTML, no inline <script>).
    const doc = printWindow.document;
    doc.title = selectedDocument.title;

    const style = doc.createElement('style');
    style.textContent =
      'body{font:15px/1.6 Georgia,serif;color:#17232b;max-width:760px;margin:48px auto;padding:0 28px}' +
      'header{font:11px Arial,sans-serif;letter-spacing:.1em;color:#31575d;border-bottom:2px solid #b28b45;padding-bottom:12px;margin-bottom:30px}' +
      'h1{font-size:26px}pre{white-space:pre-wrap;font:14px/1.65 Arial,sans-serif}small{color:#59656b}';
    doc.head.appendChild(style);

    const header = doc.createElement('header');
    header.textContent = 'COURTLY · FICTIONAL EDUCATIONAL MATERIAL';
    const heading = doc.createElement('h1');
    heading.textContent = selectedDocument.title;
    const meta = doc.createElement('small');
    meta.textContent = `${selectedDocument.id} · ${selectedDocument.date || 'Date not supplied'}`;
    const description = doc.createElement('p');
    description.textContent = selectedDocument.description;
    const bodyContent = doc.createElement('pre');
    // textContent preserves newlines; the <pre> + white-space:pre-wrap renders them.
    bodyContent.textContent = selectedDocument.content || selectedDocument.description;

    doc.body.append(header, heading, meta, description, bodyContent);

    // Trigger printing once the new window has rendered. No inline script is
    // injected into the printed document.
    printWindow.focus();
    window.setTimeout(() => {
      try {
        printWindow.print();
      } catch {
        /* The user can still print manually from the opened window. */
      }
    }, 250);
  };

  if (!activeCaseFile) return null;

  const claimantParty = activeCaseFile.parties.find((p) => {
    const r = p.role.toLowerCase();
    return r === 'plaintiff' || r === 'claimant';
  });
  const defendantParty = activeCaseFile.parties.find((p) => p.role.toLowerCase() === 'defendant');

  return (
    <Dialog open={isCaseFileModalOpen} onOpenChange={(open) => !open && closeCaseFileModal()}>
      <DialogContent className="w-[calc(100vw-1rem)] sm:max-w-[760px] max-h-[85dvh] flex flex-col p-4 sm:p-6 border-border">
        <DialogHeader className="space-y-1 pb-3 border-b border-border">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              {activeCaseFile.caseNumber && (
                <Badge variant="outline" className="font-mono text-xs">
                  {activeCaseFile.caseNumber}
                </Badge>
              )}
              {(activeCaseFile.court || activeCaseFile.proceedingType) && (
                <Badge variant="secondary" className="text-xs">
                  {activeCaseFile.court || activeCaseFile.proceedingType}
                </Badge>
              )}
              {activeCaseFile.isFictional && <Badge variant="outline" className="text-xs">Fictional educational case</Badge>}
            </div>
            <span className="text-xs text-muted-foreground">{activeCaseFile.jurisdiction}</span>
          </div>
          <DialogTitle className="text-xl font-serif font-bold pt-1 text-foreground">
            {activeCaseFile.title}
          </DialogTitle>
          {activeCaseFile.proceduralHistory && (
            <DialogDescription className="text-xs text-muted-foreground">
              {activeCaseFile.proceduralHistory}
            </DialogDescription>
          )}
        </DialogHeader>

        <Tabs value={activeTab} onValueChange={setActiveTab} className="flex-1 flex flex-col overflow-hidden">
          <TabsList className="grid grid-cols-3 sm:grid-cols-7 w-full h-auto min-h-9 bg-muted/60 p-1 my-2">
            <TabsTrigger value="overview" className="text-xs">Overview</TabsTrigger>
            <TabsTrigger value="dossier" className="text-xs">Dossier</TabsTrigger>
            <TabsTrigger value="facts" className="text-xs">Facts & Claims</TabsTrigger>
            <TabsTrigger value="witnesses" className="text-xs">Witnesses</TabsTrigger>
            <TabsTrigger value="documents" className="text-xs">Documents</TabsTrigger>
            <TabsTrigger value="preparation" className="text-xs">Preparation</TabsTrigger>
            <TabsTrigger value="provisions" className="text-xs">Statutes & Law</TabsTrigger>
          </TabsList>

          <div className="flex-1 overflow-y-auto py-2 pr-1 space-y-4 text-sm">
            {/* Tab: Overview */}
            <TabsContent value="overview" className="space-y-4 m-0">
              <div className="p-3.5 rounded-lg bg-muted/30 border border-border space-y-2">
                <span className="font-semibold text-foreground uppercase tracking-wider text-[10px]">
                  Case Summary & Nature of Proceedings
                </span>
                <p className="text-muted-foreground leading-relaxed">
                  {activeCaseFile.summary}
                </p>
              </div>
              {!!activeCaseFile.learningObjectives?.length && (
                <div className="p-3 rounded-lg border border-border bg-card space-y-2">
                  <span className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Learning objectives</span>
                  <ul className="list-disc pl-5 space-y-1 text-[11px] text-muted-foreground">
                    {activeCaseFile.learningObjectives.map((objective) => <li key={objective}>{objective}</li>)}
                  </ul>
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="p-3 rounded-lg border border-border bg-card space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-foreground">Claimant / Plaintiff</span>
                    <Badge variant="outline" className="text-[10px]">Claimant</Badge>
                  </div>
                  <div className="text-sm font-medium text-foreground">
                    {claimantParty?.name || 'Not specified'}
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    {claimantParty?.description}
                  </p>
                  {claimantParty?.counsel && (
                    <div className="text-[11px] text-primary pt-1 font-medium">
                      Represented by: {claimantParty.counsel}
                    </div>
                  )}
                </div>

                <div className="p-3 rounded-lg border border-border bg-card space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-foreground">Defendant</span>
                    <Badge variant="outline" className="text-[10px]">Defendant</Badge>
                  </div>
                  <div className="text-sm font-medium text-foreground">
                    {defendantParty?.name || 'Not specified'}
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    {defendantParty?.description}
                  </p>
                  {defendantParty?.counsel && (
                    <div className="text-[11px] text-primary pt-1 font-medium">
                      Represented by: {defendantParty.counsel}
                    </div>
                  )}
                </div>
              </div>
            </TabsContent>

            <TabsContent value="dossier" className="space-y-3 m-0">
              <section className="p-4 rounded-lg border border-border bg-card space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="font-serif text-lg font-semibold text-foreground">Detailed case dossier</h3>
                    <p className="text-xs text-muted-foreground">Fictional educational case material · {activeCaseFile.caseNumber || activeCaseFile.id}</p>
                  </div>
                  <Button variant="outline" size="sm" className="gap-2 shrink-0" disabled={downloading}
                    onClick={() => downloadPdf(`/api/v1/simulations/${encodeURIComponent(caseKey)}/bundle.pdf${(activeSession?.id || guestSession?.id) ? `?session_id=${encodeURIComponent(activeSession?.id || guestSession?.id || '')}` : ''}`, `COURTLY_LEVEL_${activeCaseFile.levelNumber || activeSimulation?.targetLevel || ''}_CASE_BUNDLE.pdf`)}>
                    <Download className="w-3.5 h-3.5" />{downloading ? 'Preparing…' : 'Download bundle PDF'}
                  </Button>
                </div>
                <p className="text-muted-foreground leading-relaxed">{activeCaseFile.summary}</p>
                {activeCaseFile.mainNarrative ? (
                  <div className="border-t border-border pt-4 text-sm leading-7 text-foreground whitespace-pre-wrap">{activeCaseFile.mainNarrative}</div>
                ) : (
                  <p className="text-xs text-muted-foreground">The case dossier is presented through the overview, chronology, evidence, witness, and preparation sections.</p>
                )}
              </section>
            </TabsContent>

            {/* Tab: Facts */}
            <TabsContent value="facts" className="space-y-3 m-0">
              {!!activeCaseFile.timeline?.length && (
                <section className="space-y-2">
                  <span className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Chronology</span>
                  {activeCaseFile.timeline.map((event) => (
                    <div key={event.id} className="p-2.5 rounded-lg border border-border/80 bg-muted/20">
                      <p className="text-[11px]"><strong className="font-mono">{event.date}</strong> · {event.title}</p>
                      {event.description && <p className="mt-1 text-[10px] text-muted-foreground">{event.description}</p>}
                    </div>
                  ))}
                </section>
              )}
              <div className="space-y-2">
                <span className="font-semibold text-foreground uppercase tracking-wider text-[10px]">
                  Chronological Statement of Facts
                </span>
                <div className="space-y-2">
                  {activeCaseFile.facts.map((fact) => (
                    <div key={fact.id} className="p-2.5 rounded-lg border border-border/80 bg-muted/20 space-y-1">
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="font-semibold text-foreground font-mono">{fact.date}</span>
                        <Badge variant={fact.isDisputed ? 'destructive' : 'secondary'} className="text-[9px]">
                          {fact.isDisputed ? 'Disputed Fact' : 'Agreed Fact'}
                        </Badge>
                      </div>
                      <p className="text-muted-foreground text-[11px] leading-relaxed">
                        {fact.description}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </TabsContent>

            <TabsContent value="documents" className="space-y-3 m-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="relative flex-1 min-w-[190px]">
                  <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                  <input value={documentSearch} onChange={(event) => setDocumentSearch(event.target.value)} placeholder="Search documents and contents"
                    className="w-full h-9 pl-9 pr-3 rounded-md border border-border bg-background text-xs outline-none focus:ring-2 focus:ring-primary/30" />
                </label>
                <Button variant="outline" size="sm" className="gap-2" disabled={downloading}
                  onClick={() => downloadPdf(`/api/v1/simulations/${encodeURIComponent(caseKey)}/bundle.pdf${(activeSession?.id || guestSession?.id) ? `?session_id=${encodeURIComponent(activeSession?.id || guestSession?.id || '')}` : ''}`, `COURTLY_LEVEL_${activeCaseFile.levelNumber || activeSimulation?.targetLevel || ''}_CASE_BUNDLE.pdf`)}>
                  <Download className="w-3.5 h-3.5" />Complete PDF
                </Button>
              </div>
              {downloadError && <div role="alert" className="text-xs text-destructive">{downloadError}</div>}
              <div className="grid grid-cols-1 md:grid-cols-[230px_minmax(0,1fr)] gap-3 min-h-[360px]">
                <nav aria-label="Case document table of contents" className="rounded-lg border border-border bg-muted/20 p-2 max-h-[58vh] overflow-y-auto space-y-1">
                  {filteredDocuments.map((document) => (
                    <button key={document.id} type="button" onClick={() => setSelectedDocumentId(document.id)}
                      className={`w-full text-left rounded-md px-2.5 py-2 text-xs ${selectedDocument?.id === document.id ? 'bg-primary/10 text-primary border border-primary/20' : 'hover:bg-muted/60 text-foreground'}`}>
                      <span className="flex items-start gap-2"><FileText className="w-3.5 h-3.5 mt-0.5 shrink-0" /><span className="min-w-0"><strong className="block font-medium">{document.title}</strong><span className="block text-[10px] text-muted-foreground mt-0.5">{document.id} · {document.date || 'Undated'}</span></span></span>
                      {bookmarkedDocumentIds.includes(document.id) && <span className="ml-5 mt-1 inline-flex items-center gap-1 text-[10px] text-primary"><Bookmark className="w-3 h-3 fill-current" />Saved</span>}
                    </button>
                  ))}
                  {!filteredDocuments.length && <p className="p-3 text-xs text-muted-foreground">No documents match this search.</p>}
                </nav>
                <section className="rounded-lg border border-border bg-card p-3 sm:p-4 min-w-0 space-y-3">
                  {selectedDocument ? <>
                    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
                      <div className="min-w-0"><Badge variant="outline" className="font-mono text-[10px]">{selectedDocument.id}</Badge><h3 className="font-serif text-lg font-semibold mt-2">{selectedDocument.title}</h3><p className="text-[11px] text-muted-foreground">{selectedDocument.type || 'Case document'}{selectedDocument.date ? ` · ${selectedDocument.date}` : ''}</p></div>
                      <div className="flex flex-wrap gap-1.5">
                        <Button variant="outline" size="sm" className="h-8 gap-1.5 text-[11px]" onClick={() => setBookmarkedDocumentIds((ids) => ids.includes(selectedDocument.id) ? ids.filter((id) => id !== selectedDocument.id) : [...ids, selectedDocument.id])}>
                          <Bookmark className={`w-3.5 h-3.5 ${bookmarkedDocumentIds.includes(selectedDocument.id) ? 'fill-current text-primary' : ''}`} />{bookmarkedDocumentIds.includes(selectedDocument.id) ? 'Saved' : 'Bookmark'}
                        </Button>
                        <Button variant="outline" size="sm" className="h-8 gap-1.5 text-[11px]" disabled={downloading} onClick={() => downloadPdf(`/api/v1/simulations/${encodeURIComponent(caseKey)}/documents/${encodeURIComponent(selectedDocument.id)}/pdf${(activeSession?.id || guestSession?.id) ? `?session_id=${encodeURIComponent(activeSession?.id || guestSession?.id || '')}` : ''}`, `${selectedDocument.id}-${selectedDocument.title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.pdf`)}>
                          <Download className="w-3.5 h-3.5" />PDF
                        </Button>
                        <Button variant="outline" size="sm" className="h-8 gap-1.5 text-[11px]" onClick={printSelectedDocument}><Printer className="w-3.5 h-3.5" />Print</Button>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 text-[10px] text-muted-foreground"><Check className="w-3 h-3 text-emerald-600" />Available in the student case file{admittedEvidenceIds.includes(selectedDocument.id) ? ' · Presented in this hearing' : ' · Not yet presented in this hearing'}</div>
                    <p className="text-xs text-muted-foreground leading-relaxed">{selectedDocument.description}</p>
                    <div className="max-h-[38vh] overflow-y-auto rounded-md border border-border bg-muted/10 p-3 sm:p-4 font-mono text-[11px] leading-6 whitespace-pre-wrap text-foreground">{selectedDocument.content || 'Full document text is not supplied for this exhibit.'}</div>
                    <label className="block space-y-1.5"><span className="flex items-center gap-1.5 text-[11px] font-semibold"><NotebookPen className="w-3.5 h-3.5" />My private notes on this document</span><textarea value={documentNotes[selectedDocument.id] || ''} onChange={(event) => setDocumentNotes((notes) => ({ ...notes, [selectedDocument.id]: event.target.value }))} rows={3} placeholder="Record questions, evidence links, or your own analysis…" className="w-full resize-y rounded-md border border-border bg-background p-2.5 text-xs leading-relaxed outline-none focus:ring-2 focus:ring-primary/30" /></label>
                    {downloadError && <div role="alert" className="text-xs text-destructive">{downloadError}</div>}
                  </> : <p className="text-xs text-muted-foreground">No documents are available in this case file.</p>}
                </section>
              </div>
            </TabsContent>

            {/* Tab: Witnesses */}
            <TabsContent value="witnesses" className="space-y-3 m-0">
              <div className="grid grid-cols-1 gap-3">
                {activeCaseFile.witnesses.map((witness) => (
                  <div key={witness.id} className="p-3.5 rounded-lg border border-border bg-card space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <Users className="w-4 h-4 text-primary" />
                        <span className="font-semibold text-foreground">{witness.name}</span>
                      </div>
                      <Badge variant="outline" className="text-[10px] capitalize">
                        {witness.party ? `Called by ${witness.party} (${witness.role})` : witness.role}
                      </Badge>
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {witness.credibilityRating && (
                        <><strong>Credibility Assessment:</strong> {witness.credibilityRating} • </>
                      )}
                      {witness.background}
                    </div>
                    <div className="p-2.5 rounded bg-muted/30 border border-border/50 text-[11px] text-muted-foreground italic">
                      &ldquo;{witness.statementSummary}&rdquo;
                    </div>
                  </div>
                ))}
              </div>
            </TabsContent>

            {/* Tab: Student case preparation */}
            <TabsContent value="preparation" className="space-y-4 m-0">
              {activeCaseFile.preparationGuide?.overview && (
                <section className="p-3 rounded-lg border border-border bg-muted/20 space-y-2">
                  <h3 className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Case overview</h3>
                  <p className="text-muted-foreground leading-relaxed">{activeCaseFile.preparationGuide.overview}</p>
                </section>
              )}
              {activeCaseFile.preparationGuide?.canonicalConditionFacts && (
                <section className="p-3 rounded-lg border border-border bg-card space-y-2">
                  <h3 className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Condition facts to keep distinct</h3>
                  {Object.entries(activeCaseFile.preparationGuide.canonicalConditionFacts).map(([label, detail]) => (
                    <p key={label} className="text-muted-foreground leading-relaxed">
                      <strong className="capitalize text-foreground">{label.replaceAll('_', ' ')}: </strong>{detail}
                    </p>
                  ))}
                </section>
              )}
              {!!activeCaseFile.learningObjectives?.length && (
                <section className="p-3 rounded-lg border border-border bg-card space-y-2">
                  <h3 className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Learning objectives</h3>
                  <ul className="list-disc pl-5 space-y-1.5 text-muted-foreground">
                    {activeCaseFile.learningObjectives.map((objective) => <li key={objective}>{objective}</li>)}
                  </ul>
                </section>
              )}
              <section className="space-y-2">
                <h3 className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Case file materials</h3>
                {(activeCaseFile.preparationMaterials || []).map((material) => (
                  <article key={material.title} className="p-3 rounded-lg border border-border bg-card space-y-1.5">
                    <h4 className="font-semibold text-foreground">{material.title}</h4>
                    <p className="text-[10px] text-primary">{material.sourceStatus}</p>
                    <p className="text-muted-foreground leading-relaxed">{material.summary}</p>
                  </article>
                ))}
              </section>
              {activeCaseFile.preparationGuide?.preparationQuestions && (
                <section className="p-3 rounded-lg border border-border bg-muted/20 space-y-2">
                  <h3 className="font-semibold text-foreground uppercase tracking-wider text-[10px]">Student preparation guide</h3>
                  {activeCaseFile.preparationGuide.documentScopeNote && (
                    <p className="text-muted-foreground leading-relaxed">{activeCaseFile.preparationGuide.documentScopeNote}</p>
                  )}
                  <ol className="list-decimal pl-5 space-y-1.5 text-muted-foreground">
                    {activeCaseFile.preparationGuide.preparationQuestions.map((question) => (
                      <li key={question}>{question}</li>
                    ))}
                  </ol>
                </section>
              )}
              {!activeCaseFile.preparationMaterials?.length && !activeCaseFile.preparationGuide && (
                <p className="text-muted-foreground italic">No preparation materials are available in this dossier.</p>
              )}
            </TabsContent>

            {/* Tab: Statutes & Law */}
            <TabsContent value="provisions" className="space-y-3 m-0">
              <div className="space-y-2.5">
                {(activeCaseFile.provisions || activeCaseFile.applicableLaw || []).length > 0 ? (
                  (activeCaseFile.provisions || activeCaseFile.applicableLaw || []).map((prov) => (
                    <div key={prov.id} className="p-3 rounded-lg border border-border bg-card space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-primary">{prov.statuteName || prov.title} — {prov.sectionNumber || prov.section || 'General'}</span>
                        <Badge variant="secondary" className="text-[10px]">{prov.category || 'Statute'}</Badge>
                      </div>
                      <div className="font-mono text-[11px] p-2 rounded bg-muted/30 border border-border/40 text-foreground">
                        {prov.verbatimText || prov.text}
                      </div>
                      <p className="text-[11px] text-muted-foreground leading-relaxed">
                        <strong>Application:</strong> {prov.relevance || 'Applicable commercial precedent.'}
                      </p>
                    </div>
                  ))
                ) : activeCaseFile.legalIssues && activeCaseFile.legalIssues.length > 0 ? (
                  <div className="space-y-2">
                    <span className="font-semibold text-foreground uppercase tracking-wider text-[10px]">
                      Legal Issues in Dispute
                    </span>
                    {activeCaseFile.legalIssues.map((issue, idx) => (
                      <div key={idx} className="p-3 rounded-lg border border-border bg-card text-xs text-muted-foreground">
                        <span className="font-semibold text-primary mr-1.5">{idx + 1}.</span>
                        {issue}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-muted-foreground italic text-xs">No statutory provisions or legal issues listed in this dossier.</p>
                )}
              </div>
            </TabsContent>
          </div>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
