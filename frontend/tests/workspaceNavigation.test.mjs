import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isPracticeAccount,isPracticePath,pendingOrganizationApplication,pendingWorkspaceSetup,workspaceAccountLinks,workspaceHome,workspaceMainLinks,workspaceSections,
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
    student:'/dashboard',candidate:'/dashboard',company:'/recruitment?view=organizations',
    interviewer:'/recruitment?view=professional',college:'/recruitment?view=organizations',admin:'/recruitment?view=admin',
  });
  assert.equal(workspaceHome(account({has_invitations:true})),'/dashboard');
  assert.equal(workspaceHome(account({has_interviewer_assignments:true})),'/recruitment?view=professional');
  assert.equal(workspaceHome(account({professional_status:'pending'})),'/recruitment?view=professional');
  assert.equal(workspaceHome(account({})),'/dashboard');
});

test('work navigation removes unrelated student and onboarding pages for all staff roles',()=>{
  for (const [role,label] of [['company','Hiring'],['college','Placements'],['interviewer','Interviewer work'],['admin','Administration']]) {
    const links=workspaceMainLinks(roles[role],at('/recruitment'));
    assert.deepEqual(links.map(([name])=>name),[label]);
    assert.equal(links.some(([,to])=>['/dashboard','/preparation','/resume-intelligence','/recruitment?view=setup'].includes(to)),false);
    const menu=workspaceAccountLinks(roles[role],at('/recruitment'));
    assert.equal(menu.some(([name])=>name==='Personal practice'),true);
    assert.equal(menu.some(([,to])=>to==='/recruitment?view=setup'),false);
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

test('student and candidate accounts share learner tools and an interview inbox',()=>{
  for (const user of [roles.student,roles.candidate,account({has_invitations:true}),account({})]) {
    assert.equal(isPracticeAccount(user),true);
    assert.deepEqual(workspaceMainLinks(user,at('/dashboard')).map(([name])=>name),[
      'Dashboard','Preparation','Resume intelligence','Reports','My interviews',
    ]);
    assert.equal(workspaceAccountLinks(user,at('/dashboard')).some(([name])=>name==='Resume & projects'),true);
  }
  assert.deepEqual(workspaceSections(account({})).map(({id})=>id),['inbox']);
  assert.deepEqual(workspaceMainLinks(null,at('/dashboard')),[]);
  assert.equal(isPracticeAccount(null),false);
});

test('demo labels and email patterns cannot grant company or administrator navigation',()=>{
  const untrustedLabels={name:'Admin',email:'demo.admin@example.com',demo_role:'admin',workspace:{}};
  assert.equal(workspaceHome(untrustedLabels),'/dashboard');
  assert.deepEqual(workspaceSections(untrustedLabels).map(({id})=>id),['inbox']);
});

test('unfinished role registrations resume setup with a visible navigation action',()=>{
  for(const intent of ['company','college','interviewer']) {
    const user={...account({}),workspace_intent:intent};
    const path=`/recruitment?view=setup&kind=${intent}`;
    assert.equal(workspaceHome(user),path);
    assert.equal(isPracticeAccount(user),false);
    assert.deepEqual(workspaceSections(user),[{id:'setup',label:`Complete ${intent} setup`,to:path}]);
    assert.equal(pendingWorkspaceSetup(user),intent);
    assert.deepEqual(workspaceMainLinks(user,at('/recruitment')),[[`Complete ${intent} setup`,path]]);
  }
});

test('registration intent never overrides existing access or creates privileged sections',()=>{
  assert.equal(workspaceHome({...roles.admin,workspace_intent:'company'}),'/recruitment?view=admin');
  assert.equal(workspaceHome({...roles.college,workspace_intent:'interviewer'}),'/recruitment?view=organizations');
  assert.equal(workspaceHome({...roles.interviewer,workspace_intent:'company'}),'/recruitment?view=professional');
  for(const intent of ['company','college','interviewer']) {
    const sections=workspaceSections({...account({}),workspace_intent:intent});
    assert.equal(sections.some(section=>['organizations','professional','admin'].includes(section.id)),false);
  }
  for(const invalid of ['admin','owner','verified','',null]) {
    assert.equal(workspaceHome({...account({}),workspace_intent:invalid}),'/dashboard');
  }
});

test('submitted company college and interviewer profiles stop advertising incomplete setup',()=>{
  for(const intent of ['company','college']) {
    const user={...account({organizations:[{id:intent,kind:intent,access:'owner'}]}),workspace_intent:intent};
    assert.equal(workspaceHome(user),'/recruitment?view=organizations');
    assert.equal(pendingWorkspaceSetup(user),null);
    assert.equal(workspaceSections(user).some(section=>section.id==='setup'),false);
  }
  const interviewer={...account({professional_status:'pending'}),workspace_intent:'interviewer'};
  assert.equal(workspaceHome(interviewer),'/recruitment?view=professional');
  assert.equal(pendingWorkspaceSetup(interviewer),null);
});

test('pending owner applications open their receipt without ready-to-hire navigation',()=>{
  for(const kind of ['company','college']) {
    const organization={id:'application',kind,access:'owner',verification:'pending',registration_application:true};
    const user={...account({organizations:[organization]}),workspace_intent:kind};
    assert.equal(workspaceHome(user),`/recruitment?view=setup&kind=${kind}`);
    assert.equal(isPracticeAccount(user),false);
    assert.deepEqual(workspaceSections(user).map(row=>row.id),[`application-${kind}`]);
    assert.equal(pendingOrganizationApplication([organization],kind),organization);
    assert.equal(pendingOrganizationApplication([organization],'interviewer'),null);
    for(const changed of [{access:'viewer'},{verification:'approved'},{registration_application:false},{kind:kind==='company'?'college':'company'}]) {
      assert.equal(pendingOrganizationApplication([{...organization,...changed}],kind),null);
    }
  }
});

test('existing work stays primary when another organization application is under review',()=>{
  const pending={id:'application',kind:'company',access:'owner',verification:'pending',registration_application:true};
  const actual={id:'college-active',kind:'college',access:'owner',verification:'approved'};
  const mixed={...account({organizations:[pending,actual]}),workspace_intent:'company'};
  assert.equal(workspaceHome(mixed),'/recruitment?view=organizations&org=college-active');
  assert.deepEqual(workspaceSections(mixed).map(row=>row.id),['organizations','application-company']);
  assert.equal(workspaceHome(account({organizations:[pending],professional_status:'approved'})),'/recruitment?view=professional');
  assert.equal(workspaceHome(account({organizations:[pending],admin:true})),'/recruitment?view=admin');
  assert.equal(workspaceHome(account({organizations:[{...pending,verification:'approved'}]})),'/recruitment?view=organizations');
});
