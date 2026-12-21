const TFLITE_CPU_DELEGATE_INFO = 'INFO: Created TensorFlow Lite XNNPACK delegate for CPU.';
function installFilter() {
  const original = console.error;
  if (typeof original !== 'function') return () => {};
  const filtered = function filteredTFLiteInfo(...args) {
    const remaining = args.filter((value) =>
      !(typeof value === 'string' && value.trim() === TFLITE_CPU_DELEGATE_INFO),
    );
    if (remaining.length) return original.apply(console, remaining);
  };
  console.error = filtered;
  return () => {
    if (console.error === filtered) console.error = original;
  };
}

/** Filter the one known informational WASM line; preserve all other console errors. */
export function withTFLiteInfoFiltered(callback) {
  const restore = installFilter();
  try {
    return callback();
  } finally {
    restore();
  }
}

/** Keep the filter installed while the WASM glue binds its private printErr callback. */
export async function withTFLiteInfoFilteredAsync(callback) {
  const restore = installFilter();
  try {
    return await callback();
  } finally {
    restore();
  }
}
