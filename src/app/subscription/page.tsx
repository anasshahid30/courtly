'use client';

import { useEffect, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { ArrowRight, Check, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useAppStore } from '@/lib/store';
import { httpSubscriptionService, getAuthToken } from '@/services/http';
import type { CourtlySubscription, SubscriptionPlansResponse } from '@/services/interfaces';

export default function SubscriptionPage() {
  const { currentUser, isAuthenticated, isAuthInitialized, openAuthModal } = useAppStore();
  const [loadedData, setLoadedData] = useState<{
    ownerKey: string;
    plans: SubscriptionPlansResponse;
    subscription: CourtlySubscription | null;
    error: string | null;
  } | null>(null);
  const ownerKey = currentUser?.id ? `user:${currentUser.id}` : 'anonymous';
  const dataForCurrentUser = loadedData?.ownerKey === ownerKey ? loadedData : null;
  const plans = dataForCurrentUser?.plans || null;
  const subscription = dataForCurrentUser?.subscription || null;
  const error = dataForCurrentUser?.error || null;
  const loading = isAuthInitialized && !dataForCurrentUser;
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [targetUserId, setTargetUserId] = useState('');
  const [assignedTier, setAssignedTier] = useState<'free' | 'pro'>('pro');
  const [activeDays, setActiveDays] = useState('30');

  useEffect(() => {
    if (!isAuthInitialized) return;
    let cancelled = false;
    void (async () => {
      try {
        const planData = await httpSubscriptionService.getPlans();
        const current = getAuthToken() ? await httpSubscriptionService.getCurrent() : null;
        if (!cancelled) setLoadedData({ ownerKey, plans: planData, subscription: current, error: null });
      } catch (loadError) {
        if (!cancelled) {
          setLoadedData({
            ownerKey,
            plans: { plans: [], pricing_configured: false, payment_provider_enabled: false, demo_activation_available: false },
            subscription: null,
            error: loadError instanceof Error ? loadError.message : 'Subscription details could not be loaded.',
          });
        }
      }
    })();
    return () => { cancelled = true; };
  }, [isAuthInitialized, isAuthenticated, currentUser?.id, ownerKey]);

  const activateDemo = async () => {
    setSaving(true);
    setActionError(null);
    try {
      const updated = await httpSubscriptionService.activateDemo();
      setLoadedData((current) => current?.ownerKey === ownerKey ? { ...current, subscription: updated } : current);
    } catch (saveError) {
      setActionError(saveError instanceof Error ? saveError.message : 'Demo activation is unavailable.');
    } finally {
      setSaving(false);
    }
  };

  const assign = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const userId = Number(targetUserId);
    const days = Number(activeDays);
    if (!Number.isSafeInteger(userId) || userId < 1 || !Number.isSafeInteger(days) || days < 1 || days > 3650) {
      setActionError('Enter a valid user ID and a duration from 1 to 3650 days.');
      return;
    }
    setSaving(true);
    setActionError(null);
    try {
      const updated = await httpSubscriptionService.assign(userId, assignedTier, days);
      if (String(userId) === currentUser?.id) {
        setLoadedData((current) => current?.ownerKey === ownerKey ? { ...current, subscription: updated } : current);
      }
      setTargetUserId('');
    } catch (saveError) {
      setActionError(saveError instanceof Error ? saveError.message : 'The subscription assignment could not be saved.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="min-h-screen bg-[#0d1820] px-4 py-12 text-slate-100 sm:px-6">
      <div className="mx-auto max-w-6xl space-y-10">
        <header className="space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.24em] text-[#d4bd82]">Courtly access</p>
          <h1 className="font-serif text-3xl font-semibold sm:text-4xl">Choose your practice access</h1>
          <p className="max-w-2xl text-sm leading-6 text-slate-300">
            Select a legal practice level based on your current plan. Assessment progress is tracked separately and never determines subscription access.
          </p>
        </header>

        <section aria-label="Subscription plans" className="grid gap-5 md:grid-cols-2">
          {(plans?.plans || []).map((plan) => {
            const isCurrent = (subscription?.tier || 'free') === plan.tier;
            return (
              <article key={plan.tier} className={`rounded-2xl border p-6 shadow-xl ${plan.tier === 'pro' ? 'border-[#b89a56]/60 bg-[#14232c]' : 'border-slate-700 bg-[#111e26]'}`}>
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <h2 className="font-serif text-2xl font-semibold">{plan.name}</h2>
                    <p className="mt-1 text-sm text-slate-300">{plan.tier === 'free' ? 'A clear starting point for practice.' : 'Independent access to advanced practice areas.'}</p>
                  </div>
                  {isCurrent && <span className="rounded-full border border-[#b89a56]/60 px-3 py-1 text-xs text-[#e7d6a8]">Current plan</span>}
                </div>
                <p className="mt-5 text-2xl font-semibold text-[#e4cf96]">
                  {plan.price ? `${plan.price.amount.toLocaleString()} ${plan.price.currency}` : (plans?.pricing_configured ? 'Included' : 'Pricing not configured')}
                  {plan.tier === 'pro' && plan.price && <span className="ml-1 text-sm font-normal text-slate-400">per billing period</span>}
                </p>
                <p className="mt-2 text-sm text-slate-300">Includes Levels {plan.levels.join(', ')}</p>
                <ul className="mt-5 space-y-3 text-sm text-slate-200">
                  {plan.features.map((feature) => <li key={feature} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-[#d4bd82]" />{feature}</li>)}
                </ul>
                {plan.tier === 'pro' && <p className="mt-5 border-t border-slate-700 pt-4 text-xs leading-5 text-slate-400">No payment provider is connected. Upgrade requests are currently handled by an authorised administrator; no payment or card information is collected.</p>}
              </article>
            );
          })}
          {!plans && <p className="text-sm text-slate-300">{loading ? 'Loading plan details…' : 'Plan details are unavailable.'}</p>}
        </section>

        <section className="rounded-2xl border border-slate-700 bg-[#111e26] p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-serif text-xl font-semibold">Your subscription</h2>
              {loading ? <p className="mt-2 text-sm text-slate-300">Loading current access…</p> : (
                <p className="mt-2 text-sm text-slate-300">
                  {subscription ? `Courtly ${subscription.tier.toUpperCase()} · ${subscription.status}` : 'Sign in to view your account plan; visitors can review the Free and Pro options.'}
                  {subscription?.expires_at ? ` · Expires ${new Date(subscription.expires_at).toLocaleDateString()}` : ''}
                </p>
              )}
              {subscription?.demo_all_levels && <p className="mt-2 text-xs text-[#e4cf96]">Demonstration access is enabled. This is not a paid subscription.</p>}
            </div>
            {!isAuthenticated && <Button onClick={() => openAuthModal('login')}>Sign in</Button>}
          </div>
          {subscription?.status === 'expired' && <p className="mt-4 text-sm text-slate-300">Your Pro term has ended. New hearings use Free access; active hearings and historical reports remain available.</p>}
          {plans?.demo_activation_available && currentUser?.role === 'administrator' && subscription?.tier !== 'pro' && (
            <div className="mt-5 rounded-lg border border-[#b89a56]/30 bg-[#b89a56]/5 p-4">
              <p className="flex items-center gap-2 text-sm font-medium text-[#e4cf96]"><ShieldCheck className="h-4 w-4" /> Demonstration only</p>
              <p className="mt-1 text-xs text-slate-300">An administrator can activate a time-limited Pro demonstration for their own account. No money is collected.</p>
              <Button className="mt-3" variant="outline" disabled={saving} onClick={() => void activateDemo()}>{saving ? 'Activating…' : 'Activate demo Pro access'}</Button>
            </div>
          )}
          {currentUser?.role === 'administrator' && (
            <form onSubmit={(event) => void assign(event)} className="mt-5 grid gap-3 border-t border-slate-700 pt-5 sm:grid-cols-4">
              <label className="text-xs text-slate-300">Account user ID<input value={targetUserId} onChange={(event) => setTargetUserId(event.target.value)} inputMode="numeric" className="mt-1 w-full rounded-md border border-slate-600 bg-[#0d1820] px-3 py-2 text-sm text-slate-100" required /></label>
              <label className="text-xs text-slate-300">Plan<select value={assignedTier} onChange={(event) => setAssignedTier(event.target.value as 'free' | 'pro')} className="mt-1 w-full rounded-md border border-slate-600 bg-[#0d1820] px-3 py-2 text-sm text-slate-100"><option value="free">Free</option><option value="pro">Pro</option></select></label>
              <label className="text-xs text-slate-300">Duration in days<input value={activeDays} onChange={(event) => setActiveDays(event.target.value)} type="number" min="1" max="3650" className="mt-1 w-full rounded-md border border-slate-600 bg-[#0d1820] px-3 py-2 text-sm text-slate-100" required /></label>
              <Button type="submit" disabled={saving} className="self-end">{saving ? 'Saving…' : 'Assign plan'}</Button>
            </form>
          )}
          {(actionError || error) && <p role="alert" className="mt-4 text-sm text-red-300">{actionError || error}</p>}
        </section>

        <div className="flex flex-wrap gap-3">
          <Link href="/dashboard"><Button variant="outline" className="border-slate-600 text-slate-100">Back to dashboard</Button></Link>
          <Link href="/dashboard"><Button className="bg-[#d4bd82] text-[#0d1820] hover:bg-[#e4cf96]">Explore practice areas <ArrowRight className="ml-2 h-4 w-4" /></Button></Link>
        </div>
        {!loading && !plans?.payment_provider_enabled && <p className="text-xs text-slate-500">Payment processing is not active in this environment.</p>}
      </div>
    </main>
  );
}
