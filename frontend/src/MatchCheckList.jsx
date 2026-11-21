import React from 'react';
import {matchChecks} from './matchChecks.js';
export default function MatchCheckList({row,registry}){
 const checks=matchChecks(row,registry),applicable=checks.filter(check=>check.state!=='na'),matched=checks.filter(check=>check.state==='pass').length;
 return <section className="transfer-match-checks"><h3>Match check <span className="match-check-count">({matched}/{applicable.length})</span></h3><small className="match-check-explanation">Applicable checks matched. {checks.length-applicable.length} not applicable. This count is not the confidence score.</small><ul className="match-check-list">{checks.map(check=><li key={check.id} className={'match-check-item check-'+check.state}><span className="match-check-symbol" aria-hidden="true">{check.state==='pass'?'✓':check.state==='fail'?'×':'–'}</span><div><strong>{check.label}</strong><span className="match-check-state">{check.state==='pass'?'Matched':check.state==='fail'?'Not matched':'Not applicable'}</span><small>{check.detail}</small></div></li>)}</ul></section>;
}
