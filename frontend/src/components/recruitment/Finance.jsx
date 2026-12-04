import {useState} from 'react';
import {Field,Form,Note,ResourceStatus} from './shared';
import {amountToMinor,basisPoints,dateLabel,money,request,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';

export function PricingForm({onRefresh}) {
  const [companyType,setCompanyType]=useState('fixed');
  const [commissionType,setCommissionType]=useState('bps');
  return <details className="recruit-panel recruit-disclosure">
    <summary>Create a test pricing policy</summary>
    <p>Rates below are explicit test assumptions. No real collection or payout is enabled. Each saved policy is a new version; existing quotations retain their prices. Accepted work uses the company's posted interviewer rate; this policy adds its configured fees and deductions.</p>
    <Form submit={form=>request('/pricing',{
      name:text(form,'name'),currency:'INR',currency_decimals:2,
      base_fee_minor:amountToMinor(text(form,'base')),
      company_fee_type:companyType,company_fee_value:companyType==='bps'?basisPoints(text(form,'company_fee')):amountToMinor(text(form,'company_fee')),
      commission_type:commissionType,commission_value:commissionType==='bps'?basisPoints(text(form,'commission')):amountToMinor(text(form,'commission')),
      company_tax_bps:basisPoints(text(form,'company_tax')),company_tax_basis:text(form,'tax_basis'),
      interviewer_tax_bps:basisPoints(text(form,'worker_tax')),withholding_bps:basisPoints(text(form,'withholding')),
      tax_notes:text(form,'tax_notes'),service_code:text(form,'service_code'),
      supplier_legal_name:text(form,'supplier_legal_name'),supplier_address:text(form,'supplier_address'),
      supplier_gstin:text(form,'supplier_gstin'),supplier_state_code:text(form,'supplier_state_code'),
      reverse_charge:form.has('reverse_charge'),tax_applicability_reviewed:form.has('tax_reviewed'),mode:'test',
    })} onDone={onRefresh} button="Save new test policy">
      <div className="recruit-fields">
        <Field label="Policy name" name="name" minLength={2} maxLength={120}/>
        <Field label="Fallback fee for older interviews (₹)" name="base" inputMode="decimal"/>
        <Field label="Company service fee type"><select value={companyType} onChange={event=>setCompanyType(event.target.value)}><option value="fixed">Fixed amount</option><option value="bps">Percentage</option></select></Field>
        <Field label={'Company service fee ('+(companyType==='fixed'?'₹':'%')+')'} name="company_fee" inputMode="decimal"/>
        <Field label="Interviewer commission type"><select value={commissionType} onChange={event=>setCommissionType(event.target.value)}><option value="bps">Percentage</option><option value="fixed">Fixed amount</option></select></Field>
        <Field label={'Interviewer commission ('+(commissionType==='fixed'?'₹':'%')+')'} name="commission" inputMode="decimal"/>
        <Field label="Company-side test tax rate (%) — optional" name="company_tax" required={false} inputMode="decimal"/>
        <Field label="Company-side tax basis"><select name="tax_basis"><option value="company_fee">Platform company service fee</option><option value="service_total">Interview fee plus company service fee</option></select></Field>
        <Field label="Tax on interviewer commission (%) — optional" name="worker_tax" required={false} inputMode="decimal"/>
        <Field label="Withholding on interviewer gross (%) — optional" name="withholding" required={false} inputMode="decimal"/>
        <Field label="Service / SAC code — optional" name="service_code" required={false} maxLength={30}/>
        <Field label="Platform supplier legal name" name="supplier_legal_name" required={false} maxLength={200}/>
        <Field label="Platform GSTIN, if applicable" name="supplier_gstin" required={false} maxLength={15}/>
        <Field label="Platform state code" name="supplier_state_code" required={false} maxLength={10}/>
      </div>
      <Field label="Platform supplier address"><textarea name="supplier_address" maxLength={1000}/></Field>
      <Note name="tax_notes" label="Tax treatment and assumptions for this test policy" minLength={10}/>
      <label className="recruit-checkbox"><input type="checkbox" name="reverse_charge"/>Reverse-charge declaration for test statement</label>
      <label className="recruit-checkbox"><input type="checkbox" name="tax_reviewed"/>Tax applicability has been reviewed for this test policy</label>
    </Form>
  </details>;
}

const internalQuoteLabels={
  base_fee_minor:'Interviewer gross fee',company_fee_minor:'Company service fee',company_tax_minor:'Company-side tax',
  company_total_minor:'Company total',commission_minor:'Platform commission',interviewer_tax_minor:'Tax on commission',
  withholding_minor:'Withholding',interviewer_net_minor:'Interviewer net compensation',
};
const companyQuoteLabels={company_subtotal_minor:'Interview service',company_tax_minor:'Tax',company_total_minor:'Total payable'};
const interviewerQuoteLabels={interviewer_compensation_minor:'Agreed compensation',interviewer_tax_minor:'Tax deduction',withholding_minor:'Withholding',interviewer_net_minor:'Net payable'};

export function QuoteBreakdown({quote}) {
  if(!quote)return null;
  const labels=quote.audience==='admin'?internalQuoteLabels:quote.audience==='interviewer'?interviewerQuoteLabels:companyQuoteLabels;
  return <section className="recruit-quote">
    <h3>{quote.audience==='interviewer'?'Your agreed compensation':'Test interview quotation'}</h3>
    <dl>{Object.entries(labels).filter(([field])=>field in quote).map(([field,label])=><div key={field}>
      <dt>{label}</dt><dd>{money(quote[field],quote.currency,quote.currency_decimals)}</dd>
    </div>)}</dl>
    <p>{quote.approved_at?'Company-approved on '+dateLabel(quote.approved_at):'Awaiting company-owner approval.'}</p>
    <details><summary>Tax treatment notes</summary><p>{quote.tax_notes}</p></details>
  </section>;
}

export function Statement({bookingId,revision}) {
  const [open,setOpen]=useState(false);
  const record=useResource(open?'/bookings/'+bookingId+'/statement':null,revision);
  return <div className="recruit-statement-container">
    <button className="text-action" type="button" onClick={()=>setOpen(value=>!value)}>{open?'Close statement':'View test financial statement'}</button>
    {open && <>
      <ResourceStatus resource={record}/>
      {record.data && <article className="recruit-statement">
        <header><h2>Test financial statement</h2><strong>{record.data.statement_number}</strong></header>
        <p className="recruit-test-banner">{record.data.notice}</p>
        <p>{dateLabel(record.data.issued_at)} · {record.data.service_description}</p>
        <div className="recruit-fields"><section><h3>Supplier</h3><p>{record.data.supplier.legal_name || 'Not provided'}</p><p>{record.data.supplier.address}</p><p>GSTIN: {record.data.supplier.gstin || 'Not provided'}</p></section>
          <section><h3>Customer</h3><p>{record.data.customer.legal_name || record.data.customer.name}</p><p>{record.data.customer.address}</p><p>GSTIN: {record.data.customer.gstin || 'Not provided'}</p></section></div>
        <p>Place-of-supply state: {record.data.place_of_supply_state || 'Needs review'} · Service code: {record.data.service_code || 'Needs review'}</p>
        <p>Reverse charge: {record.data.reverse_charge?'declared for this test':'not declared'} · Tax applicability: {record.data.tax_applicability_reviewed?'review recorded':'review pending'}</p>
        <QuoteBreakdown quote={record.data.quote}/>
        <h3>Test transaction history</h3>
        {!record.data.events.length && <p>No test transactions recorded.</p>}
        <ul>{record.data.events.map(event=><li key={event._id}>{dateLabel(event.created_at)} · {event.action.replaceAll('_',' ')} · {money(event.amount_minor,event.currency,event.currency_decimals)} · TEST</li>)}</ul>
      </article>}
      {record.data && <button type="button" className="spar-button secondary" onClick={()=>window.print()}>Print test statement</button>}
    </>}
  </div>;
}

export function FinancialControls({booking,policies,onRefresh}) {
  const [key,setKey]=useState(()=>crypto.randomUUID());
  const [operation,setOperation]=useState('collect');
  return <section className="recruit-panel">
    <h3>Administrator · test finance</h3>
    <p>These actions create simulated records. They cannot collect money or transfer funds.</p>
    {['offered','declined'].includes(booking.status) && (policies.length ? <Form submit={form=>request('/bookings/'+booking._id+'/quote',{
      version:booking.version,policy_id:text(form,'policy'),
    })} onDone={onRefresh} button="Create quotation">
      <Field label="Explicit pricing policy"><select required name="policy"><option value="">Choose a test policy</option>{policies?.map(policy=><option value={policy._id} key={policy._id}>{policy.name} · {policy.currency} · {dateLabel(policy.created_at)}</option>)}</select></Field>
    </Form> : <p>Create a test pricing policy in Administration before creating this quotation. No default prices or commissions are applied.</p>)}
    {booking.quote?.approved_at && <Form submit={form=>request('/bookings/'+booking._id+'/finance-events',{
      idempotency_key:key,action:operation,mode:'test',note:text(form,'note'),
      ...(operation==='refund' && text(form,'amount')?{amount_minor:amountToMinor(text(form,'amount'),booking.quote.currency_decimals)}:{}),
    })} onDone={()=>{setKey(crypto.randomUUID());onRefresh();}} button="Record test financial event">
      <Field label="Simulated action"><select value={operation} onChange={event=>setOperation(event.target.value)}>
        <option value="collect">Company collection succeeded</option><option value="collection_failed">Company collection failed</option>
        <option value="refund">Approved refund</option><option value="payout">Interviewer payout succeeded</option><option value="payout_failed">Interviewer payout failed</option>
      </select></Field>
      {operation==='refund' && <Field label={'Refund amount ('+booking.quote.currency+') — blank for remaining balance'} name="amount" required={false} inputMode="decimal"/>}
      <Note label="Approval / test event explanation"/>
    </Form>}
  </section>;
}

export function CaseForm({bookingId,onRefresh}) {
  return <details className="recruit-disclosure"><summary>Raise a complaint, dispute, or refund request</summary>
    <Form submit={form=>request('/cases',{booking_id:bookingId,kind:text(form,'kind'),message:text(form,'message')})} onDone={onRefresh} button="Submit case">
      <Field label="Case type"><select name="kind"><option value="complaint">Complaint</option><option value="dispute">Dispute</option><option value="refund_request">Refund request</option></select></Field>
      <Note name="message" label="What should be reviewed?" minLength={10}/>
    </Form>
  </details>;
}
