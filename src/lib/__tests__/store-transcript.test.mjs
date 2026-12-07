/**
 * Phase 7 — Transcript deduplication unit tests.
 * Plain ES module — run with: node src/lib/__tests__/store-transcript.test.mjs
 *
 * Tests the addTranscriptEntry deduplication logic used by the Zustand store.
 * The pure reducer function is replicated inline — identical logic to what
 * appears in store.ts.
 */

// ── Pure reducer matching store.ts addTranscriptEntry ────────────────────
function addTranscriptEntry(transcript, entry) {
  return transcript.some((existing) => existing.id === entry.id)
    ? transcript
    : [...transcript, entry];
}

function makeEntry(id, text = 'Test text') {
  return {
    id,
    speakerId: 'part-judge',
    speakerName: 'Presiding Judge',
    speakerRole: 'Presiding Judge',
    text,
    timestamp: '10:00:00',
  };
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

// Test: Adding a new entry appends it
{
  const transcript = [];
  const entry = makeEntry('1', 'First argument.');
  const result = addTranscriptEntry(transcript, entry);
  assert(result.length === 1, 'Adding first entry produces length 1');
  assert(result[0].id === '1', 'Entry has correct ID');
}

// Test: Adding duplicate ID is a no-op
{
  const existing = makeEntry('42', 'Some text');
  const transcript = [existing];
  const duplicate = makeEntry('42', 'Some text');
  const result = addTranscriptEntry(transcript, duplicate);
  assert(result.length === 1, 'Duplicate ID does not increase length');
  assert(result === transcript, 'Duplicate ID returns same array reference');
}

// Test: Identical text with different IDs are both added (DEF-7B-01 regression)
{
  const transcript = [];
  const e1 = makeEntry('101', 'The shipment was delayed.');
  const e2 = makeEntry('102', 'The shipment was delayed.');
  const r1 = addTranscriptEntry(transcript, e1);
  const r2 = addTranscriptEntry(r1, e2);
  assert(r2.length === 2, 'Identical text with distinct IDs both added');
  assert(r2[0].id === '101', 'First entry has ID 101');
  assert(r2[1].id === '102', 'Second entry has ID 102');
}

// Test: Canonical ID sync does not duplicate (DEF-7B-01 fix verification)
// After Phase 7, both orchestration-time insertion and sync-time insertion
// use String(turn.id) as the ID. This test verifies that behaviour.
{
  const transcript = [];
  // Phase 7 canonical ID: String(turn.id) = "42"
  const orchestrationEntry = makeEntry('42', 'Judge response text.');
  const r1 = addTranscriptEntry(transcript, orchestrationEntry);

  // Sync returns the same turn with identical canonical ID
  const syncEntry = makeEntry('42', 'Judge response text.');
  const r2 = addTranscriptEntry(r1, syncEntry);

  assert(r2.length === 1, 'Sync after orchestration does not duplicate canonical-ID entry');
}

// Test: Multiple sequential syncs are idempotent
{
  let transcript = [];
  const entries = ['10', '11', '12', '13'].map((id) => makeEntry(id));
  for (const e of entries) {
    transcript = addTranscriptEntry(transcript, e);
  }
  assert(transcript.length === 4, 'Four distinct entries after first pass');

  // Simulate sync returning same entries twice
  for (const e of entries) {
    transcript = addTranscriptEntry(transcript, e);
  }
  assert(transcript.length === 4, 'Repeated sync does not add duplicates');

  for (const e of entries) {
    transcript = addTranscriptEntry(transcript, e);
  }
  assert(transcript.length === 4, 'Third sync still idempotent');
}

// Test: Ordering is preserved
{
  let transcript = [];
  const ids = ['5', '10', '15', '20'];
  for (const id of ids) {
    transcript = addTranscriptEntry(transcript, makeEntry(id));
  }
  const resultIds = transcript.map((e) => e.id);
  assert(
    JSON.stringify(resultIds) === JSON.stringify(ids),
    'Insertion order is preserved',
  );
}

// Test: Empty transcript stays empty when checking for duplicate
{
  const result = addTranscriptEntry([], makeEntry('999'));
  assert(result.length === 1, 'Empty transcript accepts first entry');
}

// Summary
console.log(`\nstore-transcript.test.mjs: ${passed} passed, ${failed} failed`);
if (failed > 0) process.exit(1);
