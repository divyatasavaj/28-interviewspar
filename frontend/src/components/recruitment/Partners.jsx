import {useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {dateLabel,request,text} from '../../utils/recruitment';
import {Field,Form,ResourceStatus} from './shared';
import {useResource} from './useRecruitmentResource';
import '../../styles/role-flow.css';

const states={not_connected:'Not connected',pending:'Waiting for a reply',active:'Connected',declined:'Declined',ended:'Ended'};

function Pages({resource,offset,onOffset,label}) {
  if(!resource.data)return null;
  return <nav className="recruit-inline-actions" aria-label={label}>
    <span>{resource.data.total} results</span>
    <button type="button" className="text-action" disabled={!offset || resource.loading} onClick={()=>onOffset(Math.max(0,offset-25))}>Previous</button>
    <button type="button" className="text-action" disabled={!resource.data.has_more || resource.loading} onClick={()=>onOffset(offset+25)}>Next</button>
  </nav>;
}

function Reply({path,row,organization,onRefresh,oversight=false}) {
  return <>
    {row.status==='pending' && <p className="recruit-help">{row.overdue?'Response overdue':'Response target'}: {dateLabel(row.response_due_at)}. {row.waiting_help}</p>}
    {!oversight && row.can_respond && <>
      <Form submit={form=>request(path,{org_id:organization._id,version:row.version,action:'accept',message:text(form,'reply')})}
        onDone={onRefresh} button="Accept request">
        <Field label="Reply"><textarea name="reply" required minLength={5} maxLength={2000} rows={2} defaultValue="Our organization agrees to this interview collaboration."/></Field>
        <label className="recruit-checkbox"><input type="checkbox" required/>I am authorized to accept for this organization.</label>
      </Form>
      <details className="recruit-disclosure"><summary>Decline request</summary><Form submit={form=>request(path,{
        org_id:organization._id,version:row.version,action:'decline',message:text(form,'reply'),
      })} onDone={onRefresh} button="Decline request"><Field label="Reason"><textarea name="reply" required minLength={5} maxLength={2000} rows={2}/></Field></Form></details>
    </>}
    {row.can_end && (oversight || row.status==='active' || row.direction==='outgoing') && <details className="recruit-disclosure"><summary>{row.status==='pending'?'Withdraw request':'End partnership or collaboration'}</summary>
      <Form submit={form=>request(path,{org_id:organization?._id || row.company_id,version:row.version,action:'end',message:text(form,'reply')})}
        onDone={onRefresh} button={row.status==='pending'?'Withdraw request':'End future collaboration'}>
        <Field label="Reason"><textarea name="reply" required minLength={5} maxLength={2000} rows={2}/></Field>
        <p className="recruit-help">Future referrals stop. Existing candidate interviews and their agreed privacy permissions remain recorded.</p>
      </Form>
    </details>}
  </>;
}

function OpeningRequest({organization,partner,revision,onRefresh}) {
  const [search,setSearch]=useState({q:'',offset:0});
  const company=organization.kind==='company';
  const partnerId=company?partner.college_id:partner.company_id;
  const path=company?`/organizations/${organization._id}/openings?status=open&limit=25&${new URLSearchParams(search)}`
    :`/organizations/${organization._id}/partner-opportunities?company_id=${encodeURIComponent(partner.company_id)}&limit=25&offset=${search.offset}`;
  const roles=useResource(path,revision);
  return <section>
    <p>Ask {company?partner.college_name:partner.company_name} to arrange interviews for an open hiring role. The other team must accept before students can be referred.</p>
    {company && <form className="recruit-inline-actions" onSubmit={event=>{event.preventDefault();setSearch({q:new FormData(event.currentTarget).get('role_search').trim(),offset:0});}}>
      <Field label="Find an opening" name="role_search" type="search" required={false} maxLength={120}/><button className="text-action" type="submit">Search roles</button>
    </form>}
    <ResourceStatus resource={roles}/>
    {roles.data && (roles.data.items.length?<Form key={path} submit={form=>request(`/organizations/${organization._id}/collaborations`,{
      partner_org_id:partnerId,opening_id:text(form,'opening_id'),message:text(form,'message'),
    })} onDone={onRefresh} button="Send interview request">
      <Field label="Hiring role"><select name="opening_id" required defaultValue=""><option value="">Choose an open role</option>{roles.data.items.map(role=><option key={role._id} value={role._id}>{role.title} · {role.domain}</option>)}</select></Field>
      <Field label="What should the other team arrange?"><textarea name="message" required minLength={10} maxLength={2000} rows={3} placeholder="Explain the candidates, interview rounds and preferred timing."/></Field>
    </Form>:<p>No open role is available on this page. {company?<Link className="text-action" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'work',stage:'roles'})}>Create a hiring role first</Link>:'Ask this company to create an open hiring role first.'}</p>)}
    <Pages resource={roles} offset={search.offset} onOffset={offset=>setSearch(current=>({...current,offset}))} label="Available role pages"/>
  </section>;
}

