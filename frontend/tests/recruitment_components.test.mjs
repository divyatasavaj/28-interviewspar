import test,{after,before} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {createServer} from 'vite';

let server,Assignment,Attendance,ReleaseFeedback,FinancialControls,QuoteBreakdown;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({Assignment,Attendance,ReleaseFeedback}=await server.ssrLoadModule('/src/components/recruitment/InterviewDetail.jsx'));
  ({FinancialControls,QuoteBreakdown}=await server.ssrLoadModule('/src/components/recruitment/Finance.jsx'));
});
after(async()=>{await server?.close();});

const render=(Component,props)=>renderToStaticMarkup(createElement(Component,props));
const booking={_id:'interview-one',version:3,status:'scheduled',access:'candidate',
  job_snapshot:{domain:'Backend'},availability:[],candidate_joined_at:null,interviewer_joined_at:null};

test('customer quotations show bundled payable amounts and keep internal pricing admin-only',()=>{
  const quote={currency:'INR',currency_decimals:2,base_fee_minor:100000,company_fee_minor:10000,
    company_subtotal_minor:110000,company_tax_minor:1800,company_total_minor:111800,
    commission_minor:10000,interviewer_compensation_minor:90000,interviewer_tax_minor:1800,
    withholding_minor:1000,interviewer_net_minor:87200};
  const company=render(QuoteBreakdown,{quote:{...quote,audience:'company'}});
  assert.match(company,/Interview service|Total payable/);
  assert.doesNotMatch(company,/Company service fee|Platform commission|Interviewer gross fee|Interviewer net compensation/);
  const expert=render(QuoteBreakdown,{quote:{...quote,audience:'interviewer'}});
  assert.match(expert,/Agreed compensation|Tax deduction|Withholding|Net payable/);
  assert.doesNotMatch(expert,/Company service fee|Platform commission|Interviewer gross fee|Company total/);
  assert.match(render(QuoteBreakdown,{quote:{...quote,audience:'admin'}}),/Company service fee|Platform commission/);
});

test('participants confirm attendance once and retain a visible confirmation',()=>{
  const waiting=render(Attendance,{booking});
  assert.match(waiting,/Confirm I joined the interview/);
  const confirmed=render(Attendance,{booking:{...booking,candidate_joined_at:'2030-01-01T10:00:00Z'}});
  assert.match(confirmed,/Your attendance is confirmed/);
  assert.doesNotMatch(confirmed,/Confirm I joined the interview|type="submit"/);
  const interviewer=render(Attendance,{booking:{...booking,status:'in_progress',access:'interviewer',interviewer_joined_at:'2030-01-01T10:00:00Z'}});
  assert.match(interviewer,/Your attendance is confirmed/);
  assert.doesNotMatch(interviewer,/Confirm I joined the interview/);
});

test('hiring staff can inspect attendance without confirming on behalf of participants',()=>{
  const html=render(Attendance,{booking:{...booking,access:'owner'}});
  assert.match(html,/Candidate attendance|Interviewer attendance/);
  assert.doesNotMatch(html,/type="submit"|Your attendance is confirmed/);
  assert.equal(render(Attendance,{booking:{...booking,status:'reviewed'}}),'');
});

test('scheduling requires accepted work rather than an arbitrary interviewer selection',()=>{
  const html=render(Assignment,{booking,allocations:[]});
  assert.match(html,/No accepted batch with available capacity/);
  assert.match(html,/Post interview work and accept an application/);
  assert.doesNotMatch(html,/<form|Offer interview assignment/);
  const available=render(Assignment,{booking,allocations:[{_id:'award',title:'Backend interview batch',allocated_interviewer_name:'Backend expert',remaining_interviews:5,allocation_snapshot:{fee_per_interview_minor:50000},interviewer_profile:{name:'Backend expert',availability:[]}}]});
  assert.match(available,/Backend expert/);
  assert.match(available,/Accepted interview batch/);
  assert.doesNotMatch(available,/Verified interviewer|Choose matching expertise/);
  assert.match(available,/Offer interview assignment/);
});

test('a missing pricing policy explains setup and cannot create a quotation with an empty selector',()=>{
  const html=render(FinancialControls,{booking:{...booking,status:'offered'},policies:[]});
  assert.match(html,/Create a test pricing policy in Administration/);
  assert.match(html,/No default prices or commissions/);
  assert.doesNotMatch(html,/name="policy"|type="submit"/);
});

test('releasing a corrected evaluation clearly distinguishes current and previously shared revisions',()=>{
  const html=render(ReleaseFeedback,{booking:{...booking,status:'reviewed',evaluation:{revision:2},
    feedback_released:true,released_evaluation_revision:1,feedback_up_to_date:false}});
  assert.match(html,/Evaluation revision 2 has not been released/);
  assert.match(html,/candidate still sees revision 1/);
  assert.match(html,/Release updated feedback/);
  assert.match(html,/<details[^>]* open=""/);
});

test('a changed hiring decision needs release even when the evaluation revision is unchanged',()=>{
  const html=render(ReleaseFeedback,{booking:{...booking,status:'reviewed',evaluation:{revision:1},
    feedback_released:true,released_evaluation_revision:1,feedback_up_to_date:false}});
  assert.match(html,/latest company decision has not been released/);
  assert.doesNotMatch(html,/Evaluation revision 1 has not been released|Feedback is up to date/);
});

test('up-to-date feedback retains saved college sharing and permits an intentional sharing update',()=>{
  const html=render(ReleaseFeedback,{booking:{...booking,status:'reviewed',evaluation:{revision:1},college_id:'college-one',
    feedback_released:true,released_evaluation_revision:1,release_to_college:true,feedback_up_to_date:true}});
  assert.match(html,/Feedback is up to date/);
  assert.match(html,/Update feedback sharing|Update released feedback/);
  assert.match(html,/<input[^>]*checked=""[^>]*name="share_college"|<input[^>]*name="share_college"[^>]*checked=""/);
  assert.doesNotMatch(html,/<details[^>]* open=""/);
});
