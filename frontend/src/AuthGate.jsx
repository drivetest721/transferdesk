import React,{useEffect,useState} from 'react';
import {request,post} from './api.js';

export default function AuthGate({children}){
 const [user,setUser]=useState(null),[setup,setSetup]=useState(false),[loading,setLoading]=useState(true);
 const [username,setUsername]=useState(''),[name,setName]=useState(''),[password,setPassword]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 async function check(){setLoading(true);setError('');try{const state=await request('/api/auth/setup-status');setSetup(state.needs_setup);if(!state.needs_setup){try{setUser(await request('/api/auth/me'));}catch(e){if(e.status!==401)throw e;}}}catch(e){setError(e.message);}finally{setLoading(false);}}
 useEffect(()=>{check();},[]);
 useEffect(()=>{const expired=()=>{setUser(null);setPassword('');setSetup(false);};window.addEventListener('transferdesk-session-expired',expired);return()=>window.removeEventListener('transferdesk-session-expired',expired);},[]);
 async function submit(e){e.preventDefault();setBusy(true);setError('');try{if(setup)await post('/api/auth/bootstrap',{username,password,display_name:name});setUser(await post('/api/auth/login',{username,password}));setPassword('');setSetup(false);}catch(e){setError(e.message);}finally{setBusy(false);}}
 if(user)return children(user,async()=>{await post('/api/auth/logout',{});setUser(null);},profile=>setUser(u=>({...u,display_name:profile.display_name}))); 
 return <main className="auth-page"><section className="auth-card"><div className="auth-brand">⇄ Transfer Desk</div><h1>{loading?'Connecting…':setup?'Set up your administrator':'Welcome back'}</h1><p>{setup?'Create the first administrator to manage companies and bank accounts.':'Sign in to your reconciliation workspace.'}</p>{loading?<p>Checking your workspace…</p>:<form onSubmit={submit}>{setup&&<label>Your name<input required value={name} onChange={e=>setName(e.target.value)} autoComplete="name"/></label>}<label>Username<input required value={username} onChange={e=>setUsername(e.target.value)} autoComplete="username"/></label><label>Password<input type="password" required minLength={setup?12:1} value={password} onChange={e=>setPassword(e.target.value)} autoComplete={setup?'new-password':'current-password'}/></label>{setup&&<small>Use at least 12 characters.</small>}<button className="button primary" disabled={busy}>{busy?'Please wait…':setup?'Create administrator':'Sign in'}</button></form>}{error&&<div className="error-message" role="alert">{error}<button className="link" onClick={check}>Try again</button></div>}</section></main>;
}
