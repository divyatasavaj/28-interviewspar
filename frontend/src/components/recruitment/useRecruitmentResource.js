import {useEffect,useState} from 'react';
import {apiRequest} from '../../api/auth';

export function useResource(path, revision=0) {
  const [result,setResult]=useState(null);
  const [failure,setFailure]=useState(null);
  const [loading,setLoading]=useState(false);
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    if(!path){setResult(null);setFailure(null);setLoading(false);return;}
    let active=true;
    const controller=new AbortController();
    setLoading(true);setFailure(null);
    apiRequest('/recruitment'+path,{signal:controller.signal}).then(value=>{if(active)setResult({path,revision,data:value});})
      .catch(error=>{
        if(!active)return;
        if(error.status && error.status<500 && error.status!==429)setResult(null);
        setFailure({path,message:error.message,status:error.status});
      })
      .finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;controller.abort();};
  },[path,revision,retry]);
  return {data:path && result?.path===path?result.data:null,
    current:Boolean(path && result?.path===path && result?.revision===revision),
    error:path && failure?.path===path?failure.message:'',status:path && failure?.path===path?failure.status:null,
    loading,retry:()=>setRetry(value=>value+1)};
}
