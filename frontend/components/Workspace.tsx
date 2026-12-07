'use client';
import Link from 'next/link';
import {usePathname,useRouter,useSearchParams} from 'next/navigation';
import {useState,useEffect,useCallback,FormEvent} from 'react';
import {LayoutDashboard,ShoppingCart,Package,Users,BookOpen,BarChart3,ShieldCheck,Settings,History,Truck,Bell,Menu,LogOut,Search,Layers,HelpCircle} from 'lucide-react';
import type {Envelope,RecordData} from '@/lib/types';
import {AppContext,AppForm,ThemeButton} from './shared';
import {BusinessPage} from './business';
import {DocumentEditor,DocumentDetail,PrintDocument} from './documents';
import {SecurityPage,ImportPage,ReconcilePage,PlatformPage,AllocatePage} from './operations';
const icons:Record<string,typeof LayoutDashboard>={dashboard:LayoutDashboard,sales:ShoppingCart,purchases:Truck,inventory:Package,customers:Users,suppliers:Users,accounting:BookOpen,reports:BarChart3,approvals:ShieldCheck,team:Users,audit:History,settings:Settings};
export default function Workspace(){
 const path=usePathname(),query=useSearchParams(),router=useRouter();const url=path+(query.size?'?'+query.toString():'');
 const [state,setState]=useState<Envelope|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[refresh,setRefresh]=useState(0),[mobile,setMobile]=useState(false);
 const navigate=useCallback((to:string)=>{if(!to.startsWith('/')||to.startsWith('//'))return; if(to===url){setRefresh(v=>v+1)}else router.push(to);},[url,router]);
 useEffect(()=>{const control=new AbortController();setBusy(true);setError('');
  fetch('/api'+url,{cache:'no-store',signal:control.signal,headers:{accept:'application/json'}}).then(async response=>{
   const result=await response.json();if(control.signal.aborted)return;
   if(result.redirect){navigate(result.redirect);return;}
   if(!response.ok&&!result.view){setError(result.error||'Unable to open this page.');return;}setState(result);setMobile(false);
  }).catch(e=>{if(e.name!=='AbortError')setError('Could not connect. Check that the local services are running.');}).finally(()=>{if(!control.signal.aborted)setBusy(false)});
  return()=>control.abort();
 },[url,refresh,navigate]);
 const submit=async(event:FormEvent<HTMLFormElement>,action?:string)=>{
  event.preventDefault();if(busy)return;const form=event.currentTarget;
  const submitter=(event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement|null;
  const data=new FormData(form);if(submitter?.name)data.set(submitter.name,submitter.value);
  if(['delete','reverse','post','close','suspend','disable_mfa'].includes(submitter?.value||'')&&!window.confirm(`Confirm ${submitter?.value?.replaceAll('_',' ')}?`))return;
  setBusy(true);setError('');
  try{const response=await fetch('/api'+(action||url),{method:'POST',body:data,headers:{'X-CSRFToken':state?.csrf_token||'',accept:'application/json'}});const result=await response.json();
   if(result.redirect){navigate(result.redirect);return;}
   if(result.view){setState(result);if(response.status===422)window.scrollTo({top:0,behavior:'smooth'});}else if(!response.ok)setError(result.error||'Request failed.');else setRefresh(v=>v+1);
  }catch{setError('The request could not be completed. Check connectivity before retrying.');}finally{setBusy(false)}
 };
 const session=state?.session||{}; const data=state?.data||{};
 const messages=state?.messages||[];
 const content=()=>{
  if(error)return <div className="card page-error" role="alert"><h2>Unable to complete this request</h2><p>{error}</p><button onClick={()=>setRefresh(v=>v+1)}>Try again</button> <Link href="/">Back to overview</Link></div>;
  if(!state)return <div className="loading">Opening your workspace…</div>;
  if(state.view==='document_editor')return <DocumentEditor key={JSON.stringify(data.form)} data={data}/>;
  if(state.view==='document_detail')return <DocumentDetail data={data}/>;
  if(state.view==='print')return <PrintDocument data={data}/>;
  if(state.view==='security')return <SecurityPage data={data}/>;
  if(state.view==='import')return <ImportPage data={data}/>;
  if(state.view==='reconcile')return <ReconcilePage data={data}/>;
  if(state.view==='platform')return <PlatformPage data={data}/>;
  if(state.view==='allocate')return <AllocatePage data={data}/>;
  return <BusinessPage view={state.view} data={data}/>;
 };
 if(state&&['login','mfa_verify'].includes(state.view))return <AppContext.Provider value={{submit,busy,session}}><main className="login"><section className="login-story"><div className="eyebrow" style={{color:'#9fe0c9'}}>A CLEARER VIEW OF YOUR BUSINESS</div><h1>Every transaction.<br/>One connected workspace.</h1><p>Bring sales, purchasing, inventory and accounting together. Keep your records accurate and your team in sync.</p><div style={{marginTop:40,color:'#9fe0c9'}}>Ledger ERP Lite · Business, balanced.</div></section><section className="login-form"><div><Brand/><h1>{state.view==='login'?'Welcome back.':'Verify your sign-in'}</h1><p className="muted">{state.view==='login'?'Sign in to your business workspace.':'Enter a code from your authenticator or a recovery code.'}</p>{messages.map((m,i)=><div className={'flash '+m.level} role="alert" key={i}>{m.text}</div>)}{error&&<div className="flash error" role="alert">{error}</div>}<AppForm>{state.view==='login'?<><label className="field">Email address<input type="email" name="email" required defaultValue={data.email} autoComplete="username"/></label><label className="field">Password<input type="password" name="password" required autoComplete="current-password"/></label></>:<label className="field">Authentication code<input name="token" required autoComplete="one-time-code"/></label>}<button className="primary" disabled={busy}>{busy?'Please wait…':state.view==='login'?'Sign in':'Verify code'}</button></AppForm><p className="help" style={{marginTop:24}}>Your installation administrator manages account access.</p></div></section></main></AppContext.Provider>;
 return <AppContext.Provider value={{submit,busy,session}}>{busy&&<div className="busy-strip"/>}<div className="shell"><aside className={'sidebar '+(mobile?'open':'')}><Brand/><select className="workspace-switch" aria-label="Switch workspace" value={session.company?.id||''} onChange={async e=>{const fd=new FormData();fd.set('company',e.target.value);const response=await fetch('/api/switch-company/',{method:'POST',body:fd,headers:{'X-CSRFToken':state?.csrf_token||''}});const result=await response.json();if(result.redirect){setState(null);router.push('/');setRefresh(v=>v+1)}else setError(result.error||'Could not switch workspace.')}}>{session.workspaces?.map((w:RecordData)=><option key={w.id} value={w.company.id}>{w.company.name}</option>)}</select><div className="nav-label">WORKSPACE</div><nav className="nav">{session.nav_items?.map((n:RecordData)=>{const Icon=icons[n.icon]||Layers;return <Link className={n.active?'active':''} key={n.url} href={n.url}><Icon size={17}/>{n.label}</Link>})}</nav><div className="sidebar-bottom nav"><Link href="/security/"><ShieldCheck size={17}/>Account security</Link><Link href="/help/"><HelpCircle size={17}/>Getting started</Link>{session.user?.is_superuser&&<Link href="/platform/">Installation administration</Link>}<AppForm action="/logout/"><button><LogOut size={15}/>Sign out</button></AppForm></div></aside><div><header className="topbar"><div className="actions"><button className="mobile-menu icon-button" aria-label="Open navigation" onClick={()=>setMobile(!mobile)}><Menu size={19}/></button><form action="/search/"><input aria-label="Search workspace" name="q" placeholder="Search your workspace…"/><button className="icon-button" aria-label="Search"><Search size={17}/></button></form></div><div className="top-right"><ThemeButton/><Link className="btn icon-button" aria-label="Notifications" href="/notifications/"><Bell size={17}/><span className="notification-dot">{session.notification_count||0}</span></Link><span className="user-name small">{session.user?.first_name||session.user?.email}</span><div className="avatar">{(session.user?.first_name||session.user?.email||'L').slice(0,1).toUpperCase()}</div></div></header><main className="workspace">{state?.view!=='print'&&<div className="heading"><div><div className="eyebrow">{session.company?.name||'LEDGER ERP LITE'}</div><h1>{data.title||'Workspace'}</h1>{state?.view==='dashboard'&&<p className="muted small">Your business at a glance. Every number connected to your records.</p>}</div>{session.company?.demo&&<span className="badge">Demo workspace</span>}</div>}{messages.map((m,i)=><div className={'flash '+m.level} role="status" key={i}>{m.text}</div>)}{content()}</main></div></div></AppContext.Provider>;
}
function Brand(){return <Link href="/" className="brand"><div className="mark"><Layers size={24}/></div><div>Ledger<span>ERP LITE</span></div></Link>}
