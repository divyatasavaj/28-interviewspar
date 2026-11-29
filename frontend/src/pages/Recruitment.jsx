import {useEffect,useRef,useState} from 'react';
import {Link,useLocation,useNavigate,useSearchParams} from 'react-router-dom';
import DashboardNavbar from '../components/DashboardNavbar';
import Organizations,{OrganizationCreator} from '../components/recruitment/Organizations';
import ProfessionalWork from '../components/recruitment/ProfessionalWork';
import Administration from '../components/recruitment/Administration';
import Inbox,{InvitationReview} from '../components/recruitment/Inbox';
import InterviewDetail from '../components/recruitment/InterviewDetail';
import Notifications from '../components/recruitment/Notifications';
import {Field,ResourceStatus} from '../components/recruitment/shared';
import {dateLabel} from '../utils/recruitment';
import {acceptedInvitationDestination,recruitmentView} from '../utils/recruitmentNavigation';
import {useResource} from '../components/recruitment/useRecruitmentResource';
import '../styles/recruitment.css';

export default function Recruitment() {
  const [revision,setRevision]=useState(0);
  const [workspaceRevision,setWorkspaceRevision]=useState(0);
  const [notice,setNotice]=useState('');
  const [params]=useSearchParams();
  const location=useLocation(),navigate=useNavigate();
  const requestedView=params.get('view');
  const organizationId=params.get('org');
  const bookingId=params.get('interview');
  const invitationId=params.get('invite');
  const token=new URLSearchParams(location.hash.slice(1)).get('token');
  const workspace=useResource('/workspace',workspaceRevision);
  const view=recruitmentView(requestedView,workspace.data);
  useEffect(()=>{
    if(!workspace.data || ['inbox','organizations','professional','admin'].includes(requestedView))return;
    const query=new URLSearchParams(location.search);query.set('view',view);
    navigate({pathname:location.pathname,search:'?'+query,hash:location.hash},{replace:true});
  },[workspace.data,requestedView,view,location.pathname,location.search,location.hash,navigate]);
  const selectedId=organizationId || workspace.data?.organizations[0]?._id;
  const organization=useResource(view==='organizations' && selectedId?'/organizations/'+selectedId:null,revision);
  const cases=useResource('/cases',revision);
  const detail=useRef(null);
  const hasWorkspace=Boolean(workspace.data);
  useEffect(()=>{
    if(!bookingId && !invitationId)return;
    detail.current?.focus({preventScroll:true});
    detail.current?.scrollIntoView({block:'start',behavior:'instant'});
  },[bookingId,invitationId,hasWorkspace]);
  useEffect(()=>{
    let lastRefresh=performance.now();
    const refreshOnReturn=()=>{
      const stamp=performance.now();
      if(document.visibilityState!=='visible' || stamp-lastRefresh<1000)return;
      lastRefresh=stamp;setRevision(value=>value+1);setWorkspaceRevision(value=>value+1);
    };
    window.addEventListener('focus',refreshOnReturn);
    document.addEventListener('visibilitychange',refreshOnReturn);
    return()=>{window.removeEventListener('focus',refreshOnReturn);document.removeEventListener('visibilitychange',refreshOnReturn);};
  },[]);
  const refresh=result=>{
    if(typeof result?.message==='string' && !result._id)setNotice(result.message);
    setRevision(value=>value+1);
  };
  const refreshWorkspace=result=>{refresh(result);setWorkspaceRevision(value=>value+1);};
  function change(next,replace=false){
    setNotice('');
    const query=new URLSearchParams(next);
    navigate({pathname:'/recruitment',search:'?'+query,hash:''},{replace});
  }
  const openInterview=id=>change({view,...(selectedId?{org:selectedId}:{}),interview:id});
  const closeInterview=()=>change({view,...(selectedId?{org:selectedId}:{})});
  const afterAcceptance=(result,invitation,accepted)=>{
    refreshWorkspace();change(acceptedInvitationDestination(invitation,accepted),true);
    setNotice(result?.message || 'Invitation updated.');
  };
  const user=workspace.data?.user;
  const tabs=[['inbox','My interviews & invites'],['organizations','Organizations'],['professional','Interviewer work'],...(user?.admin?[['admin','Administration']]:[])];
  return <div className="recruitment">
    <DashboardNavbar name={user?.name}/>
    <main className="workspace-page recruit-page page-enter">
      <header className="page-heading"><div><p className="section-kicker">Recruitment workspace</p><h1>Bring the right people together.</h1><p>Manage company interviews, verified professionals, and candidate progress.</p></div>
        <div className="recruit-inline-actions"><button className="text-action" type="button" disabled={workspace.loading} onClick={refreshWorkspace}>Refresh workspace</button><Link className="text-action" to="/dashboard">Personal practice</Link></div></header>
      <p className="recruit-test-banner" role="status"><strong>Financial test mode</strong> · Quotations and transactions are simulated. No real charges, transfers, or payouts. Interviews use company-provided meeting links.</p>
      <ResourceStatus resource={workspace}/>
      {notice && <div className="recruit-save-notice" role="status"><span>{notice}</span><button type="button" className="text-action" aria-label="Dismiss confirmation" onClick={()=>setNotice('')}>Dismiss</button></div>}
      {workspace.data && <>
        {!user.email_verified && <p className="recruit-test-banner">Verify your email before creating or managing an organization, accepting invitations, or receiving professional approval. <Link className="text-action" to="/account?tab=profile">Open email verification</Link></p>}
        <nav className="page-tabs" aria-label="Recruitment sections">{tabs.map(([key,label])=><Link key={key} to={'/recruitment?'+new URLSearchParams({view:key,...(key==='organizations' && selectedId?{org:selectedId}:{})})} onClick={()=>setNotice('')} aria-current={view===key?'page':undefined}>{label}</Link>)}</nav>
        <Notifications revision={revision} onOpen={openInterview}/>
        {!invitationId && !bookingId && <p className="recruit-step">{view==='inbox'?'Invited to an interview? Review your invitation below, share your availability, and follow the confirmed schedule.':view==='organizations'?'Hiring or coordinating placements? Choose an organization or create one below, then add an opening or invite students.':view==='professional'?'Want to conduct interviews? Apply with your professional experience, then manage approved assignments here.':'Review verification evidence, configure test quotations, and resolve cases from this workspace.'}</p>}
        {(invitationId || bookingId) && <div ref={detail} className="recruit-detail-anchor" tabIndex={-1} aria-label={invitationId?'Invitation details':'Interview details'}>
          {invitationId && <InvitationReview key={invitationId} invitationId={invitationId} token={token} revision={revision} onDone={afterAcceptance}/>}
          {bookingId && <InterviewDetail key={bookingId} bookingId={bookingId} revision={revision} onRefresh={refresh} onClose={closeInterview} isAdmin={user.admin}/>}
        </div>}
        {view==='inbox' && <Inbox workspace={workspace.data} revision={revision} onOpen={openInterview} onInvitation={id=>change({view:'inbox',invite:id})}/>}
        {view==='professional' && <ProfessionalWork workspace={workspace.data} revision={revision} onRefresh={refreshWorkspace} onOpen={openInterview}/>}
        {view==='organizations' && <>
          {!!workspace.data.organizations.length && <Field label="Your organization"><select id="recruitment-org-select" value={selectedId || ''} onChange={event=>change({view:'organizations',org:event.target.value})}>{workspace.data.organizations.map(org=><option key={org._id} value={org._id}>{org.name} · {org.access}</option>)}</select></Field>}
          <ResourceStatus resource={organization}/>
          {organization.data && <Organizations key={organization.data._id} organization={organization.data} revision={revision} onRefresh={refreshWorkspace} onOpen={openInterview}/>}
          <OrganizationCreator onCreated={org=>{refreshWorkspace();change({view:'organizations',org:org._id});}}/>
        </>}
        {view==='admin' && (user.admin?<Administration revision={revision} onRefresh={refresh} onOpen={openInterview} userId={user.id}/>:<p role="alert">Administrator permission is required.</p>)}
        {!!cases.data?.items.length && view!=='admin' && <details className="recruit-panel recruit-disclosure"><summary>My support cases</summary>
          {cases.data.items.map(item=><article key={item._id}><h3>{item.kind.replaceAll('_',' ')} · {item.status}</h3><p>{item.message}</p><small>{dateLabel(item.created_at)}</small>{item.resolution && <p>{item.resolution}</p>}</article>)}
        </details>}
      </>}
    </main>
  </div>;
}