function ActivePartner({organization,row,revision,onRefresh,writable}) {
  const [requestOpen,setRequestOpen]=useState(false);
  return <li><div><strong>{organization.kind==='company'?row.college_name:row.company_name}</strong><small>{states[row.status]} · {row.direction==='incoming'?'Incoming':'Outgoing'} request · {dateLabel(row.created_at)}</small></div>
    <p>{row.message}</p>{row.response && <p>Reply: {row.response}</p>}
    {writable && row.status==='active' && organization.verification==='approved' && <details className="recruit-disclosure" onToggle={event=>setRequestOpen(event.currentTarget.open)}><summary>Request interviews for a hiring role</summary>
      {requestOpen && <OpeningRequest organization={organization} partner={row} revision={revision} onRefresh={onRefresh}/>}
    </details>}
    {writable && <Reply path={`/partnerships/${row._id}/actions`} row={{...row,can_respond:row.can_respond && organization.verification==='approved'}} organization={organization} onRefresh={onRefresh}/>}
  </li>;
}

function PartnerDirectory({organization,revision,onRefresh,writable}) {
  const [search,setSearch]=useState({q:'',offset:0});
  const resource=useResource('/partners/directory?'+new URLSearchParams({org_id:organization._id,limit:25,...search}),revision);
  return <section className="recruit-panel"><h2>Find approved {organization.kind==='company'?'colleges':'companies'}</h2>
    <p>Only organizations approved by the platform appear here. A connection requires a reply from the other team.</p>
    <form className="recruit-inline-actions" onSubmit={event=>{event.preventDefault();setSearch({q:new FormData(event.currentTarget).get('partner_search').trim(),offset:0});}}>
      <Field label="Organization name" name="partner_search" type="search" required={false} maxLength={120}/><button className="text-action" type="submit">Search partners</button>
    </form>
    <ResourceStatus resource={resource}/>
    {resource.data && <ul className="recruit-list">{!resource.data.items.length && <li>No matching approved organizations.</li>}{resource.data.items.map(row=><li key={row._id}>
      <div><strong>{row.name}</strong><small>Platform approved · {states[row.partnership_status] || row.partnership_status}{row.partnership_status==='pending'?` · ${row.direction==='incoming'?'Incoming':'Outgoing'}`:''}</small></div>
      {row.website && <a className="text-action" href={row.website} target="_blank" rel="noopener noreferrer">Organization website</a>}
      {writable && organization.verification==='approved' && !['pending','active'].includes(row.partnership_status) && <details className="recruit-disclosure"><summary>Request partnership</summary>
        <Form submit={form=>request(`/organizations/${organization._id}/partnerships`,{partner_org_id:row._id,message:text(form,'message')})} onDone={onRefresh} button="Send partnership request">
          <Field label="Introduce your collaboration"><textarea name="message" required minLength={10} maxLength={2000} rows={3}/></Field>
          <p className="recruit-help">This connects your teams. Student details still require individual consent and an accepted interview request for a specific hiring role.</p>
        </Form>
      </details>}
    </li>)}</ul>}
    <Pages resource={resource} offset={search.offset} onOffset={offset=>setSearch(current=>({...current,offset}))} label="Partner directory pages"/>
  </section>;
}

