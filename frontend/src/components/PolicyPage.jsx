import { Link } from 'react-router-dom';
import Navbar from './Navbar';
import PolicyLinks from './PolicyLinks';
import { usePublicPolicies } from '../hooks/usePublicPolicies';

export function PolicySection({ title, children }) {
  return <section className="mt-8 border-t border-gray-200 pt-6"><h2 className="text-xl font-semibold text-gray-900">{title}</h2>
    <div className="mt-3 space-y-3 text-sm leading-7 text-gray-600">{children}</div></section>;
}

export default function PolicyPage({ title, introduction, kind, children }) {
  const policies = usePublicPolicies();
  const data = policies.data;
  return <div className="min-h-screen text-gray-900"><Navbar/>
    <main className="public-page mx-auto max-w-3xl px-6 pb-16 pt-32">
      <p className="text-sm font-semibold uppercase tracking-wider text-[var(--theme-link)]">Your trust matters</p>
      <h1 className="mt-4 text-4xl font-bold">{title}</h1>
      <p className="mt-5 leading-7 text-gray-600">{introduction}</p>
      <p className="mt-4 text-xs text-gray-500">Pilot policy · Version {data?.[kind + '_version'] || '2026-11-29.1'} · Effective 29 November 2026</p>
      {policies.error && <div role="alert" className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">Operator details could not load. {policies.error} <button type="button" className="underline" onClick={policies.retry}>Retry</button></div>}
      {data && !data.operator_details_complete && <p role="status" className="mt-6 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm leading-6 text-amber-900">This is a pilot. Some operator, eligibility, or retention details below are still awaiting confirmation. Recruitment payments and payouts remain disabled.</p>}
      {children}
      <PolicySection title="Operator and contact details">
        <p><strong>Operator:</strong> {data?.operator_name || 'Not yet supplied for this pilot.'}</p>
        {data?.operator_address && <p><strong>Address:</strong> {data.operator_address}</p>}
        {['support', 'privacy', 'grievance'].map(name => <p key={name}><strong>{name[0].toUpperCase() + name.slice(1)}:</strong>{' '}
          {data?.[name + '_email'] ? <a className="underline" href={'mailto:' + data[name + '_email']}>{data[name + '_email']}</a> : <><Link className="underline" to="/privacy/requests">Send a private request</Link>; a dedicated contact is awaiting confirmation.</>}</p>)}
        <p>Do not put resumes, interview answers, passwords, or private complaints in public GitHub issues.</p>
      </PolicySection>
      <PolicySection title="Eligibility">
        <p>{data?.eligibility_text || 'Use the service only when you can lawfully agree to these terms. If a parent or guardian’s authorization is required, establish that with the operator before submitting personal data. The pilot does not offer automated guardian verification; its final age eligibility policy is awaiting confirmation.'}</p>
      </PolicySection>
      {kind === 'privacy' && <PolicySection title="Retention and deletion requests">
        <p>{data?.retention_text || 'A complete retention schedule, including recruitment records, audit records, legal holds, and backups, is awaiting confirmation. The pilot does not automatically erase all account or recruitment data on a schedule.'}</p>
        <p>You can delete saved resumes from your account and individual practice interviews from their report. For account or recruitment data, <Link className="underline" to="/privacy/requests">send a private request</Link>. Requests are manually reviewed; submitting one does not itself delete data. Any required retention or limits should be explained in the response.</p>
      </PolicySection>}
      <div className="mt-10 border-t border-gray-200 pt-6"><PolicyLinks/></div>
    </main>
  </div>;
}
