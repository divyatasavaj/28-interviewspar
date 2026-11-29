import test, {beforeEach, afterEach} from 'node:test';
import assert from 'node:assert/strict';
import {readSpokenDraft, writeSpokenDraft, clearSpokenDraft, clearAllSpokenDrafts} from '../src/utils/spokenDraft.js';

const original = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
beforeEach(() => {
  const storage = {};
  Object.defineProperties(storage, {
    getItem:{value:key=>storage[key] ?? null},
    setItem:{value:(key,value)=>{storage[key] = value;}},
    removeItem:{value:key=>{delete storage[key];}},
  });
  Object.defineProperty(globalThis, 'sessionStorage', {value:storage, configurable:true});
});
afterEach(() => {
  if (original) Object.defineProperty(globalThis, 'sessionStorage', original);
  else delete globalThis.sessionStorage;
});

test('spoken draft is bound to its session and question and restores only transcript metadata', () => {
  writeSpokenDraft('session-one', 'question-one', 'My recognized answer.', 'en-IN');
  assert.deepEqual(readSpokenDraft('session-one', 'question-one'), {
    transcript:'My recognized answer.', language:'en-IN',
  });
  assert.equal(readSpokenDraft('session-two', 'question-one'), null);
  assert.equal(readSpokenDraft('session-one', 'question-two'), null);
});

test('spoken draft length stays within the submission limit', () => {
  writeSpokenDraft('one', 'q', 'a'.repeat(15000), 'en-US');
  assert.equal(readSpokenDraft('one', 'q').transcript.length, 12000);
  sessionStorage.setItem('interviewspar-spoken-draft:one', JSON.stringify({
    questionId:'q', transcript:'b'.repeat(15000), language:'en-US', audio:{fabricated:true}, camera:{samples:100},
  }));
  const draft = readSpokenDraft('one', 'q');
  assert.equal(draft.transcript.length, 12000);
  assert.deepEqual(Object.keys(draft), ['transcript', 'language']);
});

test('clearing a submitted draft leaves unrelated sessions intact', () => {
  writeSpokenDraft('one', 'q', 'First answer.', 'en-IN');
  writeSpokenDraft('two', 'q', 'Second answer.', 'en-GB');
  clearSpokenDraft('one');
  assert.equal(readSpokenDraft('one', 'q'), null);
  assert.equal(readSpokenDraft('two', 'q').transcript, 'Second answer.');
});

test('logout cleanup removes spoken drafts without removing other session state', () => {
  writeSpokenDraft('one', 'q', 'First answer.', 'en-IN');
  writeSpokenDraft('two', 'q', 'Second answer.', 'en-GB');
  sessionStorage.setItem('another-setting', 'keep');
  clearAllSpokenDrafts();
  assert.equal(readSpokenDraft('one', 'q'), null);
  assert.equal(readSpokenDraft('two', 'q'), null);
  assert.equal(sessionStorage.getItem('another-setting'), 'keep');
});

test('missing identities, malformed drafts, and unknown languages are not restored', () => {
  writeSpokenDraft(undefined, 'q', 'Answer.', 'en-IN');
  writeSpokenDraft('one', undefined, 'Answer.', 'en-IN');
  writeSpokenDraft('one', 'q', ' ', 'en-IN');
  writeSpokenDraft('one', 'q', 'Answer.', 'unknown');
  assert.equal(readSpokenDraft('one', 'q'), null);
  assert.equal(readSpokenDraft(undefined, 'q'), null);
  sessionStorage.setItem('interviewspar-spoken-draft:one', '{');
  assert.equal(readSpokenDraft('one', 'q'), null);
  sessionStorage.setItem('interviewspar-spoken-draft:one', JSON.stringify({questionId:'q', transcript:42, language:'en-IN'}));
  assert.equal(readSpokenDraft('one', 'q'), null);
});

test('blocked browser storage does not interrupt interview controls', () => {
  Object.defineProperty(globalThis, 'sessionStorage', {get(){throw new Error('Storage blocked');}, configurable:true});
  assert.equal(readSpokenDraft('one', 'q'), null);
  assert.doesNotThrow(()=>writeSpokenDraft('one', 'q', 'Answer.', 'en-IN'));
  assert.doesNotThrow(()=>clearSpokenDraft('one'));
  assert.doesNotThrow(clearAllSpokenDrafts);
});
