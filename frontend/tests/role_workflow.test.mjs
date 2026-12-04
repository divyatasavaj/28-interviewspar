import test,{before,after} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router-dom';
import {createServer} from 'vite';

let server,Administration,ProfessionalWork;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({default:Administration}=await server.ssrLoadModule('/src/components/recruitment/Administration.jsx'));
  ({default:ProfessionalWork}=await server.ssrLoadModule('/src/components/recruitment/ProfessionalWork.jsx'));
});
after(async()=>{await server?.close();});
const render=(Component,props,url)=>renderToStaticMarkup(createElement(MemoryRouter,{initialEntries:[url]},createElement(Component,props)));

test('admin starts with organization onboarding and can open interviews directly',()=>{
  const initial=render(Administration,{userId:'admin'},'/recruitment?view=admin');
  assert.match(initial,/Company &amp; college onboarding/);
  assert.doesNotMatch(initial,/name="policy"|All recruitment interviews|Request timing &amp; reminders/);
  const interviews=render(Administration,{userId:'admin'},'/recruitment?view=admin&section=interviews');
  assert.match(interviews,/All recruitment interviews/);
  assert.match(interviews,/Search interviews/);
  assert.doesNotMatch(interviews,/Company &amp; college onboarding/);
});

test('interviewer profile deep link includes review reason without mixing in assignments',()=>{
  const props={workspace:{professional:{status:'rejected',headline:'Backend engineer',experience_years:5,expertise:['Backend'],evidence:'Experienced backend developer and mentor.',verification_note:'Please add a current work profile link.',availability:[]}},onOpen:()=>{}};
  const profile=render(ProfessionalWork,props,'/recruitment?view=professional&section=profile');
  assert.match(profile,/Please add a current work profile link/);
  assert.match(profile,/Resubmit application/);
  assert.doesNotMatch(profile,/Assigned interviews|Test records only/);
  const assignments=render(ProfessionalWork,props,'/recruitment?view=professional&section=assignments');
  assert.match(assignments,/Assigned interviews/);
  assert.match(assignments,/View application/);
  assert.doesNotMatch(assignments,/Resubmit application|Professional headline/);
});
