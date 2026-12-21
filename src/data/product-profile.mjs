export const COURTLY_PRODUCT_JURISDICTION = 'Pakistan';
export const COURTLY_PRACTICE_DOMAIN = 'Business and Commercial Law';
export const FICTIONAL_CASE_JURISDICTION = 'Fictional educational jurisdiction';
export const COURTLY_LEGAL_SCOPE_NOTICE =
  'Courtly is a Pakistan-focused Business and Commercial Law learning product. Individual fictional cases may not assign national law. The app does not apply jurisdiction-specific rules unless an appropriate verified source is supplied.';

export const COURTLY_STUDENT_EXPERIENCE_LEVELS = Object.freeze([
  'Early law student',
  'Intermediate law student',
  'Final-year law student',
  'Postgraduate or new advocate',
]);

export function normalizeStudentExperienceLevel(value) {
  const normalized = String(value ?? '').trim().toLowerCase();
  const direct = COURTLY_STUDENT_EXPERIENCE_LEVELS.find((level) => level.toLowerCase() === normalized);
  if (direct) return direct;
  if (/junior associate|first.year|foundation/iu.test(normalized)) return COURTLY_STUDENT_EXPERIENCE_LEVELS[0];
  if (/senior associate|second.year|third.year|intermediate/iu.test(normalized)) return COURTLY_STUDENT_EXPERIENCE_LEVELS[1];
  if (/trial attorney|advanced/iu.test(normalized)) return COURTLY_STUDENT_EXPERIENCE_LEVELS[2];
  if (/partner|supreme court|new advocate|postgraduate|postgraduate/iu.test(normalized)) return COURTLY_STUDENT_EXPERIENCE_LEVELS[3];
  return COURTLY_STUDENT_EXPERIENCE_LEVELS[0];
}
