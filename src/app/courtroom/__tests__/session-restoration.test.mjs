import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { classifySessionRestoration, hasInitialJudgeInstruction, isActiveSessionId, retainOwnedSession, shouldBeginInitialHearing, uniqueTranscriptInOrder } from '../session-restoration.mjs';

const source = (relativePath) => readFileSync(fileURLToPath(new URL(relativePath, import.meta.url)), 'utf8');

const active = { id: '44', userId: '7', status: 'active', currentStageIndex: 1 };

test('direct courtroom navigation resumes an owned active session with saved progress', () => {
  assert.equal(classifySessionRestoration({ session: active, userId: '7' }), 'resume');
});

test('returning from the docket resumes a saved active-hearing marker', () => {
  assert.equal(classifySessionRestoration({
    session: { ...active, currentStageIndex: 0 }, userId: 7, activeMarker: true,
  }), 'resume');
});

test('new session remains at docket until hearing has started', () => {
  assert.equal(classifySessionRestoration({
    session: { ...active, currentStageIndex: 0 }, userId: '7',
  }), 'docket');
});

test('a fresh Stage 0 hearing begins after its active marker is restored', () => {
  const session = { ...active, currentStageIndex: 0 };
  assert.equal(classifySessionRestoration({ session, userId: '7' }), 'docket');
  assert.equal(classifySessionRestoration({ session, userId: '7', activeMarker: true }), 'resume');
  assert.equal(shouldBeginInitialHearing({ session, activeMarker: false, transcriptLength: 0 }), false);
  assert.equal(shouldBeginInitialHearing({ session, activeMarker: true, transcriptLength: 0 }), true);
  assert.equal(shouldBeginInitialHearing({ session: { ...session, status: 'completed' }, activeMarker: true }), false);
  assert.equal(shouldBeginInitialHearing({ session, activeMarker: true, transcriptLength: 1 }), false);
  const page = source('../page.tsx');
  assert.match(page, /Start a new Stage 0 hearing only after the owner-validated session/);
  const beginEffect = page.match(/Start a new Stage 0 hearing only after the owner-validated session[\s\S]*?\}, \[/)?.[0];
  assert.ok(beginEffect, 'initial hearing effect should be present');
  assert.match(beginEffect, /!isCourtroomActive/);
  assert.match(beginEffect, /isRestorationPending/);
  assert.match(beginEffect, /shouldBeginInitialHearing\(/);
  assert.match(page, /setTimeout\(\(\) => beginInitialHearing\(sessionId\), 0\)/);
});

test('a begin response must contain a non-empty Judge instruction before the UI accepts it', () => {
  assert.equal(hasInitialJudgeInstruction({ turns_generated: [] }), false);
  assert.equal(hasInitialJudgeInstruction({ turns_generated: [{ speaker_type: 'opposing_counsel', text: 'Counsel response' }] }), false);
  assert.equal(hasInitialJudgeInstruction({ turns_generated: [{ speaker_type: 'judge', text: 'Please state your appearances.' }] }), true);
});

test('expired or invalid and wrong-owner sessions are rejected; completed sessions do not resume', () => {
  assert.equal(classifySessionRestoration({ session: null, userId: '7', activeMarker: true }), 'invalid');
  assert.equal(classifySessionRestoration({ session: active, userId: '8', activeMarker: true }), 'invalid');
  assert.equal(classifySessionRestoration({ session: { ...active, status: 'completed' }, userId: '7' }), 'completed');
});

test('an early-evaluation retry restores the locked transcript without reopening the Judge turn', () => {
  const pending = { ...active, status: 'active', earlyEvaluationPending: true };
  assert.equal(classifySessionRestoration({ session: pending, userId: '7', transcriptLength: 4 }), 'resume');
  assert.equal(shouldBeginInitialHearing({ session: pending, activeMarker: true, transcriptLength: 4 }), false);
  const page = source('../page.tsx');
  assert.match(page, /setIsEarlyEvaluationPending\(Boolean\(restoredSession\.earlyEvaluationPending\)\)/);
  assert.match(page, /isEarlyEvaluationPending \? 'Retry Evaluation'/);
});

test('auth refresh retains a persisted active guest session only for its validated owner', () => {
  const persistedGuest = { ...active, isGuestSession: true };
  assert.equal(retainOwnedSession({
    user: { id: 7, role: 'guest' }, activeSession: persistedGuest,
  }), persistedGuest);
  assert.equal(retainOwnedSession({
    user: { id: 8, role: 'guest' }, activeSession: persistedGuest,
  }), null);
});

test('starting another session clears the previous hearing completion lock', () => {
  const page = source('../page.tsx');
  assert.match(page, /return <CourtroomSession key=\{activeBackendSessionId == null \? 'no-session' : String\(activeBackendSessionId\)\} \/>/);
  assert.match(page, /function CourtroomSession\(\)/);
});

test('restored transcript keeps server order and removes duplicate turn ids', () => {
  const turns = [
    { id: '1', speakerId: 'part-student' },
    { id: '2', speakerId: 'part-judge' },
    { id: '3', speakerId: 'part-opp-counsel' },
    { id: '4', speakerId: 'part-witness' },
    { id: '2', speakerId: 'part-judge' },
  ];
  assert.deepEqual(uniqueTranscriptInOrder(turns), turns.slice(0, 4));
});

test('late responses are accepted only for the currently active live or guest session', () => {
  assert.equal(isActiveSessionId('44', '44', null), true);
  assert.equal(isActiveSessionId('44', null, '44'), true);
  assert.equal(isActiveSessionId('44', '45', null), false);
  assert.equal(isActiveSessionId(null, '44', null), false);
});

test('real store persists the session pointer and active-hearing marker, not auth state', () => {
  const store = source('../../../lib/store.ts');
  assert.match(store, /partialize: \(state\) => USE_MOCKS && !state\.isGuestMode/);
  assert.match(store, /activeSession: state\.activeSession/);
  assert.match(store, /isCourtroomActive: state\.isCourtroomActive/);
  assert.match(store, /activeSession: merged\.activeSession \|\| null/);
});

test('dashboard resumes a verified guest session without creating or resetting it', () => {
  const dashboard = source('../../dashboard/page.tsx');
  assert.match(dashboard, /const resumableGuestSession = guestSession\?\.id/);
  assert.match(dashboard, /resolveResumableGuestSession\([\s\S]*?courtroomService\.getSession\(id\)/);
  assert.match(dashboard, /setActiveSession\(verifiedSession\)[\s\S]*?router\.push\('\/courtroom'\)[\s\S]*?return;/);
  assert.match(dashboard, /guestSessionNeedsReplacement = true/);
  assert.match(dashboard, /guestSessionNeedsReplacement\) \{/);
});
