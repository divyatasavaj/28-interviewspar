import DeletionControls from '../components/DeletionControls';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import PolicyLinks from '../components/PolicyLinks';
import { apiRequest } from '../api/auth';

const kinds = { access: 'Access my information', correction: 'Correct information', deletion: 'Delete my account / request a data deletion review', withdrawal: 'Withdraw a permission', complaint: 'Privacy or grievance complaint' };
const statusLabel = value => ({ pending: 'Received', in_review: 'In review', resolved: 'Resolved', declined: 'Declined with explanation' }[value] || value);

function ReviewRequest({ request, onSaved }) {
  const [status, setStatus] = useState('in_review'), [response, setResponse] = useState('');
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  if (['resolved', 'declined'].includes(request.status)) return null;
  async function save(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const result = await apiRequest('/policies/requests/' + request._id, { method: 'PATCH', body: JSON.stringify({ version: request.version, status, response }) });
      onSaved(result.message);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <form onSubmit={save} className="mt-4 space-y-3 border-t border-gray-200 pt-4">
    <label className="block text-sm">Update status<select className="mt-1 w-full rounded-xl border border-gray-300 p-3" value={status} onChange={event => setStatus(event.target.value)}><option value="in_review">In review</option>{!request.deletion_confirmed_at && <option value="resolved">Resolved — requested work completed</option>}<option value="declined">Declined — explanation required</option></select></label>
    <label className="block text-sm">Response visible to the requester<textarea className="mt-1 w-full rounded-xl border border-gray-300 p-3" value={response} onChange={event => setResponse(event.target.value)} required minLength={10} maxLength={2000} rows={3}/></label>
    <p className="text-xs text-gray-500">This form records the response. It does not erase data or perform an export. Complete and verify the work before marking it resolved.</p>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    <button className="spar-button" disabled={busy} type="submit">{busy ? 'Saving…' : 'Save response'}</button>
  </form>;
}

export default function PrivacyRequestsPage() {
  const [kind, setKind] = useState('access'), [message, setMessage] = useState('');
  const [data, setData] = useState(null), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false), [revision, setRevision] = useState(0);
  const [scope, setScope] = useState('mine'), [offset, setOffset] = useState(0);
  useEffect(() => {
    let active = true; setError('');
    apiRequest('/policies/requests?' + new URLSearchParams({ scope, offset }))
      .then(value => { if (active) setData(value); }).catch(err => { if (active) { setData(null); setError(err.message); } });
    return () => { active = false; };
  }, [scope, offset, revision]);
  function refresh(text) { setNotice(text); setRevision(value => value + 1); }
  async function submit(event) {
    event.preventDefault(); if (busy) return; setBusy(true); setError('');
    try {
      const result = await apiRequest('/policies/requests', { method: 'POST', body: JSON.stringify({ kind, message }) });
      setMessage(''); setScope('mine'); setOffset(0); refresh(result.notice);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <div className="min-h-screen text-gray-900"><Navbar/><main className="public-page mx-auto max-w-3xl px-6 pb-16 pt-32">
    <p className="text-sm font-semibold uppercase tracking-wider text-[var(--theme-link)]">Private support</p>
    <h1 className="mt-4 text-4xl font-bold">Your data and privacy requests</h1>
    <p className="mt-5 leading-7 text-gray-600">Ask for access, a correction, deletion, withdrawal, or a complaint review. Your request is visible to you and authorized platform administrators.</p>
    <p className="mt-3 text-sm text-gray-600">Requests are reviewed manually. Sending one does not automatically delete or change data. You can already remove a resume from your account or a practice interview from its report.</p>
    {notice && <p role="status" className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm">{notice}</p>}
    {error && <p role="alert" className="mt-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm">{error} <button type="button" className="underline" onClick={() => setRevision(value => value + 1)}>Retry loading requests</button></p>}
    <form onSubmit={submit} className="mt-8 space-y-5 rounded-2xl border border-gray-200 bg-white p-6">
      <h2 className="text-xl font-semibold">Send a request</h2>
      <label className="block text-sm font-medium" htmlFor="privacy-request-kind">What would you like help with?</label>
      <select id="privacy-request-kind" value={kind} onChange={event => setKind(event.target.value)} className="w-full rounded-xl border border-gray-300 p-3">{Object.entries(kinds).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
      <label className="block text-sm font-medium" htmlFor="privacy-request-message">Briefly describe the request</label>
      <textarea id="privacy-request-message" className="w-full rounded-xl border border-gray-300 p-3" value={message} onChange={event => setMessage(event.target.value)} rows={4} minLength={10} maxLength={2000} required aria-describedby="privacy-request-help"/>
      <p id="privacy-request-help" className="text-xs text-gray-500">Use record references if needed. Do not send passwords, payment details, government IDs, or an entire resume.</p>
      <button className="spar-button" disabled={busy} type="submit">{busy ? 'Sending…' : 'Send private request'}</button>
    </form>
    <section className="mt-10" aria-label="Request history"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-xl font-semibold">{scope === 'all' ? 'Platform request queue' : 'Your requests'}</h2>
      {data?.can_manage && <button className="text-sm underline" type="button" onClick={() => { setScope(scope === 'all' ? 'mine' : 'all'); setOffset(0); setData(null); }}>{scope === 'all' ? 'Show my requests' : 'Manage platform requests'}</button>}</div>
      {!data && !error && <p role="status" className="mt-4 text-sm">Loading requests…</p>}
      {data && !data.items.length && <p className="mt-4 text-sm text-gray-600">No requests yet.</p>}
      {data?.items.map(request => <article key={request._id} className="mt-4 rounded-2xl border border-gray-200 bg-white p-5">
        <div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{kinds[request.kind]}</h3><span className="text-sm text-[var(--theme-link)]">{statusLabel(request.status)}</span></div>
        <p className="mt-2 text-xs text-gray-500">Reference {request._id} · {new Date(request.created_at).toLocaleString()}</p>
        {scope === 'all' && <p className="mt-2 text-xs text-gray-500">Account reference: {request.user_id}</p>}
        <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-gray-600">{request.message}</p>
        {request.history?.map((entry, index) => <div className="mt-4 rounded-xl bg-gray-50 p-4 text-sm" key={index}><p className="font-medium">{statusLabel(entry.status)} · {new Date(entry.at).toLocaleString()}</p><p className="mt-2 whitespace-pre-wrap break-words leading-6 text-gray-600">{entry.response}</p></div>)}
        <DeletionControls key={'deletion-'+request.version} request={request} mine={scope==='mine'} canManage={scope==='all' && data.can_manage} onSaved={refresh}/>
        {scope === 'all' && data.can_manage && <ReviewRequest key={request.version} request={request} onSaved={refresh}/>}
      </article>)}
      {data && <div className="mt-5 flex gap-5 text-sm"><button type="button" className="underline disabled:opacity-40" disabled={offset === 0} onClick={() => { setOffset(value => Math.max(0, value - 20)); setData(null); }}>Previous</button><button type="button" className="underline disabled:opacity-40" disabled={!data.has_more} onClick={() => { setOffset(value => value + 20); setData(null); }}>Next</button></div>}
    </section>
    <div className="mt-10 flex flex-wrap justify-between gap-4 border-t border-gray-200 pt-6"><PolicyLinks/><Link className="text-sm underline" to="/account">Back to account</Link></div>
  </main></div>;
}
