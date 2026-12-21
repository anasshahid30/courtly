import assert from 'node:assert/strict';
import test from 'node:test';
import { resolveResumableGuestSession } from '../guest-session-launch.mjs';

test('reuses an active token-bound guest session', async () => {
  const session = { id: '8', isGuestSession: true, status: 'active' };
  const result = await resolveResumableGuestSession(session, async (id) => ({
    id,
    status: 'active',
    currentStageIndex: 2,
  }));

  assert.deepEqual(result, {
    id: '8', isGuestSession: true, status: 'active', currentStageIndex: 2,
  });
});

test('does not reuse a completed guest session', async () => {
  const result = await resolveResumableGuestSession(
    { id: '8', isGuestSession: true },
    async () => ({ id: '8', status: 'completed' }),
  );

  assert.equal(result, null);
});

test('treats a missing or expired token-bound session as non-resumable', async () => {
  const result = await resolveResumableGuestSession(
    { id: '8', isGuestSession: true },
    async () => null,
  );

  assert.equal(result, null);
});
