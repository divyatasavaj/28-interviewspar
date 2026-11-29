import { useState } from 'react';
import { apiRequest } from '../api/auth';

export default function RoleRequest() {
  const [role, setRole] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setStatus('');
    try {
      const response = await apiRequest('/interview/role-requests', {
        method:'POST', body:JSON.stringify({role, note}),
      });
      setStatus(response.message);
      setRole('');
      setNote('');
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  return <details className="role-request">
    <summary>Can’t find your role?</summary>
    <p>Request a role for a future update. You can practice a related domain in the meantime.</p>
    <form onSubmit={submit}>
      <label>Role name<input required minLength={1} maxLength={120} value={role} onChange={event => setRole(event.target.value)} placeholder="e.g. Business analyst" disabled={busy}/></label>
      <label>Skills you want to practice (optional)<textarea maxLength={1000} rows={3} value={note} onChange={event => setNote(event.target.value)} disabled={busy}/></label>
      {error && <p role="alert">{error}</p>}
      {status && <p role="status">{status}</p>}
      <button className="spar-button secondary" disabled={busy || !role.trim()}>{busy ? 'Sending…' : 'Request role'}</button>
    </form>
  </details>;
}
