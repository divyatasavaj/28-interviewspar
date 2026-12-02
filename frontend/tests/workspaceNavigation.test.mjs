import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isPracticeAccount,isPracticePath,workspaceAccountLinks,workspaceHome,workspaceMainLinks,workspaceSections,
} from '../src/utils/workspaceNavigation.js';

const account = workspace => ({name:'A person',workspace});
const roles = {
  student:account({is_college_student:true,has_candidate_interviews:true}),
  candidate:account({has_candidate_interviews:true}),
  company:account({organizations:[{id:'company',kind:'company',access:'owner'}]}),
  interviewer:account({professional_status:'approved',has_interviewer_assignments:true}),
  college:account({organizations:[{id:'college',kind:'college',access:'owner'}]}),
  admin:account({admin:true}),
};
const at = (pathname,search='') => ({pathname,search});

test('each primary journey opens its relevant workspace using confirmed access',()=>{
  assert.deepEqual(Object.fromEntries(Object.entries(roles).map(([role,user])=>[role,workspaceHome(user)])),{
    student:'/dashboard',candidate:'/recruitment?view=inbox',company:'/recruitment?view=organizations',
    interviewer:'/recruitment?view=professional',college:'/recruitment?view=organizations',admin:'/recruitment?view=admin',
  });
  assert.equal(workspaceHome(account({has_invitations:true})),'/recruitment?view=inbox');
  assert.equal(workspaceHome(account({has_interviewer_assignments:true})),'/recruitment?view=professional');
  assert.equal(workspaceHome(account({professional_status:'pending'})),'/recruitment?view=professional');
  assert.equal(workspaceHome(account({})),'/dashboard');
});

test('work navigation removes unrelated student and onboarding pages for all staff roles',()=>{
  for (const [role,label] of [['company','Hiring'],['college','Placements'],['interviewer','Interviewer work'],['admin','Administration'],['candidate','My interviews']]) {
    const links=workspaceMainLinks(roles[role],at('/recruitment'));
    assert.deepEqual(links.map(([name])=>name),[label]);
    assert.equal(links.some(([,to])=>['/dashboard','/preparation','/resume-intelligence','/recruitment?view=setup'].includes(to)),false);
    const menu=workspaceAccountLinks(roles[role],at('/recruitment'));
    assert.equal(menu.some(([name])=>name==='Personal practice'),true);
    assert.equal(menu.some(([name])=>name==='Workspace setup'),true);
    assert.equal(menu.some(([name])=>/Resume|Voice/.test(name)),false);
  }
});

test('mixed roles retain their legitimate interview, organization and oversight journeys',()=>{
  const mixed=account({admin:true,organizations:[{kind:'company'},{kind:'college'}],professional_status:'approved',has_candidate_interviews:true});
  assert.deepEqual(workspaceSections(mixed).map(({id})=>id),['inbox','organizations','professional','admin']);
  assert.equal(workspaceSections(mixed).find(({id})=>id==='organizations').label,'Organizations');
  assert.equal(workspaceHome(mixed),'/recruitment?view=admin');
  assert.equal(isPracticeAccount(mixed),false);
});

test('personal practice stays reachable without dominating the default work menu',()=>{
  const links=workspaceMainLinks(roles.company,at('/dashboard'));
  assert.deepEqual(links.map(([name])=>name),['Dashboard','Preparation','Resume intelligence','Reports','Work workspace']);
  assert.equal(links.at(-1)[1],'/recruitment?view=organizations');
  assert.equal(isPracticePath(at('/interview/active/report')),true);
  assert.equal(isPracticePath(at('/account','?tab=resume')),true);
  assert.equal(isPracticePath(at('/account','?tab=reports')),true);
  assert.equal(isPracticePath(at('/account','?tab=preferences&practice=1')),true);
  assert.equal(isPracticePath(at('/account','?tab=preferences')),false);
  assert.equal(isPracticePath(at('/recruitment','?view=professional')),false);
});

test('student navigation keeps practice tools and only relevant recruitment access',()=>{
  assert.equal(isPracticeAccount(roles.student),true);
  assert.deepEqual(workspaceMainLinks(roles.student,at('/dashboard')).map(([name])=>name),[
    'Dashboard','Preparation','Resume intelligence','Reports','My interviews',
  ]);
  assert.equal(workspaceSections(account({})).length,0);
  assert.deepEqual(workspaceMainLinks(null,at('/dashboard')),[]);
  assert.equal(isPracticeAccount(null),false);
});

test('demo labels and email patterns cannot grant company or administrator navigation',()=>{
  const untrustedLabels={name:'Admin',email:'demo.admin@example.com',demo_role:'admin',workspace:{}};
  assert.equal(workspaceHome(untrustedLabels),'/dashboard');
  assert.deepEqual(workspaceSections(untrustedLabels),[]);
});
