const CASE_TITLES = {
  contract_breach_demo: 'Nova Systems v. Solis Logistics',
};

const CRITERION_LABELS = {
  anticipating_counter_moves: 'Anticipating Countermoves',
  knowing_when_not_to_fight: 'Knowing When Not to Fight',
  radical_clarity: 'Radical Clarity',
  commercial_acumen: 'Commercial Acumen',
  unshakable_credibility: 'Unshakable Credibility',
  empathy_self_control: 'Empathy and Self-Control',
  fact_nuance: 'Fact Nuance',
  evidence_handling: 'Evidence Handling',
};

const CHART_LABELS = {
  anticipating_counter_moves: 'Countermoves',
  knowing_when_not_to_fight: 'Judgment',
  radical_clarity: 'Clarity',
  commercial_acumen: 'Commercial',
  unshakable_credibility: 'Credibility',
  empathy_self_control: 'Composure',
  fact_nuance: 'Fact nuance',
  evidence_handling: 'Evidence',
};

function titleCase(value) {
  return value.replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function getCaseDisplayTitle(caseSlug) {
  if (CASE_TITLES[caseSlug]) return CASE_TITLES[caseSlug];
  return titleCase(String(caseSlug || 'Courtroom case').replace(/[-_]+/g, ' '));
}

export function getCriterionDisplayName(criterionCode) {
  if (CRITERION_LABELS[criterionCode]) return CRITERION_LABELS[criterionCode];
  return titleCase(String(criterionCode || 'Advocacy').replace(/[-_]+/g, ' '));
}

export function getCriterionChartLabel(criterionCode) {
  return CHART_LABELS[criterionCode] || getCriterionDisplayName(criterionCode);
}
