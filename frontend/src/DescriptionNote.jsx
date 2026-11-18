import React from 'react';
import NoteComposer from './NoteComposer.jsx';

export default function DescriptionNote({value='',onChange,readOnly=false,entityType='workspace',entityId='settings',required=false,minLength=0}){
 return <NoteComposer required={required} minLength={minLength} clearOnSend={false} value={value||''} onChange={onChange} readOnly={readOnly} entityType={entityType} entityId={entityId} label="Description / notes"/>;
}
