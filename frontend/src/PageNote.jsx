import ExampleText from './ExampleText.jsx';
import React from 'react';

export default function PageNote({title,tone='info',children}){
 return <aside className={'page-note page-note-'+tone} aria-label={title}><strong>{title}</strong><div><ExampleText>{children}</ExampleText></div></aside>;
}
