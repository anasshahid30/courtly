import assert from 'node:assert/strict';
import test from 'node:test';
import { PASSWORD_RESET_UNAVAILABLE_MESSAGE } from '../auth-messages.mjs';

test('password recovery explains that delivery is not configured', () => {
  assert.match(PASSWORD_RESET_UNAVAILABLE_MESSAGE, /not configured/i);
  assert.match(PASSWORD_RESET_UNAVAILABLE_MESSAGE, /contact your administrator/i);
  assert.doesNotMatch(PASSWORD_RESET_UNAVAILABLE_MESSAGE, /sent/i);
});
