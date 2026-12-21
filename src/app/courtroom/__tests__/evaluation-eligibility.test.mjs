import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { calculateEvaluationEligibility } from '../evaluation-eligibility.mjs';

const opening = { speakerId: 'part-judge', stage: '0', text: 'The Court opens this hearing and invites submissions from counsel.' };
const student = { speakerId: 'part-student', text: 'The agreed record shows delivery was late and the goods failed testing.' };
const counsel = { speakerId: 'part-opp-counsel', text: 'The defense disputes materiality and asks the Court to assess proven loss.' };

test('eligibility stays blocked until two student turns and a genuine counsel response are saved', () => {
  assert.deepEqual(calculateEvaluationEligibility([opening]), {
    judgeOpening: true,
    studentSubmissions: 0,
    counselResponses: 0,
    eligible: false,
    missing: ['2 more substantive Student Advocate submissions', 'one substantive Opposing Counsel response'],
  });
  assert.equal(calculateEvaluationEligibility([opening, student, counsel]).eligible, false);
  assert.equal(calculateEvaluationEligibility([opening, student, counsel, student]).eligible, true);
});

test('a failed AI turn retry blocks evaluation without changing the normal participation threshold', () => {
  const turns = [opening, student, counsel, { ...student, text: `${student.text} This second argument adds a new point.` }];
  assert.equal(calculateEvaluationEligibility(turns).eligible, true);
  const pending = calculateEvaluationEligibility(turns, true);
  assert.equal(pending.counselResponses, 1);
  assert.equal(pending.eligible, false);
  assert.ok(pending.missing.includes('the saved argument still needs an AI response retry'));
});

test('short turns and non-counsel AI turns do not satisfy the participation minimums', () => {
  const short = { speakerId: 'part-student', text: 'I submit this.' };
  const judge = { speakerId: 'part-judge', stage: '0', text: 'The Court opens this hearing and invites submissions from counsel.' };
  const status = calculateEvaluationEligibility([judge, short, short, { ...student, speakerId: 'part-witness' }]);
  assert.equal(status.studentSubmissions, 0);
  assert.equal(status.counselResponses, 0);
  assert.equal(status.eligible, false);
});

test('orchestration Judge turns retain their stage so readiness recognizes the saved opening', () => {
  const source = readFileSync(fileURLToPath(new URL('../page.tsx', import.meta.url)), 'utf8');
  assert.match(source, /stage:\s*String\(t\.stage_index\)/);
  const mappedOpening = { speakerId: 'part-judge', stage: String(0), text: opening.text };
  assert.equal(calculateEvaluationEligibility([mappedOpening]).judgeOpening, true);
});
