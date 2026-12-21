import assert from 'node:assert/strict';
import test from 'node:test';
import { loadDashboardData } from '../dashboard-data.mjs';

test('scenario and history results are both returned when both requests succeed', async () => {
  const scenarios = [{ id: 'contract_breach_demo' }];
  const history = [{ session_id: 7 }];
  const requests = loadDashboardData(async () => scenarios, async () => history);

  assert.deepEqual(await requests.scenarios, { data: scenarios, error: null });
  assert.deepEqual(await requests.history, { data: history, error: null });
});

test('successful scenarios resolve even while history is pending, and survive a history failure', async () => {
  const scenarios = [{ id: 'contract_breach_demo' }];
  let rejectHistory;
  const historyRequest = new Promise((_, reject) => { rejectHistory = reject; });
  const requests = loadDashboardData(async () => scenarios, () => historyRequest);

  assert.deepEqual(await requests.scenarios, { data: scenarios, error: null });
  const historyFailure = new Error('HTTP 404: Not Found');
  rejectHistory(historyFailure);
  assert.deepEqual(await requests.history, { data: [], error: historyFailure });
});

test('history remains available when scenario loading fails', async () => {
  const scenarioFailure = new Error('Scenario service unavailable');
  const history = [{ session_id: 7 }];
  const requests = loadDashboardData(
    async () => { throw scenarioFailure; },
    async () => history,
  );

  assert.deepEqual(await requests.scenarios, { data: [], error: scenarioFailure });
  assert.deepEqual(await requests.history, { data: history, error: null });
});

test('both failures are reported independently', async () => {
  const scenarioFailure = new Error('Scenario service unavailable');
  const historyFailure = new Error('History service unavailable');
  const requests = loadDashboardData(
    async () => { throw scenarioFailure; },
    async () => { throw historyFailure; },
  );

  assert.deepEqual(await requests.scenarios, { data: [], error: scenarioFailure });
  assert.deepEqual(await requests.history, { data: [], error: historyFailure });
});