export default function OrganizationPartners({organization,revision,onRefresh}) {
  const [params,setParams]=useSearchParams();
  const tab=params.get('partnerTab')==='directory'?'directory':'requests';
  const changeTab=next=>setParams(current=>{const query=new URLSearchParams(current);query.set('partnerTab',next);return query;});
  const [partnerOffset,setPartnerOffset]=useState(0),[requestOffset,setRequestOffset]=useState(0);
  const partners=useResource(`/organizations/${organization._id}/partnerships?offset=${partnerOffset}`,revision);
  const interviews=useResource(`/organizations/${organization._id}/collaborations?offset=${requestOffset}`,revision);
  const writable=['owner','recruiter'].includes(organization.access);
  return <>
    <div className="role-flow-next"><div><strong>Connect teams → Agree a hiring role → Refer students</strong><p>A partnership connects your teams. An accepted interview request opens a specific role for referrals.</p></div><button type="button" className="text-action" onClick={()=>changeTab(tab==='directory'?'requests':'directory')}>{tab==='directory'?'View connections & requests':'Find a new partner'}</button></div>
    {organization.verification!=='approved' && <p role="status">Your organization is {organization.verification}. <Link className="text-action" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'settings'})}>Request platform approval in Settings</Link> before sending or accepting requests.</p>}
    <nav className="page-tabs" aria-label="Partner workspace"><button type="button" aria-current={tab==='requests'?'page':undefined} onClick={()=>changeTab('requests')}>Connections & requests</button><button type="button" aria-current={tab==='directory'?'page':undefined} onClick={()=>changeTab('directory')}>Find partners</button></nav>
    {tab==='requests' && <>
    <section className="recruit-panel"><h2>Connections & partnership requests</h2><ResourceStatus resource={partners}/>
      {partners.data && <ul className="recruit-list">{!partners.data.items.length && <li>No partnerships yet. <button type="button" className="text-action" onClick={()=>changeTab('directory')}>Find an approved partner</button></li>}{partners.data.items.map(row=><ActivePartner key={row._id+':'+row.version} organization={organization} row={row} revision={revision} onRefresh={onRefresh} writable={writable}/>)}</ul>}
      <Pages resource={partners} offset={partnerOffset} onOffset={setPartnerOffset} label="Partnership pages"/>
    </section>
    <section className="recruit-panel"><h2>Requests to conduct interviews</h2><ResourceStatus resource={interviews}/>
      {interviews.data && <ul className="recruit-list">{!interviews.data.items.length && <li>No interview requests yet. Use “Request interviews for a hiring role” under a connected partner.</li>}{interviews.data.items.map(row=><li key={row._id}>
        <div><strong>{row.opening_title}</strong><small>{row.company_name} · {row.college_name} · {states[row.status]} · {row.direction==='incoming'?'Incoming':'Outgoing'}</small></div>
        <p>{row.message}</p>{row.response && <p>Reply: {row.response}</p>}
        {row.status==='active' && <div className="role-flow-next"><div><strong>Ready for student referrals</strong><p>The college can refer students who joined placements, passed screening and allowed employer sharing.</p></div><Link className="text-action" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'work',...(organization.kind==='company'?{stage:'interviews',opening:row.opening_id}:{})})}>{organization.kind==='company'?'View candidate interviews':'Choose students to refer'}</Link></div>}
        {writable && <Reply path={`/collaborations/${row._id}/actions`} row={{...row,can_respond:row.can_respond && organization.verification==='approved'}} organization={organization} onRefresh={onRefresh}/>}
      </li>)}</ul>}
      <Pages resource={interviews} offset={requestOffset} onOffset={setRequestOffset} label="Interview request pages"/>
    </section>
    </>}
    {tab==='directory' && <PartnerDirectory organization={organization} revision={revision} onRefresh={onRefresh} writable={writable}/>}
  </>;
}

export function PartnershipOversight({revision,onRefresh}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource(`/partnerships/admin?offset=${offset}`,revision);
  return <section className="recruit-panel"><h2>Company–college connections</h2>
    <p>The platform approves organizations. Each company and college separately agrees to partner; administrators can end an unsafe connection and review its audit history.</p>
    <ResourceStatus resource={resource}/>
    {resource.data && <ul className="recruit-list">{!resource.data.items.length && <li>No partnership requests have been made.</li>}{resource.data.items.map(row=><li key={row._id}>
      <div><strong>{row.company_name} ↔ {row.college_name}</strong><small>{states[row.status]} · {dateLabel(row.created_at)}</small></div>
      <p>{row.message}</p>{row.response && <p>Latest reply: {row.response}</p>}
      <Reply oversight path={`/partnerships/${row._id}/actions`} row={row} onRefresh={onRefresh}/>
    </li>)}</ul>}
    <Pages resource={resource} offset={offset} onOffset={setOffset} label="Platform partnership pages"/>
  </section>;
}
