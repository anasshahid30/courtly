import test from 'node:test';
import assert from 'node:assert/strict';
import { classifyPrivateClientUtterance } from '../client-consultation-intent.mjs';

test('explicit private client requests open consultation instead of the public courtroom route', () => {
  assert.deepEqual(classifyPrivateClientUtterance('Your Honour, I would like to consult my client.'), { kind: 'open' });
  assert.deepEqual(classifyPrivateClientUtterance('May I speak with my client?'), { kind: 'open' });
});

test('explicit questions directed to the client become private consultation drafts', () => {
  assert.deepEqual(classifyPrivateClientUtterance('Ask my client whether we should accept a settlement.'), {
    kind: 'question', question: 'whether we should accept a settlement.',
  });
  assert.deepEqual(classifyPrivateClientUtterance('My client, what happened after delivery?'), {
    kind: 'question', question: 'what happened after delivery?',
  });
});

test('ordinary advocacy and client testimony requests remain public courtroom submissions', () => {
  assert.equal(classifyPrivateClientUtterance('The claimant seeks relief for delayed delivery.'), null);
  assert.equal(classifyPrivateClientUtterance('Your Honour, I would like to call my client to testify.'), null);
});
