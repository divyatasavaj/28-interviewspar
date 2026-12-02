import test,{before,after} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router-dom';
import {createServer} from 'vite';

let server,CompanyRequests,InterviewerOpportunityBoard,OpportunityFields,OpportunitySummary;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({default:CompanyRequests,InterviewerOpportunityBoard,OpportunityFields,OpportunitySummary}=await server.ssrLoadModule('/src/components/recruitment/InterviewerOpportunities.jsx'));
});
after(async()=>{await server?.close();});
const render=(Component,props={})=>renderToStaticMarkup(createElement(MemoryRouter,{},createElement(Component,props)));

test('approved companies get a clear request-to-assignment journey and viewers cannot publish',()=>{
  const organization={_id:'company',verification:'approved',access:'owner'};
  const owner=render(CompanyRequests,{organization});
  assert.match(owner,/Publish request → Review applicants → Shortlist → Assign a candidate interview/);
  assert.match(owner,/Create an interviewer request/);
  assert.doesNotMatch(render(CompanyRequests,{organization:{...organization,access:'viewer'}}),/Create an interviewer request/);
  assert.match(render(CompanyRequests,{organization:{...organization,verification:'unverified'}}),/Submit your organization for platform approval/);
});

test('professional requests collect work requirements without candidate or payment details',()=>{
  const html=render(OpportunityFields);
  for(const name of ['title','domain','expertise','experience','volume','description'])assert.match(html,new RegExp(`name="${name}"`));
  assert.doesNotMatch(html,/name="(?:candidate|password|commission|fee|payment)/);
  assert.match(html,/required=""/);
});

test('unapproved professionals see the required verification step before the work board',()=>{
  const html=render(InterviewerOpportunityBoard,{professional:{status:'pending'}});
  assert.match(html,/Complete platform interviewer verification/);
  assert.doesNotMatch(html,/Search company, domain or expertise/);
  assert.match(html,/My work applications/);
});

test('public opportunity cards expose role requirements and safely render company supplied text',()=>{
  const html=render(OpportunitySummary,{opportunity:{title:'<script>unsafe</script>',company_name:'A company',company_verified:true,
    domain:'Backend',expertise:['Backend'],min_experience_years:5,planned_interviews:10,status:'open',description:'Use structured evidence.',opening_title:'Graduate backend'}});
  assert.match(html,/&lt;script&gt;unsafe&lt;\/script&gt;/);
  assert.doesNotMatch(html,/<script>|candidate_email|platform fee|commission/i);
  assert.match(html,/Platform approved/);
  assert.match(html,/Graduate backend/);
});
