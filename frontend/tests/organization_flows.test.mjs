import test,{before,after} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router-dom';
import {createServer} from 'vite';

let server,OrganizationApproval,bookingActionLabel,OrganizationCreator;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({default:OrganizationApproval}=await server.ssrLoadModule('/src/components/recruitment/OrganizationApproval.jsx'));
  ({bookingActionLabel}=await server.ssrLoadModule('/src/components/recruitment/BookingList.jsx'));
  ({OrganizationCreator}=await server.ssrLoadModule('/src/components/recruitment/Organizations.jsx'));
});
after(async()=>{await server?.close();});
const render=organization=>renderToStaticMarkup(createElement(MemoryRouter,{},createElement(OrganizationApproval,{organization})));

test('onboarding makes waiting approval clear and gives only owners the request action',()=>{
  const owner=render({_id:'org',version:0,access:'owner',verification:'unverified'});
  assert.match(owner,/Request platform approval/);
  assert.match(owner,/Administrator reviews/);
  const viewer=render({_id:'org',access:'viewer',verification:'unverified'});
  assert.doesNotMatch(viewer,/<button[^>]*>Request platform approval/);
  const pending=render({_id:'org',access:'owner',verification:'pending'});
  assert.match(pending,/waiting for platform administration/);
  assert.doesNotMatch(pending,/<form/);
});

test('assignment and feedback actions follow the participant and current stage',()=>{
  assert.equal(bookingActionLabel({access:'owner',status:'awaiting_assignment'}),'Book accepted interview work');
  assert.equal(bookingActionLabel({access:'candidate',status:'awaiting_assignment'}),'Open interview');
  assert.equal(bookingActionLabel({access:'viewer',status:'awaiting_assignment'}),'Open interview');
  assert.equal(bookingActionLabel({access:'interviewer',status:'offered'}),'Review interview offer');
  assert.equal(bookingActionLabel({access:'college',status:'reviewed',feedback_released:true}),'View released feedback');
});

test('targeted company and college registration retain their chosen organization type',()=>{
  for(const kind of ['company','college']) {
    const html=renderToStaticMarkup(createElement(OrganizationCreator,{fixedKind:kind,initiallyOpen:true}));
    assert.match(html,new RegExp(`type="hidden" name="kind" value="${kind}"`));
    assert.match(html,new RegExp(`Submit ${kind} application`));
    assert.doesNotMatch(html,/<select name="kind"/);
    assert.match(html,/Organization name|Website/);
    assert.match(html,/Tell us about your organization/);
    assert.match(html,/<textarea[^>]*name="review_message"[^>]*required=""[^>]*minLength="20"[^>]*maxLength="2000"/);
  }
  const generic=renderToStaticMarkup(createElement(OrganizationCreator,{}));
  assert.match(generic,/<select name="kind"/);
  assert.match(generic,/Hiring company|College \/ placement team/);
  assert.doesNotMatch(generic,/review_message|Submit company application/);
});
