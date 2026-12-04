import {useState} from 'react';
import {apiRequest} from '../../api/auth';
import {dateLabel} from '../../utils/recruitment';

export default function ServiceStatus() {
  const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function check(){setBusy(true);setError('');try{setData(await apiRequest('/operations/status'));}catch(failure){setError(failure.message);}finally{setBusy(false);}}
  return <details className="recruit-panel recruit-disclosure"><summary>Service readiness & monitoring</summary><p>Check this installation before inviting real users. Provider settings alone do not prove delivery or code execution.</p>
    <button className="text-action" type="button" disabled={busy} onClick={check}>{busy?'Checking…':'Check services'}</button>
    {error && <p role="alert">{error}</p>}
    {data && <><ul className="recruit-list">
      <li><strong>Database</strong><span>{data.database.message}</span></li>
      <li><strong>Email</strong><span>{data.email.message}</span></li>
      <li><strong>Code runner</strong><span>{data.code_runner.message}</span></li>
      <li><strong>Admin two-step sign-in</strong><span>{data.admin_security.required?'Required':'Optional on this installation'} · {data.admin_security.key_configured?'Key configured':'Key missing'} · {data.admin_security.admins_without_mfa} administrators need setup</span></li>
      <li><strong>Backup</strong><span>{data.backup?.last_completed_at?dateLabel(data.backup.last_completed_at):'No successful backup recorded'}</span></li>
      <li><strong>Email queue</strong><span>{data.updates?.queued ?? '—'} pending · {data.updates?.failed ?? '—'} failed</span></li>
      <li><strong>Payments</strong><span>Test mode · Real payments disabled</span></li>
    </ul><p className="recruit-help">This process: {data.counters.requests || 0} requests · {data.counters.server_errors || 0} server errors · {data.counters.slow_requests || 0} requests above 2 seconds. Counters restart with the server.</p></>}
  </details>;
}
