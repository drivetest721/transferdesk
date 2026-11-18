import React,{useState} from 'react';
import {APP_VERSION as installedVersion} from './appVersion.js';
import CustomSelect from './CustomSelect.jsx';
import {releaseHistory,sameVersion,releaseDisplayVersion} from './releaseHistory.js';
import changelog from '../../CHANGELOG.md?raw';

function inline(text){
 return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part,index)=>part.startsWith('**')?<strong key={index}>{part.slice(2,-2)}</strong>:part.startsWith('`')?<code key={index}>{part.slice(1,-1)}</code>:part);
}

export default function ReleaseNotes(){
 const releases=releaseHistory(changelog),latest=releases[0];
 const [selected,setSelected]=useState('all');
 return <div className="release-history">{releases.filter(release=>selected==='all'||selected===release.version).map(release=><article className="panel release-notes" key={release.version} aria-label={`Version ${release.version}`}><div className="release-notes-content"><div className="release-heading"><h2>Version {releaseDisplayVersion(release.version,installedVersion)}</h2><div className="release-flags"><span className={release===latest?'release-flag latest':'release-flag older'}>{release===latest?'Latest version':'Previous version'}</span>{sameVersion(release.version,installedVersion)&&<span className="release-flag installed">Your version</span>}</div></div><p className="release-date">Released {release.date}</p>{release.blocks.map((block,index)=>{
  const heading=block.match(/^(#{1,3}) (.*)$/);
  if(heading){const Heading=heading[1].length===3?'h3':'h2';return <Heading key={index}>{inline(heading[2])}</Heading>;}
  if(block.startsWith('- '))return <ul key={index}>{block.split(/\r?\n/).map((line,i)=><li key={i}>{inline(line.replace(/^- /,''))}</li>)}</ul>;
  return <p key={index}>{inline(block)}</p>;
 })}</div></article>)}</div>;
}
