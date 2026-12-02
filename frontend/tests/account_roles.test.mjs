import test, {after, before} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router-dom';
import {createServer} from 'vite';

let server, AccountSettings;
const originalStorage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
before(async () => {
  Object.defineProperty(globalThis, 'localStorage', {configurable:true, value:{getItem:()=>null}});
  server = await createServer({server:{middlewareMode:true, ws:false}, appType:'custom', logLevel:'error'});
  ({AccountSettings} = await server.ssrLoadModule('/src/pages/AccountManagement.jsx'));
});
after(async () => {
  await server?.close();
  if (originalStorage) Object.defineProperty(globalThis, 'localStorage', originalStorage);
  else delete globalThis.localStorage;
});

function render(workspace = {}, query = 'tab=profile') {
  const user = {name:'Test Account', email:'account@example.test', email_verified:true, workspace};
  return renderToStaticMarkup(createElement(MemoryRouter, {initialEntries:[`/account?${query}`]},
    createElement(AccountSettings, {user, searchParams:new URLSearchParams(query), onUserUpdate:()=>{}})));
}
const staff = {
  company:{organizations:[{kind:'company'}]},
  college:{organizations:[{kind:'college'}]},
  interviewer:{professional_status:'approved'},
  admin:{admin:true},
  candidate:{has_candidate_interviews:true},
};

for (const [role, workspace] of Object.entries(staff)) {
  test(`${role} account keeps identity/security/privacy and hides unrelated practice settings`, () => {
    const html = render(workspace);
    assert.match(html, /Test Account|account@example.test/);
    assert.match(html, /Change Password/);
    assert.match(html, /href="\/privacy\/requests"/);
    assert.match(html, /href="\/account\?tab=preferences"/);
    assert.doesNotMatch(html, /Target Job Role|Experience Level|Practice Advice|Your practice so far/);
    assert.doesNotMatch(html, /href="\/account\?tab=resume|href="\/account\?tab=reports|Voice &amp; Preferences/);
  });
}

test('students retain role preparation and private practice sections without duplicated statistics', () => {
  for (const workspace of [{}, {is_college_student:true}]) {
    const html = render(workspace);
    assert.match(html, /Target Job Role|Experience Level/);
    assert.match(html, /href="\/account\?tab=resume"/);
    assert.match(html, /href="\/account\?tab=reports"/);
    assert.doesNotMatch(html, /Your practice so far|MOCK SESSIONS COMPLETED/);
  }
});

test('general staff preferences show appearance without practice voice controls', () => {
  const html = render(staff.company, 'tab=preferences');
  assert.match(html, /Appearance|Workspace theme/);
  assert.doesNotMatch(html, /Interviewer Voice &amp; Speech Preferences|Conversational Pacing|Preview Voice Audio/);
});

test('saved resume/report links retain personal practice access for recruitment users', () => {
  for (const tab of ['resume','reports']) {
    const html = render(staff.candidate, `tab=${tab}`);
    assert.match(html, /href="\/account\?tab=profile&amp;practice=1"/);
    assert.match(html, /href="\/account\?tab=preferences&amp;practice=1"/);
    assert.match(html, /href="\/account\?tab=reports&amp;practice=1"/);
  }
  const voice = render(staff.company, 'tab=preferences&practice=1');
  assert.match(voice, /Interviewer Voice &amp; Speech Preferences/);
});
