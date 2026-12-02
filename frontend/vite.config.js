import {syncVersion} from './syncVersion.mjs';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';

// The root VERSION file owns the release number; package metadata is generated.
syncVersion();
const logo=['png','jpg','jpeg','webp','svg'].map(extension=>'logo.'+extension).find(name=>existsSync(fileURLToPath(new URL('./public/branding/'+name,import.meta.url))))||'logo.png';
export default {server:{proxy:{'/api':{target:process.env.QBO_DEV_API_TARGET||'http://127.0.0.1:8012'}}},define:{'import.meta.env.VITE_BRAND_LOGO':JSON.stringify('/branding/'+logo)}};
