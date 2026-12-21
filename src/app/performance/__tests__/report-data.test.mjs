import test from 'node:test';
import assert from 'node:assert/strict';
import { buildAssessmentFeedback, buildRadarData, buildRadarSegments, COURTLY_CRITERION_CODES, findCompatiblePreviousAttempt, formatReportPercentage } from '../report-data.mjs';

test('overall percentage display rounds to two decimals and keeps unavailable values unscored', () => {
  assert.equal(formatReportPercentage(72.345), '72.35%');
  assert.equal(formatReportPercentage(80), '80%');
  assert.equal(formatReportPercentage(null), '—');
  assert.equal(formatReportPercentage(Number.NaN), '—');
});

test('radar includes all eight official axes in canonical order and preserves missing values as gaps', () => {
  const result = buildRadarData([
    { skillCategory: 'radical_clarity', score: 75 },
    { skillCategory: 'evidence_handling', score: null },
    { skillCategory: 'fact_nuance', score: 0 },
  ]);
  assert.equal(result.length, 8);
  assert.deepEqual(result.map((item) => item.code), COURTLY_CRITERION_CODES);
  assert.equal(result.find((item) => item.code === 'radical_clarity').score, 75);
  assert.equal(result.find((item) => item.code === 'evidence_handling').score, null);
  assert.equal(result.find((item) => item.code === 'fact_nuance').score, 0);
  assert.ok(result.every((item) => item.criterion && item.axisLabel));
});

test('radar normalises scores to the 0-100 scale and rejects non-finite values', () => {
  const result = buildRadarData([
    { skillCategory: 'radical_clarity', score: 3, maxScore: 4 },
    { skillCategory: 'evidence_handling', score: Number.NaN },
  ]);
  assert.equal(result.find((item) => item.code === 'radical_clarity').score, 75);
  assert.equal(result.find((item) => item.code === 'evidence_handling').score, null);
});

test('radar SVG segments leave 0/8, 3/8, and 6/8 unavailable axes as real gaps', () => {
  const toPoints = (scores) => scores.map((score, index) => ({
    x: score === null ? 0 : index + 1,
    y: score === null ? 0 : index + 11,
    payload: { score },
  }));
  const zero = buildRadarSegments(toPoints(Array(8).fill(null)));
  assert.equal(zero.closed, false);
  assert.deepEqual(zero.segments, []);

  const three = buildRadarSegments(toPoints([80, null, null, 55, null, null, null, 72]));
  assert.equal(three.closed, false);
  assert.deepEqual(three.segments.map((segment) => segment.map((point) => point.payload.score)), [[55], [72, 80]]);

  const six = buildRadarSegments(toPoints([75, 81, null, 62, 78, 84, null, 69]));
  assert.equal(six.closed, false);
  assert.deepEqual(six.segments.map((segment) => segment.map((point) => point.payload.score)), [[62, 78, 84], [69, 75, 81]]);

  const complete = buildRadarSegments(toPoints(Array(8).fill(76)));
  assert.equal(complete.closed, true);
  assert.equal(complete.segments.length, 1);
  assert.equal(complete.segments[0].length, 8);
});

test('report feedback shows only assessed, quoted feedback and routes refinements honestly', () => {
  const result = buildAssessmentFeedback([
    { name: 'Radical Clarity', score: 78, assessmentStatus: 'assessed', feedback: 'Clear sequence linked the record to the request.', evidenceQuote: 'The agreed facts support a limited remedy.' },
    { name: 'Credibility', score: 75, assessmentStatus: 'assessed', feedback: 'Could improve by stating the evidentiary limit.', evidenceQuote: 'I will not infer causation from this record.' },
    { name: 'Evidence Handling', score: null, assessmentStatus: 'not_assessed', feedback: 'Retry later.', evidenceQuote: null },
    { name: 'Commercial Acumen', score: 88, assessmentStatus: 'assessed', feedback: 'Strong commercial reasoning.', evidenceQuote: '' },
  ]);
  assert.equal(result.strengths.length, 1);
  assert.match(result.strengths[0], /Radical Clarity \(78\/100\)/);
  assert.match(result.strengths[0], /“The agreed facts support a limited remedy\.”/);
  assert.equal(result.improvements.length, 1);
  assert.match(result.improvements[0], /Credibility \(75\/100\)/);
  assert.doesNotMatch(result.improvements[0], /Retry later/);
});

test('previous-attempt selection excludes partial, early, unrelated and legacy incomplete reports', () => {
  const current = {
    sessionId: 'new', caseSlug: 'contract_breach_demo', completedEarly: false,
    assessmentCoverage: 8, scoredCriteriaCount: 8,
    criterionScores: COURTLY_CRITERION_CODES.map((code) => ({ code, score: 75 })),
  };
  const eightScores = COURTLY_CRITERION_CODES.map((criterion_code) => ({ criterion_code, score: 70 }));
  const history = [
    { session_id: 1, case_slug: current.caseSlug, status: 'COMPLETED', created_at: '2026-01-01', overall_score: 90, assessment_coverage: 7, scored_criteria_count: 7, criterion_scores: eightScores },
    { session_id: 2, case_slug: 'different_case', status: 'COMPLETED', created_at: '2026-02-01', overall_score: 90, assessment_coverage: 8, scored_criteria_count: 8, criterion_scores: eightScores },
    { session_id: 3, case_slug: current.caseSlug, status: 'COMPLETED', completed_early: true, created_at: '2026-03-01', overall_score: 90, assessment_coverage: 8, scored_criteria_count: 8, criterion_scores: eightScores },
    { session_id: 4, case_slug: current.caseSlug, status: 'COMPLETED', created_at: '2026-04-01', overall_score: 76, assessment_coverage: 8, scored_criteria_count: 8, criterion_scores: eightScores },
  ];
  assert.equal(findCompatiblePreviousAttempt(current, history)?.session_id, 4);
  assert.equal(findCompatiblePreviousAttempt({ ...current, completedEarly: true }, history), null);
  assert.equal(findCompatiblePreviousAttempt({ ...current, assessmentCoverage: 7 }, history), null);

  const hybridHistory = [
    { ...history[3], session_id: 5, created_at: '2026-05-01', assessment_method: 'hybrid_behaviour_v1', rubric_version: '8d-behaviour-1.0-proposed' },
    { ...history[3], session_id: 6, created_at: '2026-06-01', assessment_method: 'hybrid_behaviour_v1', rubric_version: 'future-version' },
  ];
  const hybridCurrent = { ...current, assessmentMethod: 'hybrid_behaviour_v1', rubricVersion: '8d-behaviour-1.0-proposed' };
  assert.equal(findCompatiblePreviousAttempt(hybridCurrent, hybridHistory)?.session_id, 5);
});
