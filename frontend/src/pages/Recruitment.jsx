import {useEffect,useRef,useState} from 'react';
import {Link,useLocation,useNavigate,useSearchParams} from 'react-router-dom';
import DashboardNavbar from '../components/DashboardNavbar';
import Organizations,{OrganizationCreator} from '../components/recruitment/Organizations';
import ProfessionalWork from '../components/recruitment/ProfessionalWork';
import Administration from '../components/recruitment/Administration';
import Inbox,{InvitationReview} from '../components/recruitment/Inbox';
import InterviewDetail from '../components/recruitment/InterviewDetail';
import {ActionSummary} from '../components/recruitment/ReleaseTools';
import Notifications from '../components/recruitment/Notifications';
import {Field,ResourceStatus} from '../components/recruitment/shared';
import {dateLabel} from '../utils/recruitment';
import {acceptedInvitationDestination,recruitmentView} from '../utils/recruitmentNavigation';
import {useResource} from '../components/recruitment/useRecruitmentResource';
import {useWorkspace} from '../WorkspaceContext';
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
  const {refresh:refreshNavigation}=useWorkspace();
  const view=recruitmentView(requestedView,workspace.data);
  const workspaceCurrent=workspace.current;
  useEffect(()=>{
    if(!workspaceCurrent || requestedView===view)return;
    const query=new URLSearchParams(location.search);query.set('view',view);
    navigate({pathname:location.pathname,search:'?'+query,hash:location.hash},{replace:true});
  },[workspaceCurrent,requestedView,view,location.pathname,location.search,location.hash,navigate]);
  const selectedId=organizationId || workspace.data?.organizations[0]?._id;
  const organization=useResource(view==='organizations' && selectedId && !bookingId && !invitationId?'/organizations/'+selectedId:null,revision);
  const cases=useResource(workspace.data && !bookingId && !invitationId && view!=='admin' && view!=='setup'?'/cases':null,revision);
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
  const refreshWorkspace=result=>{refresh(result);setWorkspaceRevision(value=>value+1);refreshNavigation().catch(()=>{});};
  function change(next,replace=false){
    setNotice('');
    const query=new URLSearchParams(next);
    navigate({pathname:'/recruitment',search:'?'+query,hash:''},{replace});
  }
  const currentSection=params.get('section');
  const currentOpening=params.get('opening');
  const parentQuery={view,...(selectedId?{org:selectedId}:{}),...(currentSection?{section:currentSection}:{}),...(currentOpening?{opening:currentOpening}:{})};
  const openInterview=id=>change({...parentQuery,interview:id});
  const closeInterview=()=>change(parentQuery);
  const afterAcceptance=(result,invitation,accepted)=>{
    refreshWorkspace();change(acceptedInvitationDestination(invitation,accepted),true);
    setNotice(result?.message || 'Invitation updated.');
  };
  const user=workspace.data?.user;
  const selectedOrganization=workspace.data?.organizations.find(org=>org._id===selectedId);
  const headings={
    inbox:['My interviews','Accept invitations, share availability, join interviews and view released feedback.'],
    organizations:selectedOrganization?.kind==='college'?['College placements','Screen students, refer them to partner companies and follow consented placement progress.']:['Company hiring','Create an opening, invite candidates, book interviews and review evaluations.'],
    professional:['Interviewer workspace','Manage your assignments, availability, evaluations and earnings.'],
    admin:['Platform administration','Review verification, oversee interviews and manage test finance and support cases.'],
    setup:['Set up a workspace','Choose this only if you want to hire, coordinate placements or conduct interviews.'],
  };
  const [title,description]=headings[view];
  const showList=!invitationId && !bookingId;
  return <div className="recruitment" data-workspace={view} data-org-kind={selectedOrganization?.kind}>
    <DashboardNavbar name={user?.name}/>
    <main className="workspace-page recruit-page page-enter">
      <header className="page-heading"><div><p className="section-kicker">Recruitment workspace</p><h1>{title}</h1><p>{description}</p></div>
        <button className="text-action" type="button" disabled={workspace.loading} onClick={refreshWorkspace}>Refresh</button></header>
      {(view==='admin' || view==='professional' || (view==='organizations' && selectedOrganization?.kind==='company')) && <p className="recruit-test-banner" role="status"><strong>Financial test mode</strong> · No real charges, transfers or payouts. Interviews use company-provided meeting links.</p>}
      <ResourceStatus resource={workspace}/>
      {notice && <div className="recruit-save-notice" role="status"><span>{notice}</span><button type="button" className="text-action" aria-label="Dismiss confirmation" onClick={()=>setNotice('')}>Dismiss</button></div>}
      {workspace.data && <>
        {!user.email_verified && <p className="recruit-test-banner">Verify your email before creating or managing an organization, accepting invitations, or receiving professional approval. <Link className="text-action" to="/account?tab=profile">Open email verification</Link></p>}
        {showList && view!=='setup' && <div className="recruit-workflow-overview"><ActionSummary revision={revision}/><Notifications revision={revision} onOpen={openInterview} onChange={refresh}/></div>}
        {(invitationId || bookingId) && <div ref={detail} className="recruit-detail-anchor" tabIndex={-1} aria-label={invitationId?'Invitation details':'Interview details'}>
          {invitationId && <><button className="text-action" type="button" onClick={()=>change({view:'inbox'})}>← Back to invitations</button><InvitationReview key={invitationId} invitationId={invitationId} token={token} revision={revision} onDone={afterAcceptance}/></>}
          {bookingId && <InterviewDetail key={bookingId} bookingId={bookingId} revision={revision} onRefresh={refresh} onClose={closeInterview} isAdmin={user.admin}/>}
        </div>}
        {showList && view==='inbox' && <Inbox onRefresh={refreshWorkspace} workspace={workspace.data} revision={revision} onOpen={openInterview} onInvitation={id=>change({view:'inbox',invite:id})}/>}
        {showList && view==='professional' && <ProfessionalWork workspace={workspace.data} revision={revision} onRefresh={refreshWorkspace} onOpen={openInterview}/>}
        {showList && view==='organizations' && <>
          {workspace.data.organizations.length>1 && <Field label="Your organization"><select id="recruitment-org-select" value={selectedId || ''} onChange={event=>change({view:'organizations',org:event.target.value})}>{workspace.data.organizations.map(org=><option key={org._id} value={org._id}>{org.name} · {org.access}</option>)}</select></Field>}
          <ResourceStatus resource={organization}/>
          {organization.data && <Organizations key={organization.data._id} organization={organization.data} revision={revision} onRefresh={refreshWorkspace} onOpen={openInterview}/>}
        </>}
        {showList && view==='setup' && <>
          {params.get('kind')!=='interviewer' && <section className="recruit-panel"><h2>Company or college</h2><p>Create your organization → Request platform approval → Connect with partners → Conduct interviews.</p>
            <OrganizationCreator defaultKind={params.get('kind')==='college'?'college':'company'} initiallyOpen={['company','college'].includes(params.get('kind'))} onCreated={org=>{refreshWorkspace();change({view:'organizations',org:org._id});}}/>
          </section>}
          {!['company','college'].includes(params.get('kind')) && <details className="recruit-panel recruit-disclosure" open={params.get('kind')==='interviewer'}><summary>Conduct interviews as a professional</summary><ProfessionalWork applicationOnly workspace={workspace.data} revision={revision} onRefresh={refreshWorkspace}/></details>}
        </>}
        {showList && view==='admin' && user.admin && <Administration revision={revision} onRefresh={refresh} onOpen={openInterview} userId={user.id}/>}
        {!!cases.data?.items.length && view!=='admin' && <details className="recruit-panel recruit-disclosure"><summary>My support cases</summary>
          {cases.data.items.map(item=><article key={item._id}><h3>{item.kind.replaceAll('_',' ')} · {item.status}</h3><p>{item.message}</p><small>{dateLabel(item.created_at)}</small>{item.resolution && <p>{item.resolution}</p>}</article>)}
        </details>}
      </>}
    </main>
  </div>;
}
