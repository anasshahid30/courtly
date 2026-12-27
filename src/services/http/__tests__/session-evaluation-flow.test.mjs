import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const ts = require('typescript');

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

function loadTranspiledModule(source, filename, runtimeRequire) {
  const { outputText } = ts.transpileModule(source, {
    fileName: filename,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  });
  const loadedModule = { exports: {} };
  const evaluate = new Function('require', 'module', 'exports', outputText);
  evaluate(runtimeRequire, loadedModule, loadedModule.exports);
  return loadedModule.exports;
}

test('HTTP completion preserves submit and report errors instead of collapsing them to null', () => {
  const source = read('../courtroom.ts');
  const start = source.indexOf('async completeSession(');
  const end = source.indexOf('export class CourtroomEvaluationRequestError', start);
  const implementation = source.slice(start, end);
  assert.ok(start >= 0 && end > start);
  assert.match(implementation, /await apiFetch\(`\/api\/v1\/sessions\/\$\{sessionId\}\/complete`/);
  assert.match(implementation, /CourtroomEvaluationRequestError\('submit', sessionId, error\)/);
  assert.match(implementation, /CourtroomEvaluationRequestError\('report', sessionId, error\)/);
  assert.ok(implementation.indexOf('await apiFetch') < implementation.indexOf('this.getReportOrThrow'));
  assert.match(source, /async getReportOrThrow\(sessionId: string\)/);
});

test('HTTP API errors retain request path, status, and response body for evaluation diagnostics', async () => {
  const client = loadTranspiledModule(read('../client.ts'), 'client.ts', (specifier) => {
    if (specifier === './auth-token-storage.mjs') {
      return {
        readStoredAuthToken: () => null,
        writeStoredAuthToken: () => {},
        shouldInvalidateAuthToken: (status) => status === 401,
      };
    }
    throw new Error(`Unexpected client dependency: ${specifier}`);
  });
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'evaluator failed validation' }), {
    status: 502,
    statusText: 'Bad Gateway',
    headers: { 'Content-Type': 'application/json' },
  });
  try {
    await assert.rejects(
      client.apiFetch('/api/v1/sessions/42/complete', { method: 'POST' }),
      (error) => {
        assert.equal(error.name, 'ApiRequestError');
        assert.equal(error.method, 'POST');
        assert.equal(error.url, 'http://127.0.0.1:8001/api/v1/sessions/42/complete');
        assert.equal(error.status, 502);
        assert.equal(error.responseBody, '{"detail":"evaluator failed validation"}');
        assert.equal(error.message, 'HTTP 502: evaluator failed validation');
        return true;
      },
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('real HTTP client preserves cookie auth for non-auth failures and clears only on 401', async () => {
  const client = loadTranspiledModule(read('../client.ts'), 'client.ts', (specifier) => {
    if (specifier === './auth-token-storage.mjs') {
      return {
        readStoredAuthToken: () => null,
        writeStoredAuthToken: () => {},
        shouldInvalidateAuthToken: (status) => status === 401,
      };
    }
    throw new Error(`Unexpected client dependency: ${specifier}`);
  });
  const originalFetch = globalThis.fetch;
  try {
    for (const status of [403, 409, 422, 502]) {
      client.setAuthToken('still-valid-token');
      let requestOptions;
      globalThis.fetch = async (_url, options) => {
        requestOptions = options;
        return new Response(JSON.stringify({ detail: 'request failed' }), {
        status,
        statusText: 'Request failed',
        });
      };
      await assert.rejects(client.apiFetch('/api/v1/sessions/42/report'), /HTTP/);
      assert.equal(client.getAuthToken(), 'cookie-session', `${status} is not proof that the cookie expired`);
      assert.equal(requestOptions.credentials, 'include');
      assert.equal(requestOptions.headers.has('Authorization'), false);
    }
    client.setAuthToken('expired-token');
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Not authenticated' }), {
      status: 401,
      statusText: 'Unauthorized',
    });
    await assert.rejects(client.apiFetch('/api/v1/auth/me'), /HTTP 401/);
    assert.equal(client.getAuthToken(), null);
  } finally {
    globalThis.fetch = originalFetch;
    client.setAuthToken(null);
  }
});

test('HTTP service barrel exports a callable report method that requests the persisted report', async () => {
  let requestedPath;
  const backendReport = { overall_score: 73 };
  const courtroomModule = loadTranspiledModule(read('../courtroom.ts'), 'courtroom.ts', (specifier) => {
    if (specifier === './client') {
      return { apiFetch: async (path) => { requestedPath = path; return backendReport; } };
    }
    if (specifier === './adapters') {
      return {
        adaptSessionReportToPerformanceReport: (data, sessionId) => ({
          id: sessionId,
          overallScore: data.overall_score,
        }),
      };
    }
    throw new Error(`Unexpected runtime import in courtroom service: ${specifier}`);
  });
  const httpBarrel = loadTranspiledModule(read('../index.ts'), 'http/index.ts', (specifier) =>
    specifier === './courtroom' ? courtroomModule : {}
  );

  assert.equal(typeof httpBarrel.httpCourtroomService?.getReportOrThrow, 'function');
  assert.deepEqual(
    await httpBarrel.httpCourtroomService.getReportOrThrow('session-42'),
    { id: 'session-42', overallScore: 73 }
  );
  assert.equal(requestedPath, '/api/v1/sessions/session-42/report');
});

