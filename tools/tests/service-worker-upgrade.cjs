/* Real-browser regression for upgrades from a cached pre-consolidation release.
   Requires Playwright and a read-only API proxy (GAMEDEX_API, default localhost:18080).
   The previous release must exist in git history. No API writes are forwarded.

   What this exercises is the service worker, not the data, so the live API is kept as far
   out of the timing as it can be. The page loads five times, and it used to send ~130
   requests through the tunnel to do it, mostly poster images. A slow cluster stalled
   those images, they held all six of the browser's connections to this origin, and the
   worker's install and /api/data queued behind them until a 30s wait gave up. So:
   images are a 1x1 PNG served locally, every other API URL is fetched live once and then
   answered from memory, a dropped connection is retried once, and each wait allows the
   120s the other live tests allow. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const http=require('node:http');
const {execFileSync}=require('node:child_process');
// A transparent 1x1 PNG: the poster grid renders, and nothing leaves the machine for it.
const PIXEL=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==','base64');
const IMAGE_API=/^\/api\/(img|shelf\/face|manual)/;
const LIVE_WAIT=120000;
(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'gamedex-upgrade-'));
 const archive=execFileSync('git',['archive','fa105a7','static'],{maxBuffer:32*1024*1024});
 execFileSync('tar',['-x','-C',tmp],{input:archive});
 const old=path.join(tmp,'static'), current=path.resolve('static');
 const [apiHost,apiPort]=(process.env.GAMEDEX_API || 'localhost:18080').split(':');
 let release='old', shellReads=0;
 // One live fetch per URL, shared by concurrent callers and every later page load.
 const apiCache=new Map();
 const fetchOnce=(u)=>new Promise((resolve,reject)=>{
  const proxy=http.request({hostname:apiHost,port:apiPort,path:u,method:'GET'},r=>{
   const chunks=[];r.on('data',c=>chunks.push(c));r.on('error',reject);
   r.on('end',()=>resolve({status:r.statusCode,headers:r.headers,body:Buffer.concat(chunks)}));
  });
  proxy.setTimeout(LIVE_WAIT,()=>proxy.destroy(new Error('API timeout')));
  proxy.on('error',reject);proxy.end();
 });
 const apiGet=(u)=>{
  if(!apiCache.has(u)){
   const p=fetchOnce(u).catch(()=>fetchOnce(u));
   apiCache.set(u,p);p.catch(()=>apiCache.delete(u));
  }
  return apiCache.get(u);
 };
 const server=http.createServer((req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(url.pathname.startsWith('/api/')){
   if(req.method!=='GET'){res.writeHead(405);res.end();return;}
   if(IMAGE_API.test(url.pathname)){res.writeHead(200,{'content-type':'image/png','cache-control':'no-store'});res.end(PIXEL);return;}
   apiGet(req.url).then(({status,headers,body})=>{res.writeHead(status,headers);res.end(body);},
     ()=>{res.writeHead(502);res.end();});
   return;
  }
  const file=url.pathname==='/'?'index.html':url.pathname.slice(1);
  const partial=release==='mixed' && ['components/lists/preview.js','components/lists/table.js'].includes(file);
  const root=release==='new' || release==='future' || partial ? current : old;
  const filename=path.join(root,file);
  if(!filename.startsWith(root+path.sep) || !fs.existsSync(filename)){res.writeHead(404);res.end();return;}
  const type={'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.html':'text/html','.woff2':'font/woff2'}[path.extname(filename)] || 'application/octet-stream';
  res.setHeader('content-type',type);res.setHeader('cache-control','no-store');
  if(release==='future' && /\.(js|css|html)$/.test(file) && file!=='sw.js'){
   shellReads++;res.end(file.endsWith('.js')?'throw Error("Mixed release fetched")':'INVALID FUTURE RELEASE');return;
  }
  res.end(fs.readFileSync(filename));
 });
 let browser;
 try{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const origin=`http://127.0.0.1:${server.address().port}`;
  browser=await chromium.launch({headless:true,args:['--no-sandbox']});
  const context=await browser.newContext();const page=await context.newPage();
  page.setDefaultTimeout(LIVE_WAIT);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(origin+'/?tab=games');
  await page.waitForFunction(()=>navigator.serviceWorker.controller);
  await page.waitForSelector('#pager input');
  // Reproduce the former worker refreshing individual callers ahead of helpers.
  release='mixed';
  await page.evaluate(async()=>{await fetch('components/lists/preview.js');await fetch('components/lists/table.js');});
  await page.waitForFunction(async()=>{const r=await caches.match('components/lists/table.js');return r && (await r.text()).includes('posterClassName(row)');});
  await page.reload();
  await page.waitForFunction(()=>document.body.innerText.includes('posterClassName is not defined'));
  assert.equal(await page.evaluate(()=>typeof createPager),'undefined');
  console.log('Reproduced cached-release startup failure.');
  // New worker must replace the poisoned cache and trigger the existing reload.
  release='new';errors.length=0;
  await page.evaluate(()=>navigator.serviceWorker.getRegistration().then(r=>r.update()));
  await page.waitForFunction(()=>typeof createPager==='function' && typeof posterClassName==='function');
  await page.waitForSelector('#pager input');
  assert.ok(!await page.locator('body').innerText().then(t=>t.includes('Error:')));
  await page.locator('#pager button').nth(2).click();
  assert.equal(await page.locator('#pager input').inputValue(),'2');
  // A subsequent server release cannot rewrite this worker's installed assets.
  release='future';
  await page.goto(origin+'/?tab=games&per=25');await page.waitForSelector('#pager input');
  await page.evaluate(()=>fetch('components/lists/poster-card.js').then(r=>r.text()));
  assert.equal(shellReads,0,'Installed shell must not revalidate individual files');
  await context.setOffline(true);
  await page.goto(origin+'/?tab=games&per=50');await page.waitForSelector('#pager input');
  assert.equal(await page.evaluate(()=>typeof createPager),'function');
  assert.deepEqual(errors,[]);
  console.log('Poisoned-cache recovery, coherent shell, query-route reloads and offline startup passed.');
 }finally{
  if(browser)await browser.close();
  await new Promise(resolve=>server.close(resolve));
  fs.rmSync(tmp,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
