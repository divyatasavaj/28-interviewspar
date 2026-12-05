// Navigation follows server-confirmed work, rather than an account's email or demo label.
import {nextRegistrationPath,validRegistrationIntent} from './registration.js';

function facts(user) { return user?.workspace || {}; }

export function pendingOrganizationApplication(organizations,kind) {
  if(!['company','college'].includes(kind))return null;
  return organizations?.find(org=>org.kind===kind && org.access==='owner'
    && org.verification==='pending' && org.registration_application===true) || null;
}

function establishedOrganizations(organizations=[]) {
  return organizations.filter(org=>!pendingOrganizationApplication([org],org.kind));
}

function organizationDestination(organizations,allOrganizations) {
  const selected=organizations[0]?.id || organizations[0]?._id;
  return '/recruitment?view=organizations'+(organizations.length!==allOrganizations.length && selected?`&org=${encodeURIComponent(selected)}`:'');
}

export function pendingWorkspaceSetup(user) {
  const access=facts(user), intent=validRegistrationIntent(user?.workspace_intent);
  if(!user || access.admin || intent==='learner')return null;
  const hasProfile=intent==='interviewer'
    ? access.professional_status || access.has_interviewer_assignments
    : access.organizations?.some(org=>org.kind===intent);
  return hasProfile?null:intent;
}

export function workspaceSections(user) {
  if (!user) return [];
  const access = facts(user), allOrganizations=access.organizations || [];
  const organizations=establishedOrganizations(allOrganizations);
  const sections = [];
  if (isPracticeAccount(user) || access.has_invitations || access.has_candidate_interviews || access.is_college_student) {
    sections.push({id:'inbox',label:'My interviews',to:'/recruitment?view=inbox'});
  }
  if (organizations.length) {
    const kinds = new Set(organizations.map(org => org.kind));
    const label = kinds.size > 1 ? 'Organizations' : kinds.has('college') ? 'Placements' : 'Hiring';
    sections.push({id:'organizations',label,to:organizationDestination(organizations,allOrganizations)});
  }
  if (access.professional_status || access.has_interviewer_assignments) {
    sections.push({id:'professional',label:'Interviewer work',to:'/recruitment?view=professional'});
  }
  if (access.admin) sections.push({id:'admin',label:'Administration',to:'/recruitment?view=admin'});
  for(const kind of ['company','college']) {
    if(pendingOrganizationApplication(allOrganizations,kind)) {
      sections.push({id:`application-${kind}`,label:`${kind==='college'?'College':'Company'} application`,to:nextRegistrationPath(kind)});
    }
  }
  const setup=pendingWorkspaceSetup(user);
  if(setup)sections.push({id:'setup',label:`Complete ${setup} setup`,to:nextRegistrationPath(setup)});
  return sections;
}

export function workspaceHome(user) {
  const access = facts(user);
  if (access.admin) return '/recruitment?view=admin';
  const allOrganizations=access.organizations || [], organizations=establishedOrganizations(allOrganizations);
  if (organizations.length) return organizationDestination(organizations,allOrganizations);
  if (access.professional_status || access.has_interviewer_assignments) return '/recruitment?view=professional';
  const application=allOrganizations.find(org=>pendingOrganizationApplication([org],org.kind));
  if(application)return nextRegistrationPath(application.kind);
  const setup=pendingWorkspaceSetup(user);
  if(setup)return nextRegistrationPath(setup);
  return '/dashboard';
}

export function isPracticeAccount(user) {
  return Boolean(user) && workspaceHome(user) === '/dashboard';
}

export function isPracticePath(location) {
  const pathname = location?.pathname || '';
  if (['/dashboard','/preparation','/resume-intelligence','/interview-type','/interview-complete'].includes(pathname)
      || pathname === '/interview' || pathname.startsWith('/interview/')) return true;
  if (pathname !== '/account') return false;
  const query = new URLSearchParams(location.search || '');
  return query.get('practice') === '1' || ['resume','reports'].includes(query.get('tab'));
}

export function workspaceMainLinks(user, location) {
  if (!user) return [];
  const sections = workspaceSections(user);
  if (!isPracticeAccount(user) && !isPracticePath(location)) return sections.map(({label,to}) => [label,to]);
  const links = [['Dashboard','/dashboard'],['Preparation','/preparation'],['Resume intelligence','/resume-intelligence'],['Reports','/account?tab=reports']];
  if (isPracticeAccount(user)) return [...links,...sections.map(({label,to}) => [label,to])];
  return [...links,['Work workspace',workspaceHome(user)]];
}

export function workspaceAccountLinks(user, location) {
  const practice = isPracticeAccount(user) || isPracticePath(location);
  return [
    ['Personal profile',practice ? '/account?tab=profile&practice=1' : '/account?tab=profile'],
    ...(practice ? [['Resume & projects','/account?tab=resume']] : [['Personal practice','/dashboard']]),
    [practice ? 'Voice & preferences' : 'Preferences',practice ? '/account?tab=preferences&practice=1' : '/account?tab=preferences'],
    ['Data & privacy','/privacy/requests'],
    ...(isPracticeAccount(user) ? [['Set up a work account','/recruitment?view=setup']] : []),
  ];
}
