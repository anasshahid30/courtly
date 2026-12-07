/**
 * Phase 7 — Frontend unit tests for the HTTP API client.
 *
 * These tests run with `npx tsx` (a plain TypeScript runner, already resolvable
 * via Next.js's installed dependencies) so they require no additional framework.
 * Run with: cd courtly-main && npx tsx src/services/http/__tests__/client.test.ts
 *
 * Tests:
 *   1. isTimeoutError correctly identifies our sentinel error name.
 *   2. isTimeoutError returns false for ordinary errors.
 *   3. isTimeoutError returns false for DOMException AbortError.
 *   4. COURTLY_TIMEOUT_ERROR constant matches the expected sentinel name.
 */

import { isTimeoutError, COURTLY_TIMEOUT_ERROR } from '../client';

let passed = 0;
let failed = 0;

function assert(condition: boolean, label: string): void {
  if (condition) {
    console.log(`  ✓ ${label}`);
    passed++;
  } else {
    console.error(`  ✗ FAIL: ${label}`);
    failed++;
  }
}

// ── Test 1: isTimeoutError with sentinel name ─────────────────────────────
{
  const timeoutErr = new Error('Request timed out');
  timeoutErr.name = COURTLY_TIMEOUT_ERROR;
  assert(isTimeoutError(timeoutErr), 'isTimeoutError returns true for sentinel-named Error');
}

// ── Test 2: isTimeoutError with ordinary error ────────────────────────────
{
  const ordinaryErr = new Error('Network failure');
  assert(!isTimeoutError(ordinaryErr), 'isTimeoutError returns false for ordinary Error');
}

// ── Test 3: isTimeoutError with AbortError ────────────────────────────────
{
  const abortErr = new DOMException('Aborted', 'AbortError');
  assert(!isTimeoutError(abortErr), 'isTimeoutError returns false for AbortError');
}

// ── Test 4: isTimeoutError with non-Error ─────────────────────────────────
{
  assert(!isTimeoutError('string error'), 'isTimeoutError returns false for string');
  assert(!isTimeoutError(null), 'isTimeoutError returns false for null');
  assert(!isTimeoutError(undefined), 'isTimeoutError returns false for undefined');
}

// ── Test 5: COURTLY_TIMEOUT_ERROR constant ────────────────────────────────
{
  assert(
    typeof COURTLY_TIMEOUT_ERROR === 'string' && COURTLY_TIMEOUT_ERROR.length > 0,
    'COURTLY_TIMEOUT_ERROR is a non-empty string',
  );
  assert(
    COURTLY_TIMEOUT_ERROR === 'CourtroomRequestTimeout',
    'COURTLY_TIMEOUT_ERROR equals "CourtroomRequestTimeout"',
  );
}

// ── Summary ───────────────────────────────────────────────────────────────
console.log(`\nclient.test.ts: ${passed} passed, ${failed} failed`);
if (failed > 0) process.exit(1);
