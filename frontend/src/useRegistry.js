import {useEffect,useRef,useState} from 'react';
import {request} from './api.js';
export function useRegistry(){
 const [registry,setRegistry]=useState({customers:[],companies:[],accounts:[]}),[loading,setLoading]=useState(true),[error,setError]=useState('');
 const generation=useRef(0),mounted=useRef(true);
 async function refresh(){const ticket=++generation.current;setError('');setLoading(true);try{const result=await request('/api/registry');if(mounted.current&&ticket===generation.current)setRegistry(result);}catch(e){if(mounted.current&&ticket===generation.current)setError(e.message);}finally{if(mounted.current&&ticket===generation.current)setLoading(false);}}
 useEffect(()=>{mounted.current=true;refresh();return()=>{mounted.current=false;generation.current++;};},[]);
 return {registry,loading,error,refresh};
}
