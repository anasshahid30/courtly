import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (path) => readFileSync(new URL(`../../../${path}`, import.meta.url), 'utf8');

test('logout clears hearing content and records of the previous account', () => {
  const source = read('src/lib/store.ts');
  const body = source.slice(source.indexOf('clearAuthSession: () => set({'), source.indexOf('setGuestMode: (isGuest) => set'));
  for (const field of ['liveTranscript: []', 'recordedObjections: []', 'activeCaseFile: null', 'certificates: []', 'recentRuling: null', 'selectedEvidenceItem: null', 'activeSession: null']) {
    assert.ok(body.includes(field), `clearAuthSession must reset ${field}`);
  }
});

test('the CSP keeps scripts nonce-bound and limits development sources to development', () => {
  const source = read('src/proxy.ts');
  assert.match(source, /'nonce-\$\{nonce\}' 'strict-dynamic' 'wasm-unsafe-eval'\$\{development \? " 'unsafe-eval'" : ''\}/);
  assert.doesNotMatch(source.match(/`script-src[^`]*`/)[0], /unsafe-inline/);
  assert.match(source, /development \? \['ws:\/\/localhost:3000'/);
  assert.match(source, /httpsDeployment \? \[\] : \[/);
  for (const directive of ["object-src 'none'", "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'"]) {
    assert.ok(source.includes(directive));
  }
});

test('the server does not advertise its framework and static files are not sniffed', () => {
  const source = read('next.config.ts');
  assert.match(source, /poweredByHeader: false/);
  assert.match(source, /X-Content-Type-Options/);
});
