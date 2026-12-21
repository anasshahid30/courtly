/**
 * Load dashboard sections independently so a failure in one request cannot
 * discard successful data from the other request.
 *
 * @template TScenario, THistory
 * @param {() => Promise<TScenario[]>} loadScenarios
 * @param {() => Promise<THistory[]>} loadHistory
 * @returns {{
 *   scenarios: Promise<{ data: TScenario[], error: unknown | null }>,
 *   history: Promise<{ data: THistory[], error: unknown | null }>
 * }}
 */
export function loadDashboardData(loadScenarios, loadHistory) {
  const settle = (loader) => Promise.resolve().then(loader).then(
    (data) => ({ data, error: null }),
    (error) => ({ data: [], error }),
  );

  return {
    scenarios: settle(loadScenarios),
    history: settle(loadHistory),
  };
}