test('performance page catches synchronous service-export errors as report failures', async () => {
  const source = read('../../../app/performance/page.tsx');
  assert.match(source, /Promise\.resolve\(\)\s*\.then\(\(\) => httpCourtroomService\.getReportOrThrow\(String\(sessionId\)\)\)/);

  const unavailableService = {};
  await assert.rejects(
    Promise.resolve().then(() => unavailableService.getReportOrThrow('session-42')),
    /getReportOrThrow is not a function/
  );
});

test('merged local frontend routes away from the stale legacy API on port 8000', () => {
  const source = read('../client.ts');
  assert.match(source, /NEXT_PUBLIC_COURTLY_API_PORT \|\| '8001'/);
  assert.match(source, /configuredPort === '8000' \? localApiPort : configuredPort/);
});

test('real courtroom supports confirmed early evaluation and navigates with the session id', () => {
  const source = read('../../../app/courtroom/page.tsx');
  const start = source.indexOf('const handleFinishProceeding = async () => {');
  const end = source.indexOf('\n  const formatTimer', start);
  const handler = source.slice(start, end);
  assert.ok(start >= 0 && end > start);
  assert.match(handler, /window\.confirm\(/);
  assert.match(handler, /activeBackendSessionId \|\| !getAuthToken\(\)/);
  assert.match(handler, /setIsEarlyEvaluationPending/);
  assert.ok(handler.indexOf('await httpCourtroomService.startEvaluation(activeBackendSessionId)') < handler.indexOf('router.push(`/performance?sessionId='));
  assert.match(source, /End session & evaluate/i);
  assert.match(source, /Retry Evaluation/);
  assert.match(source, /isFinishingProceeding/);
  assert.match(handler, /setEvaluationEligibilityBlocked/);
  assert.match(handler, /setIsSessionCompleted\(false\)/);
  assert.match(source, /Continue Hearing/);
  assert.match(handler, /\[Courtly evaluation\] session \$\{activeBackendSessionId\} \$\{phase\} request/);
  assert.match(handler, /Response body: \$\{requestError\.responseBody\}/);
});

test('real performance mode loads a persisted report and does not substitute mock feedback', () => {
  const source = read('../../../app/performance/page.tsx');
  assert.match(source, /httpCourtroomService\.getReportOrThrow\(String\(sessionId\)\)/);
  assert.match(source, /saved report retrieval failed/);
  assert.match(source, /The saved evaluation could not be retrieved right now/);
  assert.match(source, /selectedReport\.passed == null \? 'Evaluation result' : selectedReport\.passed \? 'Passed' : 'Not passed'/);
  assert.match(source, /isRealMode && \(reportError \|\| !selectedReport\)/);
  assert.match(source, /selectedReport\.completedEarly/);
  assert.match(source, /remaining stages were not completed/);
});

test('conclusion shows neutral loading and an explicitly non-score fallback on API failure', () => {
  const source = read('../../../app/courtroom/page.tsx');
  const start = source.indexOf('const handleFinishProceeding = async () => {');
  const end = source.indexOf('\n  const formatTimer', start);
  const handler = source.slice(start, end);
  assert.match(source, /Generating and retrieving an evaluation of the saved transcript/);
  assert.doesNotMatch(source, /EVALUATION_LOADING_MESSAGES|EVALUATION_MIN_LOADING_MS|waitForEvaluationPresentation/);
  assert.match(source, /Evaluation report unavailable/);
  assert.match(source, /No score is shown until a real report is available/);
  assert.match(handler, /await httpCourtroomService\.startEvaluation\(activeBackendSessionId\)/);
  assert.doesNotMatch(source, /presentationOnlyIndicator|createPresentationOnlyIndicator/);
  assert.doesNotMatch(source, /Math\.random\(\)\s*\*\s*15/);
  assert.doesNotMatch(handler, /toast\.error\(message\)/);
  assert.doesNotMatch(handler, /completeSession\([^)]*presentationOnlyIndicator/);
});

test('finalization distinguishes connectivity, timeout and server failures with specific messages', () => {
  const source = read('../../../app/courtroom/page.tsx');
  const start = source.indexOf('const handleFinishProceeding = async () => {');
  const end = source.indexOf('\n  const formatTimer', start);
  const handler = source.slice(start, end);
  // A transient network/restart failure must not read as a model failure.
  assert.match(handler, /unable to connect\|failed to fetch\|network/i);
  assert.match(handler, /Couldn’t reach the evaluation service/);
  // Timeout and server (5xx) errors get their own actionable wording.
  assert.match(handler, /looksTimedOut/);
  assert.match(handler, /taking longer than usual to respond/);
  assert.match(handler, /requestError\?\.status === 'number' && requestError\.status >= 500/);
  assert.match(handler, /reported a temporary error \(HTTP/);
  // Every branch preserves the saved hearing and stays retryable.
  assert.match(handler, /setIsEarlyEvaluationPending\(true\)/);
});

test('evaluation readiness label marks an incomplete hearing as early and provisional', () => {
  const source = read('../../../app/courtroom/page.tsx');
  assert.match(source, /Ready — early \(provisional feedback only\)/);
  assert.match(source, /courtroomStage >= 5 \? 'Ready for final evaluation'/);
});
