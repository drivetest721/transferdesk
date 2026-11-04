export const exceptionActions=[
 ['require_note','Require an explanation','Example: an accountant may approve this transfer only after recording why it is valid.'],
 ['require_manager','Require Manager approval','Example: transfers to this bank need a Manager to review and approve, with a reason.'],
 ['block','Block approval','Example: these banks must never transfer to each other. No role can approve while this rule is active.'],
 ['warn','Show a warning only','Example: highlight an unusual transfer for visibility without blocking approval or changing its matching status.'],
];
export const exceptionConditions=[['any','Every transfer'],['amount_above','Amount is above'],['amount_below','Amount is below'],['description_contains','Description contains text']];
export const actionLabel=value=>exceptionActions.find(item=>item[0]===value)?.[1]||'Require an explanation';
