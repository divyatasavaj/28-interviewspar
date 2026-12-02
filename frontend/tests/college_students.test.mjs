import test,{before,after} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router-dom';
import {createServer} from 'vite';

let server,StudentStatusTable,CollegeCohortSummary,studentStatusPath;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({StudentStatusTable,CollegeCohortSummary,studentStatusPath}=await server.ssrLoadModule('/src/components/recruitment/CollegeStudents.jsx'));
});
after(async()=>{await server?.close();});
const render=(Component,props)=>renderToStaticMarkup(createElement(MemoryRouter,{},createElement(Component,props)));

test('roster search and pages retain the college scope and independent filters',()=>{
  const path=studentStatusPath('college/a',{q:'Ada & SQL',participation:'accepted',screening:'passed',offset:125});
  const parsed=new URL('http://local'+path);
  assert.equal(parsed.pathname,'/organizations/college%2Fa/student-status');
  assert.equal(parsed.searchParams.get('q'),'Ada & SQL');
  assert.equal(parsed.searchParams.get('participation'),'accepted');
  assert.equal(parsed.searchParams.get('screening'),'passed');
  assert.equal(parsed.searchParams.get('offset'),'125');
  assert.equal(parsed.searchParams.get('limit'),'25');
});

test('whole-roster summaries remain distinct from filtered student results',()=>{
  const html=render(CollegeCohortSummary,{summary:{students:151,accepted:140,invited:11,screened_passed:95,employer_sharing:122},interviews:{total:80,scheduled:12,reviewed:50}});
  assert.match(html,/151|140|95|122/);
  assert.match(html,/whole college roster|only change the student list/);
  assert.match(html,/consented recruitment activity/);
});

test('student rows show participation screening sharing and interview status together',()=>{
  const html=render(StudentStatusTable,{items:[{_id:'student',name:'Ada',email:'ada@example.com',status:'accepted',screening:'passed',share_with_employers:true,interview_count:3,
    latest_interview:{status:'scheduled',start:'2030-01-01T10:00:00Z'}}],organization:{_id:'college'}});
  for(const label of ['Ada','ada@example.com','Joined','passed','Allowed','scheduled','View student'])assert.match(html,new RegExp(label));
  assert.match(html,/aria-expanded="false"/);
});

test('an unreleased company outcome is not presented as college feedback',()=>{
  const base={_id:'student',name:'Ada',email:'ada@example.com',status:'accepted',screening:'passed',share_with_employers:true,interview_count:1};
  const hidden=render(StudentStatusTable,{items:[{...base,latest_interview:{status:'reviewed',decision:'hire',feedback_released:false,internal_notes:'PRIVATE COMPANY NOTE'},private_practice:'PRIVATE REPORT'}]});
  assert.doesNotMatch(hidden,/Released outcome|PRIVATE COMPANY NOTE|PRIVATE REPORT|>hire</);
  const released=render(StudentStatusTable,{items:[{...base,latest_interview:{status:'reviewed',decision:'shortlist',feedback_released:true}}]});
  assert.match(released,/Released outcome: shortlist/);
});
