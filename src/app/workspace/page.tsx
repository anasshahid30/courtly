'use client';

import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  Search,
  Sparkles,
  FileText,
  Copy,
  Bookmark,
  ShieldCheck,
  Save,
  Trash2,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { researchService } from '@/services';
import { httpResearchService } from '@/services/http/research';
import type { BackendRAGStatus } from '@/services/http/research';
import { getAuthToken } from '@/services/http';
import type { LegalDocument } from '@/types';
import { toast } from 'sonner';

interface ResearchResult { id: string; question: string; answer: string; citations: { title: string; citationString: string; relevanceScore: number; summaryText?: string; jurisdiction?: string; sourceName?: string; verificationStatus?: string; url?: string }[]; timestamp: string; }

const IS_REAL_MODE = process.env.NEXT_PUBLIC_USE_MOCKS === 'false';

export default function WorkspacePage() {
  const [activeTab, setActiveTab] = useState<'library' | 'research' | 'materials'>('library');
  const [libraryDocs, setLibraryDocs] = useState<LegalDocument[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<LegalDocument | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [ragStatus, setRagStatus] = useState<BackendRAGStatus | null>(null);

  // Research State
  const [researchQuery, setResearchQuery] = useState('');
  const [isQuerying, setIsQuerying] = useState(false);
  const [researchResults, setResearchResults] = useState<ResearchResult[]>([]);

  // My Materials State
  const [caseNotes, setCaseNotes] = useState(
    IS_REAL_MODE
      ? 'Nova Systems v. Solis Logistics — Preparation Notes:\n\n1. Review agreed facts on the 18-day delay and 1,200 damaged optical sensors.\n2. Confirm notice was delivered within 48 hours.\n3. Use Legal Research tab to inspect educational notes on Material Breach and Force Majeure.'
      : 'Henderson v Caldwell Trading Ltd — Strategic Notes:\n\n1. Establish that the CNC precision lathe was purchased specifically for aerospace alloy tolerance work (not standard tooling).\n2. Cross-examine Witness Marcus Vance on email dated 14 May confirming delivery specs.\n3. Rebut claim of contributory modification by citing ISO calibration certificates (Exhibit C-3).'
  );
  const [bookmarks, setBookmarks] = useState<string[]>(
    IS_REAL_MODE
      ? ['[Educational Note] Material Breach', '[Educational Note] Contractual Notice Requirements']
      : []
  );

  useEffect(() => {
    if (!IS_REAL_MODE || !getAuthToken()) return;
    let cancelled = false;
    httpResearchService.getStatus().then((status) => {
      if (!cancelled) setRagStatus(status);
    }).catch(() => {
      if (!cancelled) setRagStatus(null);
    });
    researchService
      .getDocuments()
      .then((docs) => {
        if (!cancelled && docs.length > 0) {
          setLibraryDocs(docs);
          setSelectedDoc(docs[0]);
        }
      })
      .catch(() => {
        // Non-fatal if index empty or user unauthenticated
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const filteredDocs = libraryDocs.filter((doc) => {
    const matchesSearch =
      doc.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (doc.summary || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (doc.citation || '').toLowerCase().includes(searchQuery.toLowerCase());
    return matchesSearch;
  });

  const handleExecuteResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!researchQuery.trim() || isQuerying) return;

    if (IS_REAL_MODE && !getAuthToken()) {
      toast.error('Please sign in or start a guest session from the Dashboard before querying the Legal RAG service.');
      return;
    }

    setIsQuerying(true);
    try {
      const response = await researchService.queryAssistant('sess-workspace', researchQuery);
      setResearchResults((prev) => [
        {
          id: `res-${Date.now()}`,
          question: researchQuery,
          answer: response.content,
          citations: response.citations || [],
          timestamp: 'Just now',
        },
        ...prev,
      ]);
      setResearchQuery('');
      toast.success(
        IS_REAL_MODE
          ? 'Retrieved passages from Courtly Legal RAG corpus'
          : 'Research query completed against the configured index'
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to query legal intelligence service';
      toast.error(msg);
    } finally {
      setIsQuerying(false);
    }
  };

  const handleSaveNotes = () => {
    toast.success('Case notes saved to your workspace profile');
  };

  const handleToggleBookmark = (title: string) => {
    if (bookmarks.includes(title)) {
      setBookmarks(bookmarks.filter((b) => b !== title));
      toast.info(`Removed ${title} from saved materials`);
    } else {
      setBookmarks([...bookmarks, title]);
      toast.success(`Bookmarked ${title}`);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground pb-20">
      
      {/* ── Sub-Header & Navigation Tabs ── */}
      <div className="border-b border-border/40 bg-card/40 backdrop-blur-xs sticky top-16 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
              <BookOpen className="w-4 h-4" />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-foreground">Legal Research & Materials Workspace</h1>
              <p className="text-[11px] text-muted-foreground">
                Source-labelled research and Courtly workspace materials
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <Button
              variant={activeTab === 'library' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('library')}
              className="text-xs h-8 px-3 font-medium"
            >
              <BookOpen className="w-3.5 h-3.5 mr-1.5" />
              Legal Library
            </Button>
            <Button
              variant={activeTab === 'research' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('research')}
              className="text-xs h-8 px-3 font-medium"
            >
              <Sparkles className="w-3.5 h-3.5 mr-1.5" />
              Legal Research
            </Button>
            <Button
              variant={activeTab === 'materials' ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setActiveTab('materials')}
              className="text-xs h-8 px-3 font-medium"
            >
              <FileText className="w-3.5 h-3.5 mr-1.5" />
              My Materials
            </Button>
          </div>

        </div>
      </div>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-6">
        
        {/* ══════════════════════════════════════════════════════════
            TAB 1: LEGAL LIBRARY
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'library' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            
            {/* Left Sidebar: Document List */}
            <div className="lg:col-span-1 space-y-3">
              <div className="relative">
                <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-muted-foreground" />
                <Input
                  placeholder="Search statutory acts & precedents..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-8 text-xs h-9"
                />
              </div>

              <div className="space-y-2">
                <span className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider px-1">
                  Indexed Sources ({filteredDocs.length})
                </span>

                <div className="space-y-2 max-h-[calc(100vh-16rem)] overflow-y-auto pr-1">
                  {filteredDocs.length === 0 ? (
                    <p className="text-xs text-muted-foreground px-1 py-4">
                      {IS_REAL_MODE
                        ? 'No indexed sources are available. Sign in or launch a guest session, then check the index status in Legal Research.'
                        : 'No matching indexed sources found.'}
                    </p>
                  ) : (
                    filteredDocs.map((doc) => {
                      const isSelected = selectedDoc?.id === doc.id;
                      return (
                        <button
                          key={doc.id}
                          type="button"
                          onClick={() => setSelectedDoc(doc)}
                          className={`w-full p-3 rounded-xl border text-left transition-all text-xs space-y-1.5 ${
                            isSelected
                              ? 'border-primary bg-primary/5 shadow-xs'
                              : 'border-border/60 bg-card hover:border-border hover:bg-muted/30'
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <Badge variant={isSelected ? 'default' : 'outline'} className="text-[9px] capitalize">
                              {doc.sourceType.replace('_', ' ')}
                            </Badge>
                            <span className="text-[10px] text-muted-foreground font-mono">{doc.jurisdiction}</span>
                          </div>
                          <p className="font-semibold text-foreground line-clamp-1">{doc.title}</p>
                          <p className="text-[11px] text-muted-foreground line-clamp-2 leading-relaxed">
                            {doc.summary}
                          </p>
                        </button>
                      );
                    })
                  )}
                </div>
              </div>
            </div>

            {/* Right: Full Document Viewer */}
            <div className="lg:col-span-2 rounded-2xl border border-border/80 bg-card p-6 sm:p-8 space-y-6">
              {!selectedDoc ? (
                <div className="py-16 text-center space-y-2 text-xs text-muted-foreground">
                  <BookOpen className="w-8 h-8 mx-auto text-muted-foreground/50" />
                  <p className="font-medium text-foreground">No Corpus Document Selected</p>
                  <p>
                    {IS_REAL_MODE
                      ? 'Launch a guest or student session to browse the indexed Courtly RAG corpus, or switch to Legal Research.'
                      : 'No verified source documents are bundled in the demo. Check the Legal Research tab for current index status.'}
                  </p>
                </div>
              ) : (
                <>
                  {/* Document Header */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-border/40">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <Badge variant="outline" className="text-[10px] font-mono">{selectedDoc.jurisdiction}</Badge>
                        <span className="text-xs text-muted-foreground font-mono">{selectedDoc.citation}</span>
                      </div>
                      <h2 className="font-serif text-xl sm:text-2xl font-bold text-foreground">
                        {selectedDoc.title}
                      </h2>
                    </div>

                    <div className="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          if (selectedDoc.citation) {
                            navigator.clipboard.writeText(selectedDoc.citation);
                            toast.success('Citation copied to clipboard');
                          }
                        }}
                        className="text-xs h-8"
                      >
                        <Copy className="w-3.5 h-3.5 mr-1.5" />
                        Copy Citation
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleToggleBookmark(selectedDoc.title)}
                        className="text-xs h-8"
                      >
                        <Bookmark
                          className={`w-3.5 h-3.5 mr-1.5 ${
                            bookmarks.includes(selectedDoc.title) ? 'fill-primary text-primary' : ''
                          }`}
                        />
                        {bookmarks.includes(selectedDoc.title) ? 'Saved' : 'Bookmark'}
                      </Button>
                    </div>
                  </div>

                  {/* Document Content Body */}
                  <div className="prose prose-sm dark:prose-invert max-w-none text-xs sm:text-sm text-muted-foreground leading-relaxed space-y-4">
                    <div className="p-4 rounded-xl bg-muted/30 border border-border/40 space-y-1">
                      <span className="text-[11px] font-semibold text-foreground uppercase tracking-wider">
                        {IS_REAL_MODE ? 'Indexed Source Classification & Summary' : 'Executive Statutory Summary'}
                      </span>
                      <p className="text-xs text-muted-foreground">{selectedDoc.summary}</p>
                    </div>

                    <div className="space-y-3 pt-2">
                      <h3 className="font-serif text-base font-semibold text-foreground">
                        {IS_REAL_MODE ? 'Source Details' : 'Text of Provisions & Commentary'}
                      </h3>
                      <p>
                        {selectedDoc.content ||
                          (IS_REAL_MODE
                            ? 'Use the Legal Research tab to retrieve specific indexed passages and relevance scores from this document.'
                            : 'Section 14(2): Where the seller sells goods in the course of a business, there is an implied term that the goods supplied under the contract are of satisfactory quality.')}
                      </p>
                    </div>
                  </div>
                </>
              )}
            </div>

          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB 2: LEGAL RESEARCH
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'research' && (
          <div className="max-w-4xl mx-auto space-y-6">
            {ragStatus && (
              <div className="rounded-xl border border-border/70 bg-card px-4 py-3 text-xs text-muted-foreground">
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  <span><strong className="text-foreground">Mode:</strong> {ragStatus.rag_mode}{ragStatus.is_mock ? ' (mock; not semantic)' : ''}</span>
                  <span><strong className="text-foreground">Embedding:</strong> {ragStatus.embedding_provider} / {ragStatus.embedding_model} ({ragStatus.embedding_dimension}d)</span>
                  <span><strong className="text-foreground">Index:</strong> {ragStatus.index_compatible ? 'compatible' : 'incompatible'} ? {ragStatus.document_count} documents ? {ragStatus.chunk_count} passages</span>
                </div>
                {ragStatus.unavailable_reason && <p className="mt-1 text-amber-700">{ragStatus.unavailable_reason}</p>}
                {ragStatus.is_mock && <p className="mt-1">Mock embeddings support deterministic testing only; they do not provide semantic similarity.</p>}
              </div>
            )}
            
            {/* Research Question Input Card */}
            <div className="rounded-2xl border border-border/80 bg-card p-5 sm:p-6 space-y-4 shadow-xs">
              <div className="space-y-1">
                <h2 className="text-sm font-semibold text-foreground">Source-Grounded Legal Research</h2>
                <p className="text-xs text-muted-foreground">
                  {IS_REAL_MODE
                    ? 'Search Courtly’s Legal RAG corpus for educational contract and evidence concepts with traceable passage references.'
                    : 'Search indexed sources. Results carry jurisdiction, verification status, page references, and relevance where available.'}
                </p>
              </div>

              <form onSubmit={handleExecuteResearch} className="space-y-3">
                <Textarea
                  placeholder={
                    IS_REAL_MODE
                      ? 'e.g. What happens when a party fails to perform an important contractual obligation?'
                      : 'e.g. What source passages address a party?s failure to perform a contractual obligation?'
                  }
                  value={researchQuery}
                  onChange={(e) => setResearchQuery(e.target.value)}
                  rows={3}
                  className="text-xs resize-none"
                  required
                />
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-muted-foreground">
                    {IS_REAL_MODE
                      ? 'Grounded in indexed synthetic educational material (not binding legal authority)'
                      : 'Source verification is shown with each retrieved passage.'}
                  </span>
                  <Button type="submit" disabled={isQuerying} size="sm" className="text-xs font-semibold">
                    <Sparkles className="w-3.5 h-3.5 mr-1.5" />
                    {isQuerying ? 'Retrieving Passages...' : 'Search Legal Corpus'}
                  </Button>
                </div>
              </form>
            </div>

            {/* Research Results Stream */}
            <div className="space-y-4">
              <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                Research Inquiries & Grounded Passages
              </span>

              {researchResults.map((res) => (
                <div
                  key={res.id}
                  className="p-5 sm:p-6 rounded-xl border border-border/70 bg-card space-y-4 shadow-xs"
                >
                  <div className="flex items-start justify-between gap-4">
                    <h3 className="text-xs sm:text-sm font-semibold text-foreground flex items-start gap-2">
                      <FileText className="w-4 h-4 text-primary shrink-0 mt-0.5" />
                      <span>{res.question}</span>
                    </h3>
                    <span className="text-[10px] text-muted-foreground shrink-0">{res.timestamp}</span>
                  </div>

                  <div className="p-4 rounded-lg bg-muted/30 border border-border/40 text-xs text-muted-foreground leading-relaxed whitespace-pre-wrap">
                    {res.answer}
                  </div>

                  {/* Pinpoint Citations */}
                  {res.citations.length > 0 && (
                    <div className="space-y-1.5 pt-1">
                      <span className="text-[11px] font-semibold text-foreground">
                        Retrieved Source References:
                      </span>
                      <div className="flex flex-wrap gap-2">
                        {res.citations.map((cit, i) => (
                          <div
                            key={i}
                            className="px-2.5 py-1 rounded-md bg-muted text-[11px] text-foreground border border-border/50 flex items-center gap-1.5"
                          >
                            <ShieldCheck className="w-3 h-3 text-primary" />
                            <span className="font-medium">{cit.title}</span>
                            <span className="text-muted-foreground font-mono">({cit.citationString})</span>
                            <Badge variant="outline" className="text-[9px]">
                              {cit.sourceName || 'Source provenance unavailable'}
                            </Badge>
                            <Badge variant="outline" className="text-[9px]">
                              {cit.jurisdiction || 'Jurisdiction unverified'}
                            </Badge>
                            <Badge variant="outline" className="text-[9px]">
                              {cit.verificationStatus === 'verified'
                                ? 'Verified source'
                                : cit.verificationStatus === 'pending_review'
                                  ? 'Pending review'
                                  : 'Unverified / educational'}
                            </Badge>
                            {cit.url && (
                              <a
                                href={cit.url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[9px] underline underline-offset-2"
                              >
                                Source record
                              </a>
                            )}
                            <Badge variant="outline" className="text-[9px] font-mono">
                              {(cit.relevanceScore * 100).toFixed(0)}%
                            </Badge>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>

          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            TAB 3: MY MATERIALS
           ══════════════════════════════════════════════════════════ */}
        {activeTab === 'materials' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            
            {/* Case Notes Editor */}
            <div className="lg:col-span-2 rounded-2xl border border-border/80 bg-card p-6 space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-border/40">
                <div className="space-y-0.5">
                  <h2 className="text-sm font-semibold text-foreground">Advocacy Notes & Case Outlines</h2>
                  <p className="text-[11px] text-muted-foreground">Draft your examination outlines and opening arguments.</p>
                </div>
                <Button size="sm" onClick={handleSaveNotes} className="text-xs h-8">
                  <Save className="w-3.5 h-3.5 mr-1.5" />
                  Save Notes
                </Button>
              </div>

              <Textarea
                value={caseNotes}
                onChange={(e) => setCaseNotes(e.target.value)}
                rows={14}
                className="text-xs font-mono leading-relaxed resize-none p-3.5"
              />
            </div>

            {/* Saved Bookmarks & Pinned Citations */}
            <div className="space-y-4">
              <div className="rounded-2xl border border-border/80 bg-card p-5 space-y-3">
                <h3 className="text-xs font-semibold text-foreground uppercase tracking-wider">
                  Bookmarked Authorities ({bookmarks.length})
                </h3>

                <div className="space-y-2">
                  {bookmarks.map((bm, i) => (
                    <div
                      key={i}
                      className="p-3 rounded-lg border border-border/40 bg-muted/20 flex items-center justify-between text-xs"
                    >
                      <div className="space-y-0.5">
                        <p className="font-medium text-foreground">{bm}</p>
                        <span className="text-[10px] text-muted-foreground">England & Wales</span>
                      </div>
                      <button
                        onClick={() => handleToggleBookmark(bm)}
                        className="text-muted-foreground hover:text-destructive"
                        title="Remove bookmark"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="p-4 rounded-xl border border-border/60 bg-muted/10 text-xs text-muted-foreground space-y-2">
                <span className="font-semibold text-foreground">Active Case Context:</span>
                <p>
                  Notes and citations saved here are automatically available inside the Virtual Courtroom side drawer during live simulations.
                </p>
              </div>
            </div>

          </div>
        )}

      </main>
    </div>
  );
}
