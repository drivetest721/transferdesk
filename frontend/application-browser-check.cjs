// Owns a fresh SQLite API, Vite and Chrome. Never uses the operational database.
const fs=require('node:fs'),path=require('node:path'),net=require('node:net'),{spawn}=require('node:child_process');
const root=path.resolve(__dirname,'..'),folder=path.join(root,'backend/data/application-ui-'+Date.now());
fs.mkdirSync(folder,{recursive:true});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
async function free(port){await new Promise((resolve,reject)=>{const server=net.createServer();server.once('error',reject);server.listen(port,'127.0.0.1',()=>server.close(resolve));});}
async function ready(url){for(let i=0;i<150;i++){try{const response=await fetch(url,{signal:AbortSignal.timeout(2000)});await response.arrayBuffer();if(response.ok)return;}catch{}await pause(100);}throw Error('Service unavailable: '+url);}
async function main(){
 for(const port of [8012,5174,9223])await free(port);
 const children=[],logs=[];
 function start(command,args,env,logName){const log=fs.openSync(path.join(folder,logName),'w');logs.push(log);const child=spawn(command,args,{cwd:root,env:{...process.env,...env},stdio:['ignore',log,log],windowsHide:true});children.push(child);return child;}
 async function check(file,args=[]){await new Promise((resolve,reject)=>{const child=spawn(process.execPath,[path.join(__dirname,file),...args],{cwd:root,stdio:'pipe',windowsHide:true});children.push(child);const log=fs.createWriteStream(path.join(folder,file.replace('.cjs','')+'-'+args.join('-')+'.log'));child.stdout.on('data',chunk=>{process.stdout.write(chunk);log.write(chunk);});child.stderr.on('data',chunk=>{process.stderr.write(chunk);log.write(chunk);});const timer=setTimeout(()=>{child.kill();reject(Error('Timed out: '+file));},240000);child.on('exit',code=>{clearTimeout(timer);log.end();code===0?resolve():reject(Error(file+' exited '+code));});});}
 try{
  const server=path.join(folder,'serve.py');
  fs.writeFileSync(server,`import sys, os\nfrom pathlib import Path\nsys.path.insert(0,${JSON.stringify(root)})\nfrom backend.app.main import create_app\nimport uvicorn\napp=create_app(Path(__file__).parent/'service')\nuvicorn.run(app,host='127.0.0.1',port=8012)\n`);
  start(path.join(root,'.venv/Scripts/python.exe'),[server],{QBO_FRONTEND_ORIGINS:'http://127.0.0.1:5174',QBO_WRITE_ENABLED:'false',QBO_PRODUCTION_WRITE_ENABLED:'false',SMTP_HOST:'',MAIL_HOST:''},'api.log');
  start(process.execPath,[path.join(__dirname,'node_modules/vite/bin/vite.js'),__dirname,'--host','127.0.0.1','--port','5174','--strictPort'],{VITE_API_BASE_URL:'http://127.0.0.1:8012'},'vite.log');
  await ready('http://127.0.0.1:8012/api/health');await ready('http://127.0.0.1:5174/');
  start('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--remote-debugging-port=9223','--user-data-dir='+path.join(folder,'chrome'),'about:blank'],{},'chrome.log');
  await ready('http://127.0.0.1:9223/json');
  await check('matching-cycle-browser-check.cjs');
  await check('application-pages-browser-check.cjs');
  await check('controls-browser-check.cjs');
  fs.writeFileSync(path.join(folder,'results.json'),JSON.stringify({passed:true,checks:['import-match-approve-export-reload','pages-and-role-access','desktop-mobile-controls']},null,2));
  console.log('PASS application UI regression. Artifacts: '+folder);
 }finally{for(const child of children.reverse())if(child.exitCode===null)child.kill();for(const log of logs)fs.closeSync(log);}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
