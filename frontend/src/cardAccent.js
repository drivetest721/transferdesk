// Resolve hue collisions within the registry so visible records have distinct accents.
function hue(id){let hash=0;for(const char of String(id))hash=(hash*31+char.charCodeAt(0))>>>0;return hash%360;}
export function cardAccent(id,ids=[id]){const used=new Set();let result=hue(id);for(const key of [...new Set(ids)].sort()){let value=hue(key),tries=0;while(used.has(value)&&tries++<360)value=(value+23)%360;used.add(value);if(key===id){result=value;break;}}return {'--card-accent':`hsl(${result} 47% 42%)`,'--card-tint':`hsl(${result} 45% 96%)`};}
