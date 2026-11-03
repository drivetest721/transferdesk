import {useEffect,useState} from 'react';
import {request} from './api.js';
export function useRegistry(){
 const [registry,setRegistry]=useState({customers:[],companies:[],accounts:[]}),[loading,setLoading]=useState(true),[error,setError]=useState('');
 async function refresh(){setError('');try{setRegistry(await request('/api/registry'));}catch(e){setError(e.message);}finally{setLoading(false);}}
 useEffect(()=>{refresh();},[]);
 return {registry,loading,error,refresh};
}
