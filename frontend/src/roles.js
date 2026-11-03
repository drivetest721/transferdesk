export const roleOptions=['viewer','reviewer','manager','developer'];
export const roleLabel=role=>({viewer:'Viewer',reviewer:'Reviewer',manager:'Manager',developer:'Developer'}[role]||role);
export const canManage=role=>['manager','developer'].includes(role);
export const canReview=role=>['reviewer','manager','developer'].includes(role);
