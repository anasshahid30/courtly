'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { StudentNavigation } from '@/components/layout/StudentNavigation';
import { useAppStore } from '@/lib/store';
import { httpAuthService } from '@/services/http/auth';
import { httpSubscriptionService } from '@/services/http/subscription';
import type { CourtlySubscription } from '@/services/interfaces';

export default function ProfilePage() {
  const { currentUser, isAuthenticated, isGuestMode, isAuthInitialized, openAuthModal, setCurrentUser, isVoiceMode, setVoiceMode, speechSynthesisEnabled, setSpeechSynthesisEnabled } = useAppStore();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [subscription, setSubscription] = useState<CourtlySubscription | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const isAdmin = currentUser.role === 'administrator';

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) return;
      setFullName(currentUser.fullName || '');
      setEmail(currentUser.email || '');
    });
    return () => { active = false; };
  }, [currentUser.fullName, currentUser.email]);
  useEffect(() => {
    if (!isAuthenticated || isGuestMode) return;
    let active = true;
    httpSubscriptionService.getCurrent().then((data) => { if (active) setSubscription(data); }).catch(() => { if (active) setSubscription(null); });
    return () => { active = false; };
  }, [isAuthenticated, isGuestMode, currentUser.id]);

  const saveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setError(null); setNotice(null); setSavingProfile(true);
    try {
      const updated = await httpAuthService.updateProfile({ fullName: fullName.trim(), email: email.trim() });
      setCurrentUser(updated); setNotice('Profile changes were saved to your account.');
    } catch (saveError) { setError(saveError instanceof Error ? saveError.message : 'Profile changes could not be saved.'); }
    finally { setSavingProfile(false); }
  };

  const savePassword = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setError(null); setNotice(null); setSavingPassword(true);
    try {
      await httpAuthService.changePassword(currentPassword, newPassword);
      setCurrentPassword(''); setNewPassword(''); setNotice('Password changed. You are still signed in here; every other session was signed out.');
    } catch (saveError) { setError(saveError instanceof Error ? saveError.message : 'Password could not be changed.'); }
    finally { setSavingPassword(false); }
  };

  if (!isAuthInitialized) return <main className="mx-auto max-w-6xl p-8">Checking your account…</main>;
  if (!isAuthenticated || isGuestMode) return <main className="mx-auto max-w-5xl space-y-5 px-4 py-16 text-center"><h1 className="font-serif text-3xl">Profile and settings</h1><p className="text-muted-foreground">Sign in to view and edit the personal account details stored by Courtly.</p><Button onClick={() => openAuthModal('login')}>Student login</Button></main>;

  return <main className="mx-auto min-h-screen max-w-5xl space-y-6 px-4 py-8 text-foreground sm:px-6">
    <header><p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">Account</p><h1 className="mt-2 font-serif text-3xl">Profile and settings</h1><p className="mt-1 text-sm text-muted-foreground">Personal fields and password changes are saved by the backend. Audio settings are saved in this browser profile.</p></header>
    <StudentNavigation administrator={isAdmin} />
    {error && <p role="alert" className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive">{error}</p>}
    {notice && <p role="status" className="rounded-lg border border-emerald-500/30 p-3 text-sm">{notice}</p>}
    <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Personal information</h2><form className="mt-4 grid gap-4 sm:grid-cols-2" onSubmit={(event) => void saveProfile(event)}><label className="text-sm">Full name<Input value={fullName} onChange={(event) => setFullName(event.target.value)} maxLength={120} required className="mt-1" /></label><label className="text-sm">Email<Input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required className="mt-1" /></label><div className="text-sm"><p>Current account role</p><p className="mt-1 rounded-md bg-muted px-3 py-2">{currentUser.role}</p></div><div className="text-sm"><p>Current subscription</p><p className="mt-1 rounded-md bg-muted px-3 py-2">{subscription ? `${subscription.tier.toUpperCase()} · ${subscription.status}${subscription.source === 'demo' ? ' · demonstration access' : ''}` : 'Subscription status unavailable'}</p></div><div className="sm:col-span-2"><Button type="submit" disabled={savingProfile}>{savingProfile ? 'Saving…' : 'Save profile'}</Button></div></form></section>
    <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Change password</h2><p className="mt-1 text-sm text-muted-foreground">Your existing password is required. New passwords must have at least eight characters.</p><form className="mt-4 grid gap-4 sm:grid-cols-2" onSubmit={(event) => void savePassword(event)}><label className="text-sm">Current password<Input type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required className="mt-1" /></label><label className="text-sm">New password<Input type="password" autoComplete="new-password" minLength={8} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required className="mt-1" /></label><div><Button type="submit" variant="outline" disabled={savingPassword}>{savingPassword ? 'Updating…' : 'Change password'}</Button></div></form></section>
    <section className="rounded-xl border border-border bg-card p-5"><h2 className="font-semibold">Practice preferences</h2><div className="mt-4 grid gap-3 sm:grid-cols-2"><label className="flex items-center justify-between gap-4 rounded-lg border border-border/70 p-3 text-sm">Voice input mode <input type="checkbox" checked={isVoiceMode} onChange={(event) => setVoiceMode(event.target.checked)} /></label><label className="flex items-center justify-between gap-4 rounded-lg border border-border/70 p-3 text-sm">AI speech playback <input type="checkbox" checked={speechSynthesisEnabled} onChange={(event) => setSpeechSynthesisEnabled(event.target.checked)} /></label></div><p className="mt-3 text-xs text-muted-foreground">These preferences are stored locally in this browser. Camera permission is controlled by your browser and is requested only when presentation analysis is enabled.</p><div className="mt-4 rounded-lg bg-muted/40 p-3 text-sm"><p><strong>Product focus:</strong> Business and Commercial Law practice, Pakistan product focus.</p><p className="mt-1 text-muted-foreground">Experience level and personal legal-interest preferences are not currently stored as account fields; Courtly does not display a made-up value.</p></div></section>
  </main>;
}
