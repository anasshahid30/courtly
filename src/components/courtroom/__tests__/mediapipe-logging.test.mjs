import test from 'node:test';
import assert from 'node:assert/strict';
import { withTFLiteInfoFiltered, withTFLiteInfoFilteredAsync } from '../mediapipe-logging.mjs';

const harmlessInfo = 'INFO: Created TensorFlow Lite XNNPACK delegate for CPU.';

test('filters only the exact MediaPipe CPU delegate info line', () => {
  const originalError = console.error;
  const originalWarn = console.warn;
  const forwarded = [];
  console.error = (...args) => forwarded.push(['error', ...args]);
  console.warn = (...args) => forwarded.push(['warn', ...args]);
  try {
    withTFLiteInfoFiltered(() => {
      console.error(harmlessInfo);
      console.warn(harmlessInfo, 'additional diagnostic');
      console.error('A real inference failure');
    });
    assert.deepEqual(forwarded, [
      ['warn', harmlessInfo, 'additional diagnostic'],
      ['error', 'A real inference failure'],
    ]);
  } finally {
    console.error = originalError;
    console.warn = originalWarn;
  }
});

test('restores console methods and propagates inference exceptions', () => {
  const originalError = console.error;
  assert.throws(() => withTFLiteInfoFiltered(() => { throw new Error('tracking failure'); }), /tracking failure/);
  assert.equal(console.error, originalError);
});

test('WASM logger captured during async initialization keeps filtering only its exact info line', async () => {
  const originalError = console.error;
  const forwarded = [];
  console.error = (...args) => forwarded.push(args);
  let wasmPrintErr;
  try {
    await withTFLiteInfoFilteredAsync(async () => {
      // Mirrors vision_wasm_internal.js binding `console.error.bind(console)` at module evaluation.
      wasmPrintErr = console.error.bind(console);
      await Promise.resolve();
    });
    wasmPrintErr(harmlessInfo);
    wasmPrintErr('WARNING: model input was truncated');
    wasmPrintErr(harmlessInfo, 'extra diagnostic');
    assert.deepEqual(forwarded, [
      ['WARNING: model input was truncated'],
      ['extra diagnostic'],
    ]);
  } finally {
    console.error = originalError;
  }
});

test('async initialization restores console after a genuine failure', async () => {
  const originalError = console.error;
  await assert.rejects(
    withTFLiteInfoFilteredAsync(async () => { throw new Error('model load failed'); }),
    /model load failed/,
  );
  assert.equal(console.error, originalError);
});
