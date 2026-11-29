import {apiRequest} from '../api/auth.js';

export const request = (path, body, method='POST') => apiRequest('/recruitment'+path, {
  method, ...(body !== undefined ? {body:JSON.stringify(body)} : {}),
});

export const text = (form,key) => String(form.get(key) || '').trim();
export const names = value => value.split(',').map(item=>item.trim()).filter(Boolean);
export const iso = value => {
  const result=new Date(value);
  if(!Number.isFinite(result.getTime()))throw new Error('Choose a valid date and time.');
  return result.toISOString();
};
export const localInput = value => {
  if(!value)return '';
  const date=new Date(value);
  const shifted=new Date(date.getTime()-date.getTimezoneOffset()*60000);
  return shifted.toISOString().slice(0,16);
};
export const dateLabel = value => value ? new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'}).format(new Date(value)) : 'Not scheduled';
export const statusLabel = value => (value || 'pending').replaceAll('_',' ');

export function money(value,currency='INR',decimals=2) {
  if(value==null)return '—';
  return new Intl.NumberFormat(undefined,{style:'currency',currency,
    minimumFractionDigits:decimals,maximumFractionDigits:decimals}).format(value/(10**decimals));
}

export function amountToMinor(value,decimals=2) {
  const input=String(value).trim();
  const match=input.match(/^(\d+)(?:\.(\d+))?$/);
  if(!match || (match[2]?.length || 0)>decimals)throw new Error('Enter a nonnegative amount with up to '+decimals+' decimal places.');
  const amount=Number(match[1])*10**decimals+Number((match[2] || '').padEnd(decimals,'0'));
  if(!Number.isSafeInteger(amount))throw new Error('Amount is too large.');
  return amount;
}

export function basisPoints(value) {
  if(!String(value).trim())return null;
  const result=amountToMinor(value,2);
  if(result>10000)throw new Error('A percentage must be between 0 and 100.');
  return result;
}

export function readWindow(form,prefix='window') {
  const starts=form.getAll(prefix+'_start'),ends=form.getAll(prefix+'_end');
  return starts.map((value,index)=>{
    const start=iso(value),end=iso(ends[index]);
    if(end<=start)throw new Error('Each availability window must end after it starts.');
    return {start,end};
  });
}
