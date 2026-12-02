import {createContext,useCallback,useContext,useEffect,useRef,useState} from 'react';
import {useLocation} from 'react-router-dom';
import {getMe,getToken} from './api/auth';

const empty = {token:null,user:null,loading:false,error:''};
const WorkspaceContext = createContext({...empty,refresh:async()=>null});
function currentToken() { try { return getToken(); } catch { return null; } }

export function WorkspaceProvider({children}) {
  // Route changes also notice a sign-in or sign-out in this tab.
  useLocation();
  const token = currentToken();
  const [state,setState] = useState(empty);
  const latest = useRef(state), inFlight = useRef(null);
  latest.current = state;
  const load = useCallback((force=false) => {
    const requestToken = currentToken();
    if (!requestToken) { setState(empty); return Promise.resolve(null); }
    if (!force && latest.current.token === requestToken && latest.current.user) return Promise.resolve(latest.current.user);
    if (inFlight.current?.token === requestToken) return inFlight.current.promise;
    setState(previous => ({token:requestToken,user:previous.token===requestToken?previous.user:null,loading:true,error:''}));
    const pending = {token:requestToken,promise:null};
    pending.promise = getMe().then(user => {
      if (currentToken() === requestToken) setState({token:requestToken,user,loading:false,error:''});
      return user;
    }).catch(error => {
      if (currentToken() === requestToken) {
        setState(previous => ({token:requestToken,user:previous.token===requestToken?previous.user:null,loading:false,error:error.message}));
      } else if (!currentToken()) setState(empty);
      throw error;
    }).finally(() => { if (inFlight.current === pending) inFlight.current = null; });
    inFlight.current = pending;
    return pending.promise;
  },[]);
  useEffect(() => { load().catch(()=>{}); },[token,load]);
  const refresh = useCallback(() => load(true),[load]);
  const value = state.token === token ? {...state,refresh} : {...empty,loading:Boolean(token),refresh};
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

// The provider and its access hook intentionally share one context instance.
// oxlint-disable-next-line react/only-export-components
export function useWorkspace() { return useContext(WorkspaceContext); }
