import test from 'node:test';
import assert from 'node:assert/strict';
import {
  COURTLY_LEGAL_SCOPE_NOTICE,
  COURTLY_PRODUCT_JURISDICTION,
  COURTLY_PRACTICE_DOMAIN,
  COURTLY_STUDENT_EXPERIENCE_LEVELS,
  normalizeStudentExperienceLevel,
} from '../product-profile.mjs';

test('sets Pakistan business and commercial law product focus without asserting case law', () => {
  assert.equal(COURTLY_PRODUCT_JURISDICTION, 'Pakistan');
  assert.equal(COURTLY_PRACTICE_DOMAIN, 'Business and Commercial Law');
  assert.match(COURTLY_LEGAL_SCOPE_NOTICE, /fictional cases may not assign national law/iu);
  assert.match(COURTLY_LEGAL_SCOPE_NOTICE, /verified source is supplied/iu);
});

test('maps older professional rank labels to student experience language', () => {
  assert.equal(normalizeStudentExperienceLevel('Junior Associate'), COURTLY_STUDENT_EXPERIENCE_LEVELS[0]);
  assert.equal(normalizeStudentExperienceLevel('Third Year'), COURTLY_STUDENT_EXPERIENCE_LEVELS[1]);
  assert.equal(normalizeStudentExperienceLevel('Trial Attorney'), COURTLY_STUDENT_EXPERIENCE_LEVELS[2]);
  assert.equal(normalizeStudentExperienceLevel('Partner'), COURTLY_STUDENT_EXPERIENCE_LEVELS[3]);
});
