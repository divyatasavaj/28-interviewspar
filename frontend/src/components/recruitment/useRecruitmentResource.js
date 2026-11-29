import {useEffect,useState} from 'react';
import {apiRequest} from '../../api/auth';

export function useResource(path, revision=0) {
  const [result,setResult]=useState(null);
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(false);
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    if(!path){setResult(null);setError('');setLoading(false);return;}
    let active=true;
    setLoading(true);setError('');
    apiRequest('/recruitment'+path).then(value=>{if(active)setResult({path,data:value});})
      .catch(failure=>{if(active){setResult(null);setError(failure.message);}})
      .finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[path,revision,retry]);
  return {data:result?.path===path?result.data:null,error,loading,retry:()=>setRetry(value=>value+1)};
}
