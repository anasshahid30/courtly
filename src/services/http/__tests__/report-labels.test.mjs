import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import {
  getCaseDisplayTitle,
  getCriterionChartLabel,
  getCriterionDisplayName,
} from '../report-labels.mjs';

test('Level 1 reports use the professional case title and readable rubric names', () => {
  assert.equal(getCaseDisplayTitle('contract_breach_demo'), 'Nova Systems v. Solis Logistics');
  assert.equal(getCriterionDisplayName('knowing_when_not_to_fight'), 'Knowing When Not to Fight');
  assert.equal(getCriterionDisplayName('evidence_handling'), 'Evidence Handling');
  assert.equal(getCriterionChartLabel('anticipating_counter_moves'), 'Countermoves');
});

test('evaluation report displays the actual criterion count with responsive bar and radar charts', () => {
  const pagePath = fileURLToPath(new URL('../../../app/performance/page.tsx', import.meta.url));
  const page = readFileSync(pagePath, 'utf8');
  assert.match(page, /\(selectedReport\.skillScores \|\| selectedReport\.skills \|\| \[\]\)\.length\} criteria/);
  assert.match(page, /BarChart data=\{criterionChartData\} layout="vertical"/);
  assert.match(page, /YAxis type="category" dataKey="skill" width=\{105\}/);
  assert.match(page, /RadarChart/);
  assert.match(page, /PolarRadiusAxis/);
  assert.match(page, /connectNulls=\{false\}/);
  assert.match(page, /No compatible previous assessment/);
  assert.match(page, /The chart includes only criteria with supported numeric scores/);
  assert.match(page, /early evaluation does not award level progression/);
  assert.match(page, /Assessment coverage:/);
  assert.match(page, /AI assessment unavailable/);
  assert.match(page, /score\.score === null/);
  assert.doesNotMatch(page, /score\.score\s*\?\?\s*0/);
  assert.match(page, /Detailed Criterion Feedback/);
  assert.match(page, /data-testid="overall-score-indicator"/);
  assert.match(page, /formatReportPercentage/);
  assert.match(page, /Coaching feedback:/);
});

test('session report adapter keeps the criterion code for compact chart labels', async () => {
  const adapterPath = fileURLToPath(new URL('../adapters.ts', import.meta.url));
  const adapter = readFileSync(adapterPath, 'utf8');
  assert.match(adapter, /skillCategory: cs\.criterion_code/);
  assert.match(adapter, /getCaseDisplayTitle\(data\.case_slug\)/);
  assert.match(adapter, /getCriterionDisplayName\(cs\.criterion_code\)/);
  assert.match(adapter, /assessmentStatus: cs\.assessment_status/);
  assert.match(adapter, /description: cs\.explanation/);
  assert.match(adapter, /feedback: cs\.feedback/);
  assert.match(adapter, /assessmentCoverage: data\.assessment_coverage/);
  assert.match(adapter, /const assessmentFeedback = buildAssessmentFeedback\(skills\)/);
  assert.match(adapter, /strengths: assessmentFeedback\.strengths/);
  assert.match(adapter, /improvements: assessmentFeedback\.improvements/);
});
