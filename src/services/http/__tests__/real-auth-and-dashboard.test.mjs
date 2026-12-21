import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const source = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('real-mode authentication starts empty and persisted auth flags are ignored', () => {
  const store = source('../../../lib/store.ts');
  const mode = source('../../../lib/runtime-mode.ts');
  assert.match(mode, /NEXT_PUBLIC_USE_MOCKS === 'true'/);
  assert.match(store, /const USE_MOCKS = IS_MOCK_MODE/);
  assert.match(store, /currentUser: USE_MOCKS \? mockStudent : EMPTY_REAL_USER/);
  assert.match(store, /isAuthenticated: USE_MOCKS/);
  assert.match(store, /guestSession: state\.guestSession/);
  assert.match(store, /currentUser: EMPTY_REAL_USER,[\s\S]*isAuthenticated: false,[\s\S]*isAuthInitialized: false/);
  assert.match(store, /partialize: \(state\) => USE_MOCKS[\s\S]*guestSession: state\.guestSession/);
  assert.match(store, /if \(USE_MOCKS\) return merged;[\s\S]*isAuthenticated: false/);
  assert.match(store, /const isGuestUser = user\?\.role === 'guest'/);
  assert.match(store, /isAuthenticated: Boolean\(user && !isGuestUser\)/);
  assert.match(store, /isGuestMode: Boolean\(isGuestUser\)/);
});

test('mock mode remains explicitly selectable while real backend is the default', () => {
  const services = source('../../../services/index.ts');
  const courtroom = source('../../../app/courtroom/page.tsx');
  const dashboard = source('../../../app/dashboard/page.tsx');
  assert.match(services, /const useMocks = IS_MOCK_MODE/);
  assert.match(courtroom, /const isRealSession = isGuestMode \|\| !IS_MOCK_MODE/);
  assert.match(dashboard, /const realMode = !IS_MOCK_MODE/);
  assert.match(courtroom, /Submission noted for the record\. Continue, Counsel\./);
});

test('application restoration validates an HttpOnly cookie session and retains it on non-auth failures', () => {
  const bootstrap = source('../../../components/auth/AuthSessionBootstrap.tsx');
  const client = source('../client.ts');
  const tokenStorage = source('../auth-token-storage.mjs');
  assert.match(bootstrap, /apiFetch<\{ csrf_token: string \}>\('\/api\/v1\/auth\/csrf'\)/);
  assert.match(bootstrap, /setCsrfToken\(csrf\.csrf_token\)/);
  assert.match(bootstrap, /authService\.getCurrentUser\(\)/);
  assert.match(bootstrap, /setValidatedAuth\(user, validGuest\)/);
  assert.match(bootstrap, /error instanceof ApiRequestError && error\.status === 401/);
  assert.match(bootstrap, /network\/server failure is not proof that the cookie session expired/);
  assert.match(client, /shouldInvalidateAuthToken\(response\.status\)/);
  assert.match(tokenStorage, /localStorage/);
  assert.match(tokenStorage, /sessionStorage/);
  assert.match(tokenStorage, /return null/);
  assert.match(client, /credentials: options\.credentials \?\? 'include'/);
  assert.doesNotMatch(client, /Authorization', `Bearer/);
  assert.match(tokenStorage, /removeItem\(TOKEN_KEY\)/);
  assert.doesNotMatch(bootstrap, /pathname, router, setValidatedAuth/);
});

test('production pages use per-request nonce CSP and explicit camera permissions', () => {
  const proxy = source('../../../proxy.ts');
  const layout = source('../../../app/layout.tsx');
  const nextConfig = source('../../../../next.config.ts');
  const homePage = source('../../../app/page.tsx');
  assert.match(proxy, /Content-Security-Policy-Report-Only/);
  assert.match(proxy, /Content-Security-Policy/);
  assert.match(proxy, /nonce-/);
  assert.match(proxy, /wasm-unsafe-eval/);
  assert.match(proxy, /camera=\(self\), microphone=\(self\)/);
  assert.match(proxy, /frame-ancestors 'none'/);
  assert.match(proxy, /COURTLY_HTTPS_DEPLOYMENT/);
  assert.match(nextConfig, /cacheComponents:\s*false/);
  assert.match(nextConfig, /partialPrefetching:\s*false/);
  assert.match(layout, /await connection\(\)/);
  assert.doesNotMatch(layout, /<Suspense/);
  assert.match(homePage, /const handleTryCourtly\s*=\s*\(\)\s*=>\s*\{/);
  assert.match(homePage, /onClick=\{handleTryCourtly\}/);
  assert.match(homePage, /router\.push\('\/dashboard'\)/);
});

test('Courtly source has no raw HTML rendering sink for untrusted student or AI text', () => {
  const root = fileURLToPath(new URL('../../../', import.meta.url));
  const offenders = [];
  const visit = (directory) => {
    for (const name of readdirSync(directory)) {
      const path = join(directory, name);
      const stat = statSync(path);
      if (stat.isDirectory()) {
        if (name !== '__tests__') visit(path);
      } else if (/\.(?:tsx?|jsx?)$/.test(name)) {
        const code = readFileSync(path, 'utf8');
        if (/dangerouslySetInnerHTML|\.innerHTML\s*=|insertAdjacentHTML\s*\(|document\.write\s*\(/.test(code)) {
          offenders.push(path);
        }
      }
    }
  };
  visit(root);
  assert.deepEqual(offenders, []);
});

test('real dashboard uses backend scenarios and reports with explicit empty states', () => {
  const dashboard = source('../../../app/dashboard/page.tsx');
  const loader = source('../../../app/dashboard/dashboard-data.mjs');
  assert.match(dashboard, /simulationService\.getSimulations\(\)/);
  assert.match(dashboard, /httpPerformanceService\.getUserSessions\(\)/);
  assert.match(dashboard, /loadDashboardData\(/);
  assert.match(dashboard, /requests\.scenarios\.then/);
  assert.match(dashboard, /requests\.history\.then/);
  assert.match(dashboard, /Session history could not be loaded/);
  assert.match(loader, /scenarios: settle\(loadScenarios\)/);
  assert.match(loader, /history: settle\(loadHistory\)/);
  assert.match(dashboard, /No scenarios are available for this level yet/);
  assert.match(dashboard, /No saved courtroom sessions yet/);
  assert.match(dashboard, /Evaluation unavailable/);
  assert.match(dashboard, /courtroomService\.createSession\(scenario\.id/);
  assert.match(dashboard, /performance\?sessionId=\$\{encodeURIComponent\(String\(session\.session_id\)\)\}/);
  assert.match(dashboard, /progressData\?\.overall\.certificate_eligible/);
  assert.match(dashboard, /certificateService\.claim\(\)/);
  assert.match(dashboard, /certificateService\.verify\(claimed\.verificationId\)/);
  assert.match(dashboard, /Levels still to pass/);
  assert.match(dashboard, /realSimulations\.filter\(\(scenario\) => scenario\.targetLevel === selectedPracticeLevel\)/);
  assert.match(dashboard, /levelCase = realSimulations\.find\(\(scenario\) => scenario\.targetLevel === level\)/);
  assert.match(dashboard, /if \(realMode\) \{/);
});
