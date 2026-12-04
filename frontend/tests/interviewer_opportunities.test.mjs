import test,{before,after} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router-dom';
import {createServer} from 'vite';

let server,CompanyRequests,InterviewerOpportunityBoard,OpportunityFields,OpportunitySummary,EvaluationRubric;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({default:CompanyRequests,InterviewerOpportunityBoard,OpportunityFields,OpportunitySummary,EvaluationRubric}=await server.ssrLoadModule('/src/components/recruitment/InterviewerOpportunities.jsx'));
});
after(async()=>{await server?.close();});
const render=(Component,props={})=>renderToStaticMarkup(createElement(MemoryRouter,{},createElement(Component,props)));

test('approved companies get a posting-to-allocation journey and viewers cannot publish',()=>{
  const organization={_id:'company',verification:'approved',access:'owner'};
  const owner=render(CompanyRequests,{organization});
  assert.match(owner,/Post count, pay and scorecard → Interviewers apply → Accept an applicant → Schedule their interviews/);
  assert.match(owner,/Post interview work/);
  assert.doesNotMatch(owner,/Shortlist|preferred pool|Use for a candidate interview/);
  assert.doesNotMatch(render(CompanyRequests,{organization:{...organization,access:'viewer'}}),/Post interview work/);
  assert.match(render(CompanyRequests,{organization:{...organization,verification:'unverified'}}),/Submit your organization for platform approval/);
});

test('work postings collect interview count and offered pay with requirements, without candidate or platform fee details',()=>{
  const html=render(OpportunityFields,{opening:{domain:'Backend'}});
  for(const name of ['title','domain','expertise','experience','volume','fee','description'])assert.match(html,new RegExp(`name="${name}"`));
  assert.doesNotMatch(html,/name="(?:candidate|password|commission|payment)/);
  assert.match(html,/Offered compensation per interview \(INR\)/);
  assert.match(html,/Total offered compensation/);
  assert.match(html,/<input[^>]*readOnly=""[^>]*name="domain"[^>]*value="Backend"/);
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
    domain:'Backend',expertise:['Backend'],min_experience_years:5,planned_interviews:10,status:'open',description:'Use structured evidence.',opening_title:'Graduate backend',
    terms_complete:true,currency:'INR',currency_decimals:2,fee_per_interview_minor:50000,total_fee_minor:500000,
    evaluation_criteria:[{id:'api',label:'API reasoning',max_score:5,guidance:'Explain retry behavior with an example.'}],evaluation_instructions:'Thirty-minute technical discussion.'}});
  assert.match(html,/&lt;script&gt;unsafe&lt;\/script&gt;/);
  assert.doesNotMatch(html,/<script>|candidate_email|platform fee|commission/i);
  assert.match(html,/Platform approved/);
  assert.match(html,/Graduate backend/);
  assert.match(html,/500\.00 per interview/);
  assert.match(html,/5,000\.00 total offered compensation/);
  assert.match(html,/API reasoning/);
  assert.match(html,/Explain retry behavior with an example/);
  assert.match(html,/Thirty-minute technical discussion/);
  assert.match(html,/No real payments or payouts/);
});

test('the company scorecard identifies scored skills and evidence, and old postings do not imply agreed terms',()=>{
  const rubric=render(EvaluationRubric,{criteria:[{id:'sql',label:'SQL',max_score:10,guidance:'Write a join and explain null results.'}]});
  assert.match(rubric,/Company evaluation scorecard/);
  assert.match(rubric,/Maximum score/);
  assert.match(rubric,/Write a join and explain null results/);
  const legacy=render(OpportunitySummary,{opportunity:{title:'Old posting',domain:'Backend',planned_interviews:5,status:'open'}});
  assert.match(legacy,/company must close it and publish a complete posting/);
  assert.doesNotMatch(legacy,/total offered compensation|₹0/);
});
