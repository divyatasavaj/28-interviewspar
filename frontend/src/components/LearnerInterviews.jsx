import {Link} from 'react-router-dom';
import {useResource} from './recruitment/useRecruitmentResource';
import {ResourceStatus} from './recruitment/shared';
import {dateLabel,statusLabel} from '../utils/recruitment';

export default function LearnerInterviews({revision=0}) {
  const resource=useResource('/learner-overview',revision);
  const data=resource.data;
  return <section className="preparation-card" aria-labelledby="learner-interviews-title"><h2 id="learner-interviews-title">Company interviews & college invitations</h2>
    <p>One account for your practice, placement invitations and company interviews.</p><ResourceStatus resource={resource}/>
    {data && <>
      <p>{data.invitation_count} pending invitation{data.invitation_count===1?'':'s'} · {data.interviews.total} recruitment interview{data.interviews.total===1?'':'s'}</p>
      {!data.email_verified && <p>Verify your email in <Link className="text-action" to="/account?tab=profile">your profile</Link> to review invitations.</p>}
      <ul className="learner-interview-list">{data.invitations.map(invite=><li key={invite._id}><div><strong>{invite.org_name}</strong><small>{invite.kind==='team'?'Team invitation':invite.kind==='college'?'College placement invitation':'Interview invitation'}</small></div><Link className="text-action" to={'/recruitment?view=inbox&invite='+encodeURIComponent(invite._id)}>Review invitation</Link></li>)}
        {data.interviews.items.map(row=><li key={row._id}><div><strong>{row.job_snapshot.title} · {row.org_name}</strong><small>{statusLabel(row.status)} · {dateLabel(row.start)}</small></div><Link className="text-action" to={'/recruitment?view=inbox&interview='+encodeURIComponent(row._id)}>{row.feedback_released?'View feedback':'Open interview'}</Link></li>)}</ul>
      <Link className="text-action" to="/recruitment?view=inbox">All interviews & invitations →</Link>
    </>}
  </section>;
}
