// Navigation follows server-confirmed work, rather than an account's email or demo label.
function facts(user) { return user?.workspace || {}; }

export function workspaceSections(user) {
  if (!user) return [];
  const access = facts(user), organizations = access.organizations || [];
  const sections = [];
  if (access.has_invitations || access.has_candidate_interviews || access.is_college_student) {
    sections.push({id:'inbox',label:'My interviews',to:'/recruitment?view=inbox'});
  }
  if (organizations.length) {
    const kinds = new Set(organizations.map(org => org.kind));
    const label = kinds.size > 1 ? 'Organizations' : kinds.has('college') ? 'Placements' : 'Hiring';
    sections.push({id:'organizations',label,to:'/recruitment?view=organizations'});
  }
  if (access.professional_status || access.has_interviewer_assignments) {
    sections.push({id:'professional',label:'Interviewer work',to:'/recruitment?view=professional'});
  }
  if (access.admin) sections.push({id:'admin',label:'Administration',to:'/recruitment?view=admin'});
  return sections;
}

export function workspaceHome(user) {
  const access = facts(user);
  if (access.admin) return '/recruitment?view=admin';
  if (access.organizations?.length) return '/recruitment?view=organizations';
  if (access.professional_status || access.has_interviewer_assignments) return '/recruitment?view=professional';
  if (access.is_college_student) return '/dashboard';
  if (access.has_candidate_interviews || access.has_invitations) return '/recruitment?view=inbox';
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
    ['Workspace setup','/recruitment?view=setup'],
  ];
}
