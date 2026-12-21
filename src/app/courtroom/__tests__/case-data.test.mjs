import test from 'node:test';
import assert from 'node:assert/strict';
import { getCourtroomStageMetadata, selectCourtroomCaseData } from '../case-data.mjs';

const novaCase = { id: 'contract_breach_demo', simulationId: 'contract_breach_demo', title: 'Nova Systems v. Solis Logistics' };
const staleMockCase = { id: 'distribution_demo', simulationId: 'distribution_demo', title: 'Henderson v. Caldwell' };

test('real session uses its matching backend dossier', () => {
  assert.equal(selectCourtroomCaseData({
    isRealSession: true,
    expectedSimulationId: 'contract_breach_demo',
    fetchedDossier: novaCase,
    activeCaseFile: staleMockCase,
  }), novaCase);
});

test('real session never falls back to a different case when its dossier is unavailable', () => {
  assert.equal(selectCourtroomCaseData({
    isRealSession: true,
    expectedSimulationId: 'contract_breach_demo',
    fetchedDossier: null,
    activeCaseFile: staleMockCase,
  }), null);
});

test('real session ignores a stale fetched dossier from another case', () => {
  assert.equal(selectCourtroomCaseData({
    isRealSession: true,
    expectedSimulationId: 'contract_breach_demo',
    fetchedDossier: staleMockCase,
    activeCaseFile: null,
  }), null);
});

test('explicit mock mode retains its selected local case file', () => {
  assert.equal(selectCourtroomCaseData({
    isRealSession: false,
    expectedSimulationId: 'contract_breach_demo',
    fetchedDossier: null,
    activeCaseFile: staleMockCase,
  }), staleMockCase);
});

test('Nova retains its case-specific stage descriptions', () => {
  assert.deepEqual(getCourtroomStageMetadata(novaCase, 2), {
    stageName: 'Examination-in-Chief',
    stageDescription: 'Leading the first witness through their direct evidence regarding the damaged optical sensors.',
  });
});

test('other real case stages use neutral descriptions without Nova-specific facts', () => {
  const advancedCase = {
    simulationId: 'level5_northquay_port_consortium',
    title: 'North Quay Port Consortium v. Atlas Freight Analytics',
  };
  const stage = getCourtroomStageMetadata(advancedCase, 2);

  assert.equal(stage.stageName, 'Examination-in-Chief');
  assert.match(stage.stageDescription, /witness.*knowledge/i);
  assert.doesNotMatch(stage.stageDescription, /Nova|Solis|sensors|Master Freight Agreement/i);
});

test('defendant-side student sees defendant direct examination and claimant cross-examination', () => {
  const direct = getCourtroomStageMetadata(novaCase, 2, 'defendant_counsel');
  const cross = getCourtroomStageMetadata(novaCase, 3, 'defendant_counsel');
  assert.match(direct.stageDescription, /witness for the defendant party/i);
  assert.match(cross.stageDescription, /claimant party witness/i);
});
