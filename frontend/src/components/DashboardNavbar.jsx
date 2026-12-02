import {useEffect,useRef,useState} from 'react';
import {Link,useLocation,useNavigate} from 'react-router-dom';
import {logout} from '../api/auth';
import Brand from './Brand';
import UiIcon from './UiIcon';
import {useWorkspace} from '../WorkspaceContext';
import {isPracticeAccount,isPracticePath,workspaceAccountLinks,workspaceHome,workspaceMainLinks} from '../utils/workspaceNavigation';

export default function DashboardNavbar({name}) {
  const [menuOpen,setMenuOpen]=useState(false),[profileOpen,setProfileOpen]=useState(false);
  const location=useLocation(),navigate=useNavigate(),root=useRef(null),accountButton=useRef(null),menuButton=useRef(null);
  const {user}=useWorkspace();
  const mainLinks=workspaceMainLinks(user,location),accountLinks=workspaceAccountLinks(user,location);
  const displayName=name || user?.name;
  const practice=Boolean(user) && (isPracticeAccount(user) || isPracticePath(location));
  const showPractice=practice && !['/dashboard','/interview/start'].includes(location.pathname);
  useEffect(()=>{setMenuOpen(false);setProfileOpen(false);},[location.key]);
  useEffect(()=>{
    if (!menuOpen && !profileOpen) return;
    const close=e=>{if(e.key==='Escape'){setMenuOpen(false);setProfileOpen(false);(profileOpen?accountButton:menuButton).current?.focus();}};
    const outside=e=>{if(!root.current?.contains(e.target)){setMenuOpen(false);setProfileOpen(false);}};
    document.addEventListener('keydown',close);document.addEventListener('pointerdown',outside);
    return()=>{document.removeEventListener('keydown',close);document.removeEventListener('pointerdown',outside);};
  },[menuOpen,profileOpen]);
  async function signOut(){try{await logout();}catch{/* Local token is cleared even offline. */}finally{navigate('/login');}}
  const active=to=>{
    const target=new URL(to,'http://workspace');
    if(location.pathname!==target.pathname)return false;
    const query=new URLSearchParams(location.search);
    return target.pathname==='/recruitment'?query.get('view')===target.searchParams.get('view')
      :target.pathname==='/account'?(query.get('tab') || 'profile')===(target.searchParams.get('tab') || 'profile')
        :true;
  };
  const link=([label,to])=><Link key={to} to={to} aria-current={active(to)?'page':undefined} onClick={()=>{setMenuOpen(false);setProfileOpen(false);}}>{label}</Link>;
  return <nav ref={root} className="workspace-nav fixed top-0 left-0 right-0 z-50" aria-label="Workspace">
    <div className="workspace-nav-inner"><Brand to={practice?'/dashboard':workspaceHome(user)}/>
      <div className="workspace-links">{mainLinks.map(link)}</div>
      <div className="workspace-actions">{showPractice && <Link to="/interview/start" className="spar-button"><UiIcon name="mic"/>Start practice</Link>}
        <div className="workspace-account"><button ref={accountButton} className="account-trigger" aria-label="Account menu" aria-expanded={profileOpen} aria-controls="workspace-account-menu" onClick={()=>setProfileOpen(v=>!v)}><span>{displayName?.charAt(0).toUpperCase() || 'U'}</span>Account<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5"/></svg></button>
          {profileOpen && <div id="workspace-account-menu" className="workspace-dropdown"><p className="workspace-menu-title">{displayName || 'Your account'}</p>{accountLinks.map(link)}<button className="signout-control" onClick={signOut}>Logout</button></div>}
        </div>
      </div>
      <button ref={menuButton} className="workspace-menu-toggle" aria-label="Toggle menu" aria-expanded={menuOpen} aria-controls="workspace-mobile-menu" onClick={()=>setMenuOpen(v=>!v)}>{menuOpen?'Close':'Menu'}<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d={menuOpen?'m6 6 12 12M6 18 18 6':'M4 6h16M4 12h16M4 18h16'}/></svg></button>
    </div>
    {menuOpen && <div id="workspace-mobile-menu" className="workspace-mobile-menu"><p className="workspace-menu-title">Your workspace</p>{mainLinks.map(link)}{showPractice && <Link to="/interview/start">Start practice</Link>}<p className="workspace-menu-title">Account</p>{accountLinks.map(link)}<button className="signout-control" onClick={signOut}>Logout</button></div>}
  </nav>;
}
