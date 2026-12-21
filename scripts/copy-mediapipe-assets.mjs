import { copyFileSync, mkdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const packageWasm = join(projectRoot, 'node_modules', '@mediapipe', 'tasks-vision', 'wasm');
const publicWasm = join(projectRoot, 'public', 'mediapipe', 'wasm');
const files = [
  'vision_wasm_internal.js',
  'vision_wasm_internal.wasm',
  'vision_wasm_module_internal.js',
  'vision_wasm_module_internal.wasm',
];

mkdirSync(publicWasm, { recursive: true });
for (const file of files) {
  copyFileSync(join(packageWasm, file), join(publicWasm, file));
}
