export function recruitmentViews(workspace) {
  if(!workspace)return ['inbox','setup'];
  return ['inbox',
    ...(workspace.user?.admin || workspace.organizations?.length?['organizations']:[]),
    ...(workspace.professional || workspace.has_interviewer_bookings || workspace.bookings?.some(row=>row.access==='interviewer')?['professional']:[]),
    ...(workspace.user?.admin?['admin']:[]),'setup'];
}

export function recruitmentView(requested,workspace) {
  if(recruitmentViews(workspace).includes(requested))return requested;
  if(!workspace)return 'inbox';
  if(workspace.invitations?.length || workspace.has_active_candidate_bookings || workspace.bookings?.some(row=>row.access==='candidate' && !['reviewed','cancelled','no_show'].includes(row.status)))return 'inbox';
  if(workspace.user?.admin)return 'admin';
  if(workspace.organizations?.length)return 'organizations';
  if(workspace.professional || workspace.has_interviewer_bookings || workspace.bookings?.some(row=>row.access==='interviewer'))return 'professional';
  return 'inbox';
}

export function acceptedInvitationDestination(invitation,accepted) {
  if(!accepted)return {view:'inbox'};
  if(invitation.kind==='team')return {view:'organizations',org:invitation.org_id};
  if(invitation.kind==='candidate' && invitation.booking_id)return {view:'inbox',interview:invitation.booking_id};
  return {view:'inbox'};
}
