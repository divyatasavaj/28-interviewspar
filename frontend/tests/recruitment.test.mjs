import test from 'node:test';
import assert from 'node:assert/strict';
import {parseCandidatesCsv} from '../src/utils/recruitmentCsv.js';
import {amountToMinor,basisPoints,readWindow} from '../src/utils/recruitment.js';
import {acceptedInvitationDestination,recruitmentView,recruitmentViews} from '../src/utils/recruitmentNavigation.js';

test('recruitment opens the relevant workspace instead of an empty invitation list',()=>{
  assert.equal(recruitmentView(null,{user:{admin:true}}),'admin');
  assert.equal(recruitmentView(null,{organizations:[{_id:'org'}]}),'organizations');
  assert.equal(recruitmentView(null,{professional:{status:'pending'}}),'professional');
  assert.equal(recruitmentView(null,{bookings:[{access:'interviewer',status:'offered'}]}),'professional');
  assert.equal(recruitmentView(null,{}),'inbox');
});

test('explicit interview links work while the default stays with the primary work role',()=>{
  assert.equal(recruitmentView('inbox',{user:{admin:true}}),'inbox');
  assert.equal(recruitmentView('admin',{}),'inbox');
  assert.equal(recruitmentView(null,{user:{admin:true},invitations:[{}]}),'admin');
  assert.equal(recruitmentView(null,{organizations:[{}],bookings:[{access:'candidate',status:'scheduled'}]}),'organizations');
  assert.equal(recruitmentView('inbox',{organizations:[{}],bookings:[{access:'candidate',status:'scheduled'}]}),'inbox');
  assert.equal(recruitmentView(null,{organizations:[{}],bookings:[{access:'candidate',status:'reviewed'}]}),'organizations');
});

test('recruitment removes unrelated sections while preserving setup and mixed-role access',()=>{
  assert.deepEqual(recruitmentViews({}),['inbox','setup']);
  assert.equal(recruitmentView('professional',{}),'inbox');
  assert.equal(recruitmentView('organizations',{}),'inbox');
  assert.equal(recruitmentView('setup',{}),'setup');
  assert.equal(recruitmentView('organizations',{user:{admin:true}}),'organizations');
  const mixed={user:{admin:true},professional:{status:'approved'},organizations:[{}],has_active_candidate_bookings:true};
  assert.deepEqual(recruitmentViews(mixed),['inbox','organizations','professional','admin','setup']);
  for(const view of recruitmentViews(mixed))assert.equal(recruitmentView(view,mixed),view);
});

test('accepting routes candidates to their interview and teammates to their organization',()=>{
  assert.deepEqual(acceptedInvitationDestination({kind:'candidate',booking_id:'interview'},true),{view:'inbox',interview:'interview'});
  assert.deepEqual(acceptedInvitationDestination({kind:'team',org_id:'org'},true),{view:'organizations',org:'org'});
  assert.deepEqual(acceptedInvitationDestination({kind:'college',org_id:'org'},true),{view:'inbox'});
  assert.deepEqual(acceptedInvitationDestination({kind:'candidate',booking_id:'interview'},false),{view:'inbox'});
});

test('CSV accepts reordered headers, quoted commas, escaped quotes, BOM and CRLF',()=>{
  const rows=parseCandidatesCsv('\uFEFF"email",name,round\r\nAda@example.com,"Ada, ""A""",Technical\r\n');
  assert.deepEqual(rows,[{name:'Ada, "A"',email:'ada@example.com',round_label:'Technical'}]);
});

test('CSV detects duplicate recipient/round pairs while allowing distinct rounds',()=>{
  assert.throws(()=>parseCandidatesCsv('name,email,round\nA,a@example.com,HR\nB,A@example.com,hr'),/duplicate/i);
  assert.equal(parseCandidatesCsv('name,email,round\nA,a@example.com,HR\nA,a@example.com,Technical').length,2);
});

test('CSV rejects malformed quotes, ambiguous headers, missing cells and invalid emails',()=>{
  for(const csv of ['name,email\n"A,a@example.com','name,email\nA"B,a@example.com',
    'name,email\n"A"bad,a@example.com','name,email,email\nA,a@example.com,a@example.com',
    'name,email\nA','name,email\nA,not-an-email'])assert.throws(()=>parseCandidatesCsv(csv));
});

test('candidate imports are bounded and default only the optional round label',()=>{
  assert.equal(parseCandidatesCsv('email,name\na@example.com,A')[0].round_label,'Technical round');
  assert.throws(()=>parseCandidatesCsv('x'.repeat(256001)),/256 KB/);
  assert.throws(()=>parseCandidatesCsv('name,email\n'+Array.from({length:101},(_,i)=>`A,a${i}@example.com`).join('\n')),/100/);
});

test('money input preserves paise and rejects extra precision, signs, exponent notation and overflow',()=>{
  assert.equal(amountToMinor('1234.05'),123405);
  assert.equal(amountToMinor('0'),0);
  assert.equal(amountToMinor('1.5',3),1500);
  for(const value of ['1.001','-1','1e6','NaN','',String(Number.MAX_SAFE_INTEGER)])assert.throws(()=>amountToMinor(value));
});

test('tax input preserves unknown rates and bounds explicitly entered percentages',()=>{
  assert.equal(basisPoints(''),null);
  assert.equal(basisPoints('0'),0);
  assert.equal(basisPoints('18.25'),1825);
  assert.throws(()=>basisPoints('100.01'));
});

test('multiple availability windows preserve local-to-UTC conversion and reject reversed windows',()=>{
  const form=new FormData();
  form.append('window_start','2030-01-01T23:50:00+05:30');form.append('window_end','2030-01-02T00:20:00+05:30');
  form.append('window_start','2030-01-03T10:00:00Z');form.append('window_end','2030-01-03T11:00:00Z');
  const rows=readWindow(form);
  assert.equal(rows.length,2);assert.equal(rows[0].start,'2030-01-01T18:20:00.000Z');
  form.set('window_end','2029-01-01T00:00:00Z');
  assert.throws(()=>readWindow(form),/end after/);
});
