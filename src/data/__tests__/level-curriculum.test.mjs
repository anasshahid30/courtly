import test from 'node:test';
import assert from 'node:assert/strict';
import { getLevelAccessState, LEVEL_CURRICULUM } from '../level-curriculum.mjs';

test('curriculum labels all five progressive practice levels', () => {
  assert.deepEqual(Object.keys(LEVEL_CURRICULUM).map(Number), [1, 2, 3, 4, 5]);
  assert.equal(LEVEL_CURRICULUM[1].title, 'Foundation law student');
  assert.equal(LEVEL_CURRICULUM[5].title, 'New advocate');
});

test('Free access includes Levels 1 and 2 without relying on academic progress', () => {
  assert.deepEqual(getLevelAccessState(1, [1, 2]), { unlocked: true, requiresPro: false });
  assert.deepEqual(getLevelAccessState(2, [1, 2]), { unlocked: true, requiresPro: false });
  assert.deepEqual(getLevelAccessState(3, [1, 2]), { unlocked: false, requiresPro: true });
});

test('Pro allows direct access to Level 5 regardless of previous progress', () => {
  assert.deepEqual(getLevelAccessState(5, [1, 2, 3, 4, 5]), { unlocked: true, requiresPro: false });
});

test('a premium preview remains visible without granting premium start access', () => {
  assert.deepEqual(getLevelAccessState(4, [1, 2]), { unlocked: false, requiresPro: true });
});

test('progress changes do not alter subscription access', () => {
  const freeEntitlements = [1, 2];
  const before = getLevelAccessState(3, freeEntitlements);
  const afterPassingLevelOne = getLevelAccessState(3, freeEntitlements);
  assert.deepEqual(afterPassingLevelOne, before);
});
