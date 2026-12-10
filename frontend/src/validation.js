export function notificationValidation(form){
 if(!form.name.trim())return 'Enter a rule name before saving or previewing the email.';
 const recipients=form.recipients.split(/[,;]+/).map(value=>value.trim()).filter(Boolean);
 if(!recipients.length)return 'Add at least one email recipient before saving or previewing the email.';
 if(recipients.some(value=>! /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)))return 'Enter valid email recipients, separated by commas.';
 if(!form.subject.trim())return 'Enter an email subject before saving or previewing the email.';
 return '';
}

export function apiErrorMessage(error,fallback){
 if(typeof error.detail==='string')return error.detail;
 if(typeof error.detail?.message==='string')return error.detail.message;
 if(Array.isArray(error.detail))return error.detail.map(issue=>{
  const field=(issue.loc||[]).filter(part=>!['body','query','path'].includes(part)).join(' ').replaceAll('_',' ');
  const label=field?field[0].toUpperCase()+field.slice(1):'Value';
  if(['missing','string_too_short','too_short'].includes(issue.type))return `${label}: this field is required.`;
  if(issue.type==='string_pattern_mismatch'||/pattern/i.test(issue.msg||''))return `${label}: use only letters, numbers, underscores (_) and hyphens (-), starting with a letter or number. Spaces and other symbols are not allowed.`;
  if(issue.type==='string_too_long'||issue.type==='too_long')return `${label}: this value is too long. Use a shorter entry.`;
  if(issue.type==='value_error'&&/email/i.test(issue.msg||''))return `${label}: enter a valid email address.`;
  return `${label}: ${issue.msg||'check this value.'}`;
 }).join(' ');
 return fallback;
}
