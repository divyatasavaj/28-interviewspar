import test from 'node:test';
import assert from 'node:assert/strict';
import {timerSnapshot, readInterviewTimer, writeInterviewTimer} from '../src/utils/interviewTimer.js';

test('practice timer restores elapsed active time and preserves an extension', () => {
  assert.deepEqual(timerSnapshot({elapsed:120000,since:1000,extra:300000},61000),
    {elapsed:180000,since:null,extra:300000});
  assert.deepEqual(timerSnapshot({elapsed:120000,since:null,extra:0},900000),
    {elapsed:120000,since:null,extra:0});
});

test('practice timer rejects malformed storage and tolerates blocked storage', () => {
  const original = globalThis.sessionStorage;
  const items = new Map();
  globalThis.sessionStorage = {
    getItem:key=>items.get(key),
    setItem:(key,value)=>items.set(key,value),
  };
  try {
    writeInterviewTimer('one',{elapsed:2500,since:null,extra:0});
    assert.equal(readInterviewTimer('one').elapsed,2500);
    assert.equal(readInterviewTimer('another').elapsed,0);
    items.set('interviewspar-timer:bad','{');
    assert.equal(readInterviewTimer('bad').elapsed,0);
    globalThis.sessionStorage = {
      getItem(){throw new Error('blocked');},
      setItem(){throw new Error('blocked');},
    };
    assert.equal(readInterviewTimer('one').elapsed,0);
    assert.doesNotThrow(()=>writeInterviewTimer('one',{}));
  } finally {
    globalThis.sessionStorage = original;
  }
});

test('practice timer ignores a future anchor and bounds corrupt counters', () => {
  assert.deepEqual(timerSnapshot({elapsed:-1,since:999999,extra:-5},1000),
    {elapsed:0,since:null,extra:0});
  assert.equal(timerSnapshot({elapsed:Infinity,since:null,extra:Infinity}).elapsed,0);
});
