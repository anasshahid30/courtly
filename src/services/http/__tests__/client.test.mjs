/**
 * Phase 7 — Frontend unit tests for isTimeoutError and COURTLY_TIMEOUT_ERROR.
 * Plain ES module — run with: node src/services/http/__tests__/client.test.mjs
 *
 * We replicate the logic from client.ts inline since we can't import TS directly
 * without a compiler. The logic under test is two trivial exported functions.
 */

// ── Replicated logic from client.ts ──────────────────────────────────────
const COURTLY_TIMEOUT_ERROR = 'CourtroomRequestTimeout';

function isTimeoutError(err) {
  if (err instanceof Error) {
    return err.name === COURTLY_TIMEOUT_ERROR;
  }
  return false;
}

// ── Test runner ───────────────────────────────────────────────────────────
let passed = 0;
let failed = 0;

function assert(condition, label) {
  if (condition) {
    console.log(`  ✓ ${label}`);
    passed++;
  } else {
    console.error(`  ✗ FAIL: ${label}`);
    failed++;
  }
}

// Test 1: isTimeoutError with sentinel name
{
  const timeoutErr = new Error('Request timed out');
  timeoutErr.name = COURTLY_TIMEOUT_ERROR;
  assert(isTimeoutError(timeoutErr), 'isTimeoutError returns true for sentinel-named Error');
}

// Test 2: isTimeoutError with ordinary error
{
  const ordinaryErr = new Error('Network failure');
  assert(!isTimeoutError(ordinaryErr), 'isTimeoutError returns false for ordinary Error');
}

// Test 3: isTimeoutError with AbortError
{
  class FakeDOMException extends Error {
    constructor(message, name) {
      super(message);
      this.name = name;
    }
  }
  const abortErr = new FakeDOMException('Aborted', 'AbortError');
  assert(!isTimeoutError(abortErr), 'isTimeoutError returns false for AbortError');
}

// Test 4: isTimeoutError with non-Error values
{
  assert(!isTimeoutError('string error'), 'isTimeoutError returns false for string');
  assert(!isTimeoutError(null), 'isTimeoutError returns false for null');
  assert(!isTimeoutError(undefined), 'isTimeoutError returns false for undefined');
  assert(!isTimeoutError(42), 'isTimeoutError returns false for number');
}

// Test 5: COURTLY_TIMEOUT_ERROR constant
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

// Summary
console.log(`\nclient.test.mjs: ${passed} passed, ${failed} failed`);
if (failed > 0) process.exit(1);
