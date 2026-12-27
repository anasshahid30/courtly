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
    <main className="min-h-screen bg-white px-4 py-12 text-[#141719] sm:px-6">
      <div className="mx-auto max-w-6xl space-y-10">
        <header className="space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.24em] text-[#47765e]">Courtly access</p>
          <h1 className="font-serif text-3xl font-semibold sm:text-4xl">Choose your practice access</h1>
          <p className="max-w-2xl text-sm leading-6 text-slate-600">
            Select a legal practice level based on your current plan. Assessment progress is tracked separately and never determines subscription access.
          </p>
        </header>

        <section aria-label="Subscription plans" className="grid gap-5 md:grid-cols-2">
          {(plans?.plans || []).map((plan) => {
            const isCurrent = (subscription?.tier || 'free') === plan.tier;
            const displayedLevels = plan.tier === 'pro' ? [3, 4, 5] : plan.levels;
            const displayedFeatures = plan.tier === 'pro'
              ? ['Access to Levels 3, 4, and 5', 'Direct access to any entitled case', 'Saved practice history']
              : plan.features;
            const priceLabel = plan.tier === 'pro' ? 'Rs. 27,999' : 'Free';
            return (
              <article key={plan.tier} className={`flex min-h-[560px] flex-col rounded-2xl border p-7 text-white shadow-xl md:min-h-[640px] xl:min-h-[720px] ${plan.tier === 'pro' ? 'subscription-pro-gradient border-[#e4cf96]' : 'border-[#3b3b3b] bg-gradient-to-b from-[#222222] to-[#191919]'}`}>
                <div>
                  <p className={`text-xs font-semibold uppercase tracking-[0.2em] ${plan.tier === 'pro' ? 'text-[#14232c]' : 'text-slate-300'}`}>{plan.tier === 'pro' ? 'Pro' : 'Free'}</p>
                  <h2 className={`mt-5 font-serif text-3xl font-semibold ${plan.tier === 'pro' ? 'text-[#14232c]' : 'text-white'}`}>{plan.name}</h2>
                  <p className={`mt-2 text-base ${plan.tier === 'pro' ? 'text-slate-700' : 'text-slate-300'}`}>{plan.tier === 'free' ? 'A clear starting point for practice.' : 'Independent access to advanced practice areas.'}</p>
                </div>
                {isCurrent ? (
                  <div className={`mt-6 rounded-full border px-5 py-3 text-center text-sm font-semibold ${plan.tier === 'pro' ? 'border-[#e4cf96]/70 bg-white/60 text-[#14232c]' : 'border-white/15 text-slate-300'}`}>
                    Your current plan
                  </div>
                ) : plan.tier === 'pro' ? (
                  <Link href="/#contact" className="mt-6 flex min-h-12 items-center justify-center gap-2 rounded-full bg-[#d4bd82] px-5 text-sm font-semibold text-[#14232c] transition hover:bg-[#e4cf96]">
                    Request Pro access <ArrowRight className="h-4 w-4" />
                  </Link>
                ) : null}
                <p className="mt-8 text-3xl font-semibold text-[#e4cf96]">
                  {priceLabel}
                </p>
                <p className="mt-2 text-sm text-slate-300">Includes Levels {displayedLevels.join(', ')}</p>
                <ul className="mt-7 space-y-4 text-base text-slate-100">
                  {displayedFeatures.map((feature) => <li key={feature} className="flex gap-3"><Check className="mt-0.5 h-4 w-4 shrink-0 text-[#d4bd82]" />{feature}</li>)}
                </ul>
                {plan.tier === 'pro' ? (
                  <p className="mt-auto border-t border-white/20 pt-5 text-xs leading-5 text-slate-300">No payment provider is connected. Upgrade requests are handled by an authorised administrator; no payment or card information is collected.</p>
                ) : (
                  <p className="mt-auto border-t border-white/10 pt-5 text-xs leading-5 text-slate-400">Start practicing at no cost with Levels 1 and 2.</p>
                )}
              </article>
            );
          })}
          {!plans && <p className="text-sm text-slate-600">{loading ? 'Loading plan details…' : 'Plan details are unavailable.'}</p>}
        </section>

        <section className="rounded-2xl border border-[#e3e5e5] bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-serif text-xl font-semibold">Your subscription</h2>
              {loading ? <p className="mt-2 text-sm text-slate-600">Loading current access…</p> : (
                <p className="mt-2 text-sm text-slate-600">
                  {subscription ? `Courtly ${subscription.tier.toUpperCase()} · ${subscription.status}` : 'Sign in to view your account plan; visitors can review the Free and Pro options.'}
                  {subscription?.expires_at ? ` · Expires ${new Date(subscription.expires_at).toLocaleDateString()}` : ''}
                </p>
              )}
              {subscription?.demo_all_levels && <p className="mt-2 text-xs text-[#806522]">Demonstration access is enabled. This is not a paid subscription.</p>}
            </div>
            {!isAuthenticated && <Button className="bg-[#142a33] text-white hover:bg-[#203d47]" onClick={() => openAuthModal('login')}>Sign in</Button>}
          </div>
          {subscription?.status === 'expired' && <p className="mt-4 text-sm text-slate-600">Your Pro term has ended. New hearings use Free access; active hearings and historical reports remain available.</p>}
          {plans?.demo_activation_available && currentUser?.role === 'administrator' && subscription?.tier !== 'pro' && (
            <div className="mt-5 rounded-lg border border-[#b89a56]/30 bg-[#fbfaf7] p-4">
              <p className="flex items-center gap-2 text-sm font-medium text-[#806522]"><ShieldCheck className="h-4 w-4" /> Demonstration only</p>
              <p className="mt-1 text-xs text-slate-600">An administrator can activate a time-limited Pro demonstration for their own account. No money is collected.</p>
              <Button className="mt-3" variant="outline" disabled={saving} onClick={() => void activateDemo()}>{saving ? 'Activating…' : 'Activate demo Pro access'}</Button>
            </div>
          )}
          {currentUser?.role === 'administrator' && (
            <form onSubmit={(event) => void assign(event)} className="mt-5 grid gap-3 border-t border-[#e3e5e5] pt-5 sm:grid-cols-4">
              <label className="text-xs text-slate-600">Account user ID<input value={targetUserId} onChange={(event) => setTargetUserId(event.target.value)} inputMode="numeric" className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-[#141719]" required /></label>
              <label className="text-xs text-slate-600">Plan<select value={assignedTier} onChange={(event) => setAssignedTier(event.target.value as 'free' | 'pro')} className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-[#141719]"><option value="free">Free</option><option value="pro">Pro</option></select></label>
              <label className="text-xs text-slate-600">Duration in days<input value={activeDays} onChange={(event) => setActiveDays(event.target.value)} type="number" min="1" max="3650" className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-[#141719]" required /></label>
              <Button type="submit" disabled={saving} className="self-end">{saving ? 'Saving…' : 'Assign plan'}</Button>
            </form>
          )}
          {(actionError || error) && <p role="alert" className="mt-4 text-sm text-red-700">{actionError || error}</p>}
        </section>

        <div className="flex flex-wrap gap-3">
          <Link href="/dashboard"><Button variant="outline" className="border-slate-300 text-[#142a33]">Back to dashboard</Button></Link>
          <Link href="/dashboard"><Button className="bg-[#d4bd82] text-[#0d1820] hover:bg-[#e4cf96]">Explore practice areas <ArrowRight className="ml-2 h-4 w-4" /></Button></Link>
        </div>
        {!loading && !plans?.payment_provider_enabled && <p className="text-xs text-slate-500">Payment processing is not active in this environment.</p>}
      </div>
    </main>
  );
}
