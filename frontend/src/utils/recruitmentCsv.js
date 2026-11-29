/** Bounded RFC-style CSV parsing for candidate invitations, including quoted names. */
export function parseCandidatesCsv(input) {
  if(input.length>256000)throw new Error('CSV must be smaller than 256 KB.');
  input=input.replace(/^\uFEFF/,'');
  const rows=[];
  let row=[],field='',quoted=false,closed=false;
  for(let index=0;index<input.length;index++){
    const char=input[index];
    if(quoted){
      if(char==='"'){
        if(input[index+1]==='"'){field+='"';index++;}
        else{quoted=false;closed=true;}
      }else field+=char;
      continue;
    }
    if(char==='"' && !field && !closed){quoted=true;continue;}
    if(char==='"')throw new Error('Quote the entire CSV field when using quotation marks.');
    if(char===',' || char==='\n' || char==='\r'){
      row.push(field.trim());field='';closed=false;
      if(char!==','){
        if(row.some(Boolean))rows.push(row);
        row=[];
        if(char==='\r' && input[index+1]==='\n')index++;
      }
    }else{
      if(closed && char.trim())throw new Error('Unexpected text after a quoted CSV field.');
      if(!closed)field+=char;
    }
  }
  if(quoted)throw new Error('A quoted CSV field was not closed.');
  row.push(field.trim());
  if(row.some(Boolean))rows.push(row);
  const header=rows.shift()?.map(value=>value.replace(/^\uFEFF/,'').toLowerCase());
  if(!header || !header.includes('name') || !header.includes('email'))throw new Error('CSV needs name and email headers. The round column is optional.');
  if(new Set(header).size!==header.length)throw new Error('CSV headers must be unique.');
  if(!rows.length || rows.length>100)throw new Error('Import between 1 and 100 candidates at a time.');
  const nameIndex=header.indexOf('name'),emailIndex=header.indexOf('email'),roundIndex=header.indexOf('round');
  const identities=new Set();
  return rows.map(values=>{
    if(values.length!==header.length)throw new Error('Every CSV row must match the header columns.');
    const name=values[nameIndex],email=values[emailIndex]?.toLowerCase();
    const round=roundIndex<0?'Technical round':values[roundIndex] || 'Technical round';
    if(!name || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))throw new Error('Each candidate needs a name and valid email.');
    const key=email+':'+round.toLowerCase();
    if(identities.has(key))throw new Error('Remove duplicate candidate email/round rows.');
    identities.add(key);
    return {name,email,round_label:round};
  });
}
