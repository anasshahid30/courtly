import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const page = readFileSync(new URL('../page.tsx', import.meta.url), 'utf8');

test('client controls stay inside the courtroom and the camera remains mounted independently', () => {
  assert.match(page, /Consult Client/);
  // The call-the-client-representative control (renamed "Call representative" in
  // the courtroom redesign) must still trigger an in-courtroom submission to
  // call the client, not navigate away.
  assert.match(page, /Call representative/);
  assert.match(page, /triggerStudentSubmission\('Your Honour, I would like to call my client to testify\.'\)/);
  assert.match(page, /<PrivateClientConsultationPanel[\s\S]*?open=\{clientConsultationOpen\}/);
  assert.doesNotMatch(page, /router\.push\('\/client-consultation'\)/);
  assert.match(page, /<PresentationAnalysis[\s\S]*?cameraAllowed=\{isCourtroomActive && !isSessionCompleted\}/);
  assert.match(page, /const privateRequest = classifyPrivateClientUtterance\(transcript\);[\s\S]*?setClientConsultationOpen\(true\);[\s\S]*?return;/);
});

test('private panel uses the separate client consultation endpoint and labels private history', () => {
  const panel = readFileSync(new URL('../../../components/courtroom/PrivateClientConsultationPanel.tsx', import.meta.url), 'utf8');
  assert.match(panel, /httpClientConsultationService\.get\(sessionId\)/);
  assert.match(panel, /httpClientConsultationService\.ask\(sessionId/);
  assert.match(panel, /outside the public courtroom transcript/);
  assert.doesNotMatch(panel, /httpCourtroomService\.createTurn|addTranscriptEntry/);
});
