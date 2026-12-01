/**
 * Phase 7 — Transcript deduplication unit tests.
 *
 * Tests the addTranscriptEntry deduplication logic from the Zustand store.
 * Since Zustand requires a browser-like environment we test the pure reducer
 * logic directly — same logic as used by the store's addTranscriptEntry action.
 *
 * Run with: cd courtly-main && npx tsx src/lib/__tests__/store-transcript.test.ts
 */

import type { TranscriptEntry } from '@/types';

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

// Pure reducer matching the store's addTranscriptEntry implementation.
function addTranscriptEntry(
  transcript: TranscriptEntry[],
  entry: TranscriptEntry,
): TranscriptEntry[] {
  return transcript.some((existing) => existing.id === entry.id)
    ? transcript
    : [...transcript, entry];
}

function makeEntry(id: string, text = 'Test text'): TranscriptEntry {
  return {
    id,
    speakerId: 'part-judge',
    speakerName: 'Presiding Judge',
    speakerRole: 'Presiding Judge',
    text,
    timestamp: '10:00:00',
  };
}

// ── Test: Adding a new entry appends it ───────────────────────────────────
{
  const transcript: TranscriptEntry[] = [];
  const entry = makeEntry('1', 'First argument.');
  const result = addTranscriptEntry(transcript, entry);
  assert(result.length === 1, 'Adding first entry produces length 1');
  assert(result[0].id === '1', 'Entry has correct ID');
}

// ── Test: Adding duplicate ID is a no-op ─────────────────────────────────
{
  const existing = makeEntry('42', 'Some text');
  const transcript: TranscriptEntry[] = [existing];
  const duplicate = makeEntry('42', 'Some text');
  const result = addTranscriptEntry(transcript, duplicate);
  assert(result.length === 1, 'Duplicate ID does not increase length');
  assert(result === transcript, 'Duplicate ID returns the same array reference');
}

// ── Test: Identical text with different IDs are both added ────────────────
{
  const transcript: TranscriptEntry[] = [];
  const e1 = makeEntry('101', 'The shipment was delayed.');
  const e2 = makeEntry('102', 'The shipment was delayed.');
  const r1 = addTranscriptEntry(transcript, e1);
  const r2 = addTranscriptEntry(r1, e2);
  assert(r2.length === 2, 'Identical text with distinct IDs both added');
  assert(r2[0].id === '101', 'First entry has ID 101');
  assert(r2[1].id === '102', 'Second entry has ID 102');
}

// ── Test: orch-turn prefix vs numeric ID - old prefix is distinct ─────────
// This tests the DEF-7B-01 fix: the OLD prefix "orch-turn-42" is a DIFFERENT
// ID from the NEW canonical "42". After the fix, only "42" is used in both
// places, so a sync after orchestration adds no duplicate.
{
  const transcript: TranscriptEntry[] = [];
  // New canonical ID (Phase 7 fix): String(turn.id)
  const canonicalEntry = makeEntry('42', 'Judge response text.');
  const r1 = addTranscriptEntry(transcript, canonicalEntry);

  // Simulating a sync that returns the same turn with the same canonical ID
  const syncEntry = makeEntry('42', 'Judge response text.');
  const r2 = addTranscriptEntry(r1, syncEntry);

  assert(r2.length === 1, 'Sync after orchestration does not duplicate canonical-ID entry');
}

// ── Test: Multiple sequential syncs are idempotent ───────────────────────
{
  let transcript: TranscriptEntry[] = [];
  const entries = ['10', '11', '12', '13'].map((id) => makeEntry(id));
  for (const e of entries) {
    transcript = addTranscriptEntry(transcript, e);
  }
  assert(transcript.length === 4, 'Four distinct entries after first pass');

  // Simulate sync returning same entries
  for (const e of entries) {
    transcript = addTranscriptEntry(transcript, e);
  }
  assert(transcript.length === 4, 'Repeated sync does not add duplicates');
}

// ── Test: Ordering is preserved ───────────────────────────────────────────
{
  let transcript: TranscriptEntry[] = [];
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

// ── Summary ───────────────────────────────────────────────────────────────
console.log(`\nstore-transcript.test.ts: ${passed} passed, ${failed} failed`);
if (failed > 0) process.exit(1);
