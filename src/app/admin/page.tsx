'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useAppStore } from '@/lib/store';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { httpAdminService, type AdminSessionRecord, type AdminSystemHealthResponse, type AdminUserRecord } from '@/services/http/admin';
import { httpSubscriptionService } from '@/services/http/subscription';

type Tab = 'overview' | 'users' | 'sessions' | 'cases' | 'certificates' | 'appeals' | 'system';

export default function AdminPage() {
  const { currentUser, isAuthInitialized, openAuthModal } = useAppStore();
  const isAdmin = currentUser.role === 'administrator';
  const [tab, setTab] = useState<Tab>('overview');
  const [overview, setOverview] = useState<Awaited<ReturnType<typeof httpAdminService.getOverview>> | null>(null);
  const [items, setItems] = useState<Array<Record<string, unknown>>>([]);
  const [users, setUsers] = useState<AdminUserRecord[]>([]);
  const [sessions, setSessions] = useState<AdminSessionRecord[]>([]);
  const [systemHealth, setSystemHealth] = useState<AdminSystemHealthResponse | null>(null);
  const [query, setQuery] = useState('');
  const [role, setRole] = useState('');
  const [tier, setTier] = useState('');
  const [subscriptionStatus, setSubscriptionStatus] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [evaluationFilter, setEvaluationFilter] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [savingId, setSavingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    if (!isAdmin) return;
    setLoading(true);
    setError(null);
    try {
      if (tab === 'overview') {
        setOverview(await httpAdminService.getOverview());
      } else if (tab === 'users') {
        const response = await httpAdminService.getUsers({ q: query, role, tier, subscriptionStatus });
        setUsers(response.items);
      } else if (tab === 'sessions') {
        const response = await httpAdminService.getSessions({ q: query, status: statusFilter, evaluationStatus: evaluationFilter });
        setSessions(response.items);
      } else if (tab === 'cases') {
        setItems(await httpAdminService.getCases());
      } else if (tab === 'certificates') {
        setItems((await httpAdminService.getCertificates(query)).items);
      } else if (tab === 'system') {
        setSystemHealth(await httpAdminService.getSystemHealth());
      } else {
        setItems(await httpAdminService.getAppeals(statusFilter || 'open'));
      }
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Administrator data could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [evaluationFilter, isAdmin, query, role, statusFilter, subscriptionStatus, tab, tier]);

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  const updateSubscription = async (user: AdminUserRecord) => {
    const nextTier = user.subscription.tier === 'pro' ? 'free' : 'pro';
    if (!window.confirm(`Assign ${nextTier.toUpperCase()} access to ${user.full_name}?`)) return;
    setSavingId(user.id);
    setError(null);
    try {
      await httpSubscriptionService.assign(user.id, nextTier, 30);
      setNotice(`${nextTier.toUpperCase()} access saved for ${user.full_name}.`);
      await load();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : 'The subscription change was not saved.');
    } finally {
      setSavingId(null);
    }
  };

  const resolveAppeal = async (appeal: Record<string, unknown>, decision: 'upheld' | 'rejected') => {
    const id = Number(appeal.id);
    if (!window.confirm(`Record this appeal decision as ${decision}? The decision cannot be changed later.`)) return;
    const note = window.prompt('Add an optional resolution note. Leave blank to save without a note:') || '';
    setSavingId(id);
    setError(null);
    try {
      await httpAdminService.resolveAppeal(id, decision, note);
      setNotice(`Appeal ${id} was ${decision}.`);
      await load();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : 'The appeal decision was not saved.');
    } finally {
      setSavingId(null);
    }
  };

  if (!isAuthInitialized) return <main className="mx-auto max-w-6xl p-8">Checking your account…</main>;
  if (!isAdmin) {
    return (
      <main className="mx-auto max-w-3xl space-y-4 px-4 py-16 text-center">
        <h1 className="font-serif text-3xl">Administrator access required</h1>
        <p className="text-muted-foreground">This route and its data are restricted to accounts with the administrator role.</p>
        <Button onClick={() => openAuthModal('admin')}>Sign in as administrator</Button>
        <p><Link className="underline" href="/dashboard">Return to dashboard</Link></p>
      </main>
    );
  }

  const counts = overview?.overview;
  return (
    <main className="mx-auto min-h-screen max-w-7xl space-y-6 px-4 py-8 text-foreground sm:px-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">Courtly administration</p>
          <h1 className="mt-2 font-serif text-3xl font-semibold">Platform dashboard</h1>
          <p className="mt-1 text-sm text-muted-foreground">Signed in as {currentUser.fullName} · {currentUser.email}</p>
        </div>
        <Link className="text-sm underline" href="/dashboard">Student dashboard</Link>
      </header>

      <nav aria-label="Administration sections" className="flex flex-wrap gap-2 border-b border-border pb-4">
        {(['overview', 'users', 'sessions', 'cases', 'certificates', 'appeals', 'system'] as Tab[]).map((item) => (
          <Button key={item} size="sm" variant={tab === item ? 'default' : 'outline'} onClick={() => { setTab(item); setNotice(null); }}>
            {item[0].toUpperCase() + item.slice(1)}
          </Button>
        ))}
      </nav>

      {notice && <p role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 text-sm">{notice}</p>}
      {error && <p role="alert" className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive">{error}</p>}
      {loading && <p className="text-sm text-muted-foreground">Loading saved platform records…</p>}

      {tab === 'overview' && counts && (
        <section className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ['Registered accounts', counts.total_registered_users], ['Student accounts', counts.student_accounts],
              ['Free accounts', counts.free_accounts], ['Active Pro access', counts.pro_accounts],
              ['Hearings', counts.total_hearings], ['Completed', counts.completed_hearings],
              ['Ended early', counts.early_ended_hearings], ['In progress', counts.in_progress_hearings],
              ['Certificates issued', counts.certificates_issued],
            ].map(([label, value]) => <article key={String(label)} className="rounded-xl border border-border bg-card p-4"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-2 text-2xl font-semibold">{value}</p></article>)}
          </div>
          <article className="rounded-xl border border-border bg-card p-5">
            <h2 className="font-semibold">Evaluation records</h2>
            <div className="mt-3 flex flex-wrap gap-3 text-sm">
              {Object.entries(counts.evaluation_status_counts).map(([label, value]) => <span key={label} className="rounded-md bg-muted px-3 py-2">{label.replaceAll('_', ' ')}: {value}</span>)}
            </div>
            <p className="mt-3 text-xs text-muted-foreground">Evaluation failures are not persisted as a separate event in the current schema. “Unavailable” means no assessment record exists; it is not labelled as a confirmed failure.</p>
          </article>
          <article className="rounded-xl border border-border bg-card p-5">
            <h2 className="font-semibold">Recent hearing activity</h2>
            {overview?.recent_activity.length ? <ul className="mt-3 divide-y divide-border">{overview.recent_activity.map((entry, index) => <li key={`${entry.session_id}-${index}`} className="flex flex-wrap justify-between gap-2 py-3 text-sm"><span>{String(entry.student_name)} · {String(entry.case_title)} · Level {String(entry.level_number)}</span><span className="text-muted-foreground">{String(entry.status)} · {new Date(String(entry.created_at)).toLocaleString()}</span></li>)}</ul> : <p className="mt-3 text-sm text-muted-foreground">No hearings are recorded yet.</p>}
          </article>
        </section>
      )}

      {tab === 'users' && <section className="space-y-4">
        <div className="grid gap-3 md:grid-cols-5">
          <Input aria-label="Search user" placeholder="Search name or email" value={query} onChange={(event) => setQuery(event.target.value)} />
          <select aria-label="Filter role" className="rounded-md border border-input bg-background px-3 text-sm" value={role} onChange={(event) => setRole(event.target.value)}><option value="">All account roles</option><option value="learner">Student</option><option value="educator">Educator</option><option value="admin">Administrator</option></select>
          <select aria-label="Filter subscription" className="rounded-md border border-input bg-background px-3 text-sm" value={tier} onChange={(event) => setTier(event.target.value)}><option value="">All plans</option><option value="free">Free</option><option value="pro">Pro</option></select>
          <select aria-label="Filter subscription status" className="rounded-md border border-input bg-background px-3 text-sm" value={subscriptionStatus} onChange={(event) => setSubscriptionStatus(event.target.value)}><option value="">All subscription states</option><option value="active">Active</option><option value="expired">Expired</option><option value="scheduled">Scheduled</option></select>
          <Button variant="outline" onClick={() => void load()}>Search</Button>
        </div>
        <div className="overflow-x-auto rounded-xl border border-border"><table className="w-full min-w-[800px] text-left text-sm"><thead className="bg-muted/50"><tr><th className="p-3">Account</th><th className="p-3">Role</th><th className="p-3">Subscription</th><th className="p-3">Hearings</th><th className="p-3">Progress</th><th className="p-3">Access action</th></tr></thead><tbody>{users.map((user) => <tr key={user.id} className="border-t border-border align-top"><td className="p-3"><strong>{user.full_name}</strong><br /><span className="text-muted-foreground">{user.email}</span></td><td className="p-3">{user.role}</td><td className="p-3">{user.subscription.tier.toUpperCase()} · {user.subscription.status}<br /><span className="text-xs text-muted-foreground">Source: {user.subscription.source}{user.subscription.expires_at ? ` · expires ${new Date(user.subscription.expires_at).toLocaleDateString()}` : ''}</span></td><td className="p-3">{user.practice_activity.hearing_count}<br /><span className="text-xs text-muted-foreground">{user.practice_activity.recent_hearings.slice(0, 2).map((hearing) => `${String(hearing.case_slug)} (${String(hearing.status)})`).join(' · ')}</span></td><td className="p-3">{user.academic_progress.levels_passed}/{user.academic_progress.levels_total} levels passed<br />{user.academic_progress.certificates_issued} certificate(s)</td><td className="p-3"><Button size="sm" variant="outline" disabled={savingId === user.id} onClick={() => void updateSubscription(user)}>{savingId === user.id ? 'Saving…' : user.subscription.tier === 'pro' ? 'Revoke Pro' : 'Assign Pro'}</Button><p className="mt-1 text-xs text-muted-foreground">30-day admin assignment. Account suspension is not supported by the current schema.</p></td></tr>)}</tbody></table>{!users.length && !loading && <p className="p-5 text-sm text-muted-foreground">No matching registered accounts.</p>}</div>
      </section>}

      {tab === 'sessions' && <section className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"><Input aria-label="Search hearing" placeholder="Search student or case" value={query} onChange={(event) => setQuery(event.target.value)} /><select aria-label="Hearing status" className="rounded-md border border-input bg-background px-3 text-sm" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="">All hearing statuses</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option><option value="EARLY_COMPLETED">Ended early</option></select><select aria-label="Evaluation status" className="rounded-md border border-input bg-background px-3 text-sm" value={evaluationFilter} onChange={(event) => setEvaluationFilter(event.target.value)}><option value="">All evaluation states</option>{['not_started', 'unavailable', 'partial', 'provisional', 'complete'].map((item) => <option key={item} value={item}>{item}</option>)}</select><Button variant="outline" onClick={() => void load()}>Apply filters</Button></div>
        <div className="overflow-x-auto rounded-xl border border-border"><table className="w-full min-w-[950px] text-left text-sm"><thead className="bg-muted/50"><tr><th className="p-3">Student / case</th><th className="p-3">Level / side</th><th className="p-3">Hearing</th><th className="p-3">Evaluation</th><th className="p-3">Score</th></tr></thead><tbody>{sessions.map((session) => <tr key={session.session_id} className="border-t border-border"><td className="p-3"><strong>{session.student_name}</strong><br /><span className="text-muted-foreground">{session.student_email}</span><br />{session.case_title || session.case_slug}<br /><span className="text-xs text-muted-foreground">{new Date(session.created_at || '').toLocaleString()}</span></td><td className="p-3">Level {session.level_number}<br />{session.student_role}</td><td className="p-3">{session.status}{session.completed_early ? ' · early ended' : ''}<br />Reached stage {Math.min(session.current_stage + 1, 6)} of 6</td><td className="p-3">{session.evaluation_status}<br />{session.assessment_coverage}/8 observed · {session.scored_criteria_count}/8 scored</td><td className="p-3">{session.overall_score === null ? 'Unavailable' : `${session.overall_score}%`}{session.passed === null ? '' : session.passed ? ' · Passed' : ' · Not passed'}</td></tr>)}</tbody></table>{!sessions.length && !loading && <p className="p-5 text-sm text-muted-foreground">No matching hearings.</p>}</div>
        <p className="text-xs text-muted-foreground">Session oversight excludes transcripts and private client consultation exchanges.</p>
      </section>}

      {tab === 'cases' && <section className="grid gap-3 md:grid-cols-2">{items.map((item) => <article key={String(item.slug)} className="rounded-xl border border-border bg-card p-4"><h2 className="font-semibold">{String(item.title)}</h2><p className="text-sm text-muted-foreground">{String(item.slug)}</p><dl className="mt-3 grid grid-cols-2 gap-2 text-sm"><dt>Level</dt><dd>{String(item.level_number)}</dd><dt>Access tier</dt><dd>{String(item.access_tier).toUpperCase()}</dd><dt>Jurisdiction</dt><dd>{String(item.jurisdiction)}</dd><dt>Practice domain</dt><dd>{String(item.domain)}</dd><dt>Availability</dt><dd>{item.available ? 'Available' : 'Unavailable'}</dd><dt>Session assignments</dt><dd>{String(item.assignments)}</dd></dl><p className="mt-3 text-xs text-muted-foreground">Case content is read-only in this administration version; no unsupported editing control is shown.</p></article>)}</section>}

      {tab === 'certificates' && <section className="space-y-3"> <Input aria-label="Search certificates" placeholder="Search student, email or verification code" value={query} onChange={(event) => setQuery(event.target.value)} /><Button variant="outline" onClick={() => void load()}>Search</Button>{items.length ? <div className="overflow-x-auto rounded-xl border border-border"><table className="w-full min-w-[750px] text-left text-sm"><thead className="bg-muted/50"><tr><th className="p-3">Student</th><th className="p-3">Score</th><th className="p-3">Issued</th><th className="p-3">Verification</th></tr></thead><tbody>{items.map((item) => <tr key={String(item.id)} className="border-t border-border"><td className="p-3">{String(item.student_name)}<br /><span className="text-xs text-muted-foreground">{String(item.student_email)}</span></td><td className="p-3">{String(item.score)}%</td><td className="p-3">{new Date(String(item.issued_at)).toLocaleString()}</td><td className="p-3"><code>{String(item.verification_code)}</code></td></tr>)}</tbody></table></div> : !loading && <p className="text-sm text-muted-foreground">No certificates match this search.</p>}</section>}

      {tab === 'appeals' && <section className="space-y-4"><div className="flex flex-wrap gap-2"><select aria-label="Appeal status" className="rounded-md border border-input bg-background px-3 text-sm" value={statusFilter || 'open'} onChange={(event) => setStatusFilter(event.target.value)}><option value="open">Open</option><option value="upheld">Upheld</option><option value="rejected">Rejected</option><option value="all">All decisions</option></select><Button variant="outline" onClick={() => void load()}>Load appeals</Button></div>{items.length ? items.map((appeal) => <article key={String(appeal.id)} className="rounded-xl border border-border bg-card p-4"><div className="flex flex-wrap justify-between gap-2"><h2 className="font-semibold">Appeal #{String(appeal.id)} · Session {String(appeal.session_id)}</h2><span className="text-sm">{String(appeal.status)}</span></div><p className="mt-2 text-sm">{String(appeal.reason)}</p>{appeal.resolution_note ? <p className="mt-2 text-sm text-muted-foreground">Resolution: {String(appeal.resolution_note)}</p> : null}<p className="mt-2 text-xs text-muted-foreground">Submitted {new Date(String(appeal.created_at)).toLocaleString()}</p>{appeal.status === 'open' && <div className="mt-3 flex gap-2"><Button size="sm" disabled={savingId === Number(appeal.id)} onClick={() => void resolveAppeal(appeal, 'upheld')}>Uphold appeal</Button><Button size="sm" variant="outline" disabled={savingId === Number(appeal.id)} onClick={() => void resolveAppeal(appeal, 'rejected')}>Reject appeal</Button></div>}</article>) : !loading && <p className="text-sm text-muted-foreground">No appeals in this status.</p>}</section>}
      {tab === 'system' && <section className="space-y-5">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void load()}>Refresh</Button>
          {systemHealth && <span className="text-xs text-muted-foreground">As of {new Date(systemHealth.generated_at).toLocaleString()}</span>}
        </div>
        {loading && !systemHealth && <p className="text-sm text-muted-foreground">Checking services…</p>}
        {systemHealth && <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(systemHealth.services).map(([name, svc]) => (
              <div key={name} className="rounded-xl border border-border bg-card p-4">
                <div className="flex items-center justify-between">
                  <span className="font-medium capitalize">{name}</span>
                  <span className={`h-2.5 w-2.5 rounded-full ${svc.state === 'up' ? 'bg-emerald-500' : 'bg-red-500'}`} aria-label={svc.state} />
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{svc.state === 'up' ? 'Reachable' : 'Unreachable'}{svc.endpoint ? ` · ${svc.endpoint}` : ''}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <article className="rounded-xl border border-border bg-card p-4">
              <h2 className="font-serif text-lg">Simulation model</h2>
              <p className="text-sm">{systemHealth.simulation_model.name} · <code>{systemHealth.simulation_model.model_id}</code></p>
              <dl className="mt-3 grid grid-cols-2 gap-1 text-sm">
                <dt className="text-muted-foreground">Runtime</dt><dd>{systemHealth.simulation_model.runtime}</dd>
                <dt className="text-muted-foreground">Quantization</dt><dd>{systemHealth.simulation_model.quantization}</dd>
                <dt className="text-muted-foreground">Context window</dt><dd>{systemHealth.simulation_model.context_window.toLocaleString()} tokens</dd>
                <dt className="text-muted-foreground">Available</dt><dd>{systemHealth.simulation_model.available && systemHealth.simulation_model.model_present ? 'Yes' : 'No'}</dd>
              </dl>
              <p className="mt-2 text-xs text-muted-foreground">Serves: {systemHealth.simulation_model.serves.join(', ')}</p>
            </article>
            <article className="rounded-xl border border-border bg-card p-4">
              <h2 className="font-serif text-lg">Evaluation model</h2>
              <p className="text-sm">{systemHealth.evaluation_model.name} · <code>{systemHealth.evaluation_model.model_id}</code></p>
              <dl className="mt-3 grid grid-cols-2 gap-1 text-sm">
                <dt className="text-muted-foreground">Base</dt><dd>{systemHealth.evaluation_model.base}</dd>
                <dt className="text-muted-foreground">Endpoint</dt><dd>{systemHealth.evaluation_model.endpoint_reachable ? 'Reachable' : 'Unreachable'}</dd>
                <dt className="text-muted-foreground">Residency</dt><dd>{systemHealth.evaluation_model.residency_label}</dd>
                <dt className="text-muted-foreground">Evaluator mode</dt><dd><code>{systemHealth.evaluation_model.configured_evaluator_mode}</code></dd>
              </dl>
              <p className="mt-2 text-xs text-muted-foreground">{systemHealth.evaluation_model.note}</p>
            </article>
          </div>
          <div className="rounded-xl border border-dashed border-border bg-muted/30 p-4">
            <h2 className="font-semibold">Historical benchmarks</h2>
            <p className="text-xs text-muted-foreground">{systemHealth.historical_benchmarks.label}</p>
            <div className="mt-3 grid gap-3 md:grid-cols-2 text-sm">
              <div><strong>7B evaluator:</strong> {String(systemHealth.historical_benchmarks.evaluator_7b.classification_accuracy)} accuracy · macro-F1 ≈ {String(systemHealth.historical_benchmarks.evaluator_7b.macro_f1_approx)} · {String(systemHealth.historical_benchmarks.evaluator_7b.schema_compliance)} schema · {String(systemHealth.historical_benchmarks.evaluator_7b.held_out_records)} records<br /><span className="text-xs text-muted-foreground">{String(systemHealth.historical_benchmarks.evaluator_7b.caveat)}</span></div>
              <div><strong>3B rehearsal:</strong> {String(systemHealth.historical_benchmarks.simulation_3b_rehearsal.roles_exercised)} roles · six-stage hearing · {String(systemHealth.historical_benchmarks.simulation_3b_rehearsal.successful_ai_calls)} AI calls · ~{String(systemHealth.historical_benchmarks.simulation_3b_rehearsal.avg_warm_response_latency_s_approx)}s warm latency<br /><span className="text-xs text-muted-foreground">{String(systemHealth.historical_benchmarks.simulation_3b_rehearsal.caveat)}</span></div>
            </div>
          </div>
        </>}
      </section>}
    </main>
  );
}
