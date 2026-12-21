import assert from 'node:assert/strict';
import test from 'node:test';
import { readStoredAuthToken, shouldInvalidateAuthToken, writeStoredAuthToken } from '../auth-token-storage.mjs';

function storage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    values,
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  };
}

test('browser authentication secrets are never written to localStorage or sessionStorage', () => {
  const localStorage = storage({ courtly_session_token: 'old-token' });
  const sessionStorage = storage({ courtly_session_token: 'older-token' });
  const owner = { localStorage, sessionStorage };
  writeStoredAuthToken('valid-token', owner);
  assert.equal(localStorage.getItem('courtly_session_token'), null);
  assert.equal(sessionStorage.getItem('courtly_session_token'), null);
  assert.equal(readStoredAuthToken(owner), null);
});

test('legacy browser bearer tokens are removed on migration instead of reused', () => {
  const localStorage = storage();
  const sessionStorage = storage({ courtly_session_token: 'legacy-token' });
  const owner = { localStorage, sessionStorage };
  assert.equal(readStoredAuthToken(owner), null);
  assert.equal(localStorage.getItem('courtly_session_token'), null);
  assert.equal(sessionStorage.getItem('courtly_session_token'), null);
});

test('storage failures do not create a JavaScript-readable token fallback', () => {
  const unavailable = { get localStorage() { throw new Error('blocked'); }, sessionStorage: storage() };
  writeStoredAuthToken('fallback-token', unavailable);
  assert.equal(readStoredAuthToken(unavailable), null);
});

test('only a genuine 401 invalidates account credentials', () => {
  for (const status of [400, 403, 409, 422, 429, 500, 502, 503, 504]) {
    assert.equal(shouldInvalidateAuthToken(status), false, `${status} must preserve the token`);
  }
  assert.equal(shouldInvalidateAuthToken(401), true);
});
