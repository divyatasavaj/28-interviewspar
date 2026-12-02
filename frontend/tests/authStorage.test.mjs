import test, {afterEach, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {getAuthStorage} from '../src/utils/authStorage.js';

const originals = Object.fromEntries(['localStorage', 'sessionStorage'].map(key => [
  key, Object.getOwnPropertyDescriptor(globalThis, key),
]));
function storage() {
  const values = new Map();
  return {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: key => values.delete(key),
  };
}
function selectTab(tab) {
  Object.defineProperty(globalThis, 'sessionStorage', {configurable:true, value:tab});
}
beforeEach(() => {
  Object.defineProperty(globalThis, 'localStorage', {configurable:true, value:storage()});
  selectTab(storage());
});
afterEach(() => {
  for (const [key, descriptor] of Object.entries(originals)) {
    if (descriptor) Object.defineProperty(globalThis, key, descriptor);
    else delete globalThis[key];
  }
});

test('normal sign-in storage remains shared and demo mode ignores its token', () => {
  getAuthStorage().setItem('interviewspar_token', 'normal-login');
  assert.equal(getAuthStorage(false), globalThis.localStorage);
  assert.equal(getAuthStorage(false).getItem('interviewspar_token'), 'normal-login');
  assert.equal(getAuthStorage(true).getItem('interviewspar_token'), null);
});

test('demo tabs retain separate roles and signing out leaves other tabs signed in', () => {
  const studentTab = globalThis.sessionStorage;
  getAuthStorage(true).setItem('interviewspar_token', 'student-login');
  const companyTab = storage();
  selectTab(companyTab);
  assert.equal(getAuthStorage(true).getItem('interviewspar_token'), null);
  getAuthStorage(true).setItem('interviewspar_token', 'company-login');
  selectTab(studentTab);
  assert.equal(getAuthStorage(true).getItem('interviewspar_token'), 'student-login');
  getAuthStorage(true).removeItem('interviewspar_token');
  selectTab(companyTab);
  assert.equal(getAuthStorage(true).getItem('interviewspar_token'), 'company-login');
  assert.equal(globalThis.localStorage.getItem('interviewspar_token'), null);
});
