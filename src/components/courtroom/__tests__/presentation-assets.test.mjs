import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';

test('bundled hand model matches the pinned official MediaPipe asset digest', async () => {
  const asset = new URL('../../../../public/mediapipe/models/hand_landmarker.task', import.meta.url);
  const bytes = await readFile(asset);
  assert.equal(bytes.byteLength, 7_819_105);
  assert.equal(
    createHash('sha256').update(bytes).digest('hex'),
    'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1',
  );
});
