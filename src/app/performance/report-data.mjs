import { getCriterionChartLabel, getCriterionDisplayName } from '../../services/http/report-labels.mjs';

export const COURTLY_CRITERION_CODES = [
  'anticipating_counter_moves',
  'knowing_when_not_to_fight',
  'radical_clarity',
  'commercial_acumen',
  'unshakable_credibility',
  'empathy_self_control',
  'fact_nuance',
  'evidence_handling',
];

export function formatReportPercentage(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  return `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value)}%`;
}

function resolveCriterionCode(item) {
  const candidate = String(item?.skillCategory || item?.criterionCode || '').trim();
  if (COURTLY_CRITERION_CODES.includes(candidate)) return candidate;
  const name = String(item?.name || candidate).trim().toLowerCase();
  return COURTLY_CRITERION_CODES.find((code) => getCriterionDisplayName(code).toLowerCase() === name) || null;
}

export function buildRadarData(skills = []) {
  const values = new Map();
  for (const item of skills) {
    const code = resolveCriterionCode(item);
    if (!code || values.has(code)) continue;
    const score = item?.score;
    const maximum = Number(item?.maxScore || 100);
    values.set(
      code,
      typeof score === 'number' && Number.isFinite(score) && score >= 0 && maximum > 0
        ? Math.max(0, Math.min(100, (score / maximum) * 100))
        : null,
    );
  }
  return COURTLY_CRITERION_CODES.map((code) => ({
    code,
    criterion: getCriterionDisplayName(code),
    axisLabel: getCriterionChartLabel(code),
    score: values.get(code) ?? null,
  }));
}

export function buildRadarSegments(points = []) {
  const available = points.map((point) =>
    typeof point?.payload?.score === 'number'
    && Number.isFinite(point.payload.score)
    && Number.isFinite(point.x)
    && Number.isFinite(point.y),
  );
  if (available.every(Boolean)) return { closed: points.length > 0, segments: points.length ? [points] : [] };
  const firstGap = available.findIndex((value) => !value);
  if (firstGap < 0) return { closed: false, segments: [] };
  const segments = [];
  let current = [];
  for (let offset = 1; offset <= points.length; offset += 1) {
    const index = (firstGap + offset) % points.length;
    if (available[index]) {
      current.push(points[index]);
    } else if (current.length) {
      segments.push(current);
      current = [];
    }
  }
  if (current.length) segments.push(current);
  return { closed: false, segments };
}

export function buildAssessmentFeedback(skills = []) {
  const assessed = skills.filter((item) =>
    item?.assessmentStatus === 'assessed'
    && typeof item?.score === 'number'
    && Number.isFinite(item.score)
    && typeof item?.feedback === 'string'
    && item.feedback.trim()
    && typeof item?.evidenceQuote === 'string'
    && item.evidenceQuote.trim(),
  );
  const refinementLanguage = /\b(?:however|but|could improve|should|needs? to|must|unsupported|incorrect|unclear|gap|weakness|refine)\b/i;
  const format = (item) => {
    const label = String(item?.name || item?.skillCategory || 'Criterion');
    return `${label} (${item.score}/100): ${item.feedback.trim()} Cited student words: “${item.evidenceQuote.trim()}”`;
  };
  return {
    strengths: assessed
      .filter((item) => item.score >= 70 && !refinementLanguage.test(item.feedback))
      .map(format),
    improvements: assessed
      .filter((item) => item.score < 70 || refinementLanguage.test(item.feedback))
      .map(format),
  };
}

export function findCompatiblePreviousAttempt(current, history = []) {
  if (!current || current.completedEarly || current.assessmentCoverage !== 8 || current.scoredCriteriaCount !== 8
    || !Array.isArray(current.criterionScores) || current.criterionScores.length !== 8
    || !current.criterionScores.every((item) => Number.isFinite(item.score))) return null;
  const currentId = String(current.sessionId);
  const currentMethod = current.assessmentMethod || 'legacy';
  const currentVersion = current.rubricVersion || 'legacy';
  const previous = history
    .filter((item) =>
      String(item.session_id) !== currentId
      && item.case_slug === current.caseSlug
      && (item.assessment_method || 'legacy') === currentMethod
      && (item.rubric_version || 'legacy') === currentVersion
      && item.status === 'COMPLETED'
      && !item.completed_early
      && item.assessment_coverage === 8
      && item.scored_criteria_count === 8
      && item.overall_score !== null
      && Array.isArray(item.criterion_scores)
      && item.criterion_scores.length === 8
      && item.criterion_scores.every((score) => Number.isFinite(score.score)),
    )
    .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
  return previous[0] || null;
}
