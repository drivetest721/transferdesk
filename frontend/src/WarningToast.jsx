import React from 'react';
export default function WarningToast({messages,onClose}){
 if(!messages.length)return null;
 return <div className="warning-toast" role="alert"><div><strong>Upload needs attention</strong><ul>{messages.slice(0,5).map((message,i)=><li key={i}>{message}</li>)}</ul>{messages.length>5&&<p>And {messages.length-5} more warnings.</p>}</div><button type="button" className="close" aria-label="Dismiss upload warning" onClick={onClose}>×</button></div>;
}
