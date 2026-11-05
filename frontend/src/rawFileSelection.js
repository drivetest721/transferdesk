import {uploadWarnings} from './uploadValidation.js';

export function rawSelectionWarnings(incoming,existing,bank,company){
 const issues=uploadWarnings(incoming,existing.map(item=>item.file));
 if(!bank||bank.company_code!==company||!bank.effective_active||bank.account_type!=='Bank')issues.push('Choose an active bank account for this company before adding a file.');
 if(incoming.length!==1)issues.push('Add one file for the selected bank. Combine all required months into that one file first.');
 if(bank&&existing.some(item=>item.bank_account_id===bank.id))issues.push('This bank already has a file in this check. Remove that file before adding a replacement.');
 return issues;
}
export const sizeLabel=bytes=>`${(bytes/1024/1024).toFixed(bytes<1024*1024?4:2)} MB (${bytes.toLocaleString('en-US')} bytes)`;
