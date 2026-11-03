import React from 'react';

export default function PageNote({title,tone='info',children}){
 return <aside className={'page-note page-note-'+tone} aria-label={title}><strong>{title}</strong><div>{children}</div></aside>;
}
