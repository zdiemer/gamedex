/* Shell installation must be all-or-nothing and active releases immutable. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('static/sw.js','utf8');
function worker({failInstall=false}={}){
 const handlers={},state={skips:0,fetches:0,matches:[],requests:[]};
 const context={URL,Request,Response,Set,console,
  self:{location:{origin:'https://gamedex.test',href:'https://gamedex.test/sw.js'},
   addEventListener:(name,fn)=>handlers[name]=fn,skipWaiting:()=>state.skips++,clients:{claim(){}}},
  caches:{open:async name=>({
   addAll:async requests=>{state.requests=requests;if(failInstall)throw Error('Missing runtime asset');},
   match:async url=>{state.matches.push({name,url});return new Response('installed release');},
   put(){throw Error('Active shell must never be rewritten');},
  }),match(){throw Error('Shell must not search older release caches');}},
  fetch:async()=>{state.fetches++;return new Response('next release');},
 };
 vm.runInNewContext(source,context);
 return {handlers,state};
}
(async()=>{
 let pending;
 const failed=worker({failInstall:true});
 failed.handlers.install({waitUntil(p){pending=p;}});
 await assert.rejects(pending,/Missing runtime asset/);
 assert.equal(failed.state.skips,0,'An incomplete shell must not take control');
 const good=worker();good.handlers.install({waitUntil(p){pending=p;}});await pending;
 assert.equal(good.state.skips,1);assert.ok(good.state.requests.length>100);
 assert.ok(good.state.requests.every(r=>r.cache==='reload'));
 for(const pathname of ['/?tab=games','/index.html?tab=themes','/components/controls/pager.js?cachebust=1']){
  good.handlers.fetch({request:new Request('https://gamedex.test'+pathname),respondWith(p){pending=p;}});
  assert.equal(await (await pending).text(),'installed release');
 }
 assert.deepEqual(good.state.matches.map(x=>x.url),[
  'https://gamedex.test/index.html','https://gamedex.test/index.html','https://gamedex.test/components/controls/pager.js']);
 assert.ok(good.state.matches.every(x=>x.name.startsWith('gamedex-shell-')));
 assert.equal(good.state.fetches,0);
 console.log('Service worker: atomic install failure, cache bypass, release isolation and SPA route normalization passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
/* Media caches are unversioned and survive deploys; versioned caches do not. */
function mediaWorker(seed){
 const stores=new Map(Object.entries(seed).map(([k,v])=>[k,new Map(v.map(u=>[u,new Response(u)]))]));
 const handlers={},state={fetches:[],pending:[]};
 const open=async name=>{
  if(!stores.has(name))stores.set(name,new Map());const m=stores.get(name);
  return {match:async r=>m.get(r.url||r),put:async(r,res)=>{m.delete(r.url);m.set(r.url,res);},
   keys:async()=>[...m.keys()].map(u=>new Request(u)),delete:async r=>m.delete(r.url||r)};
 };
 const context={URL,Request,Response,Set,Math,console,
  self:{location:{origin:'https://gamedex.test',href:'https://gamedex.test/sw.js'},
   addEventListener:(name,fn)=>handlers[name]=fn,skipWaiting(){},clients:{claim(){}}},
  caches:{open,keys:async()=>[...stores.keys()],delete:async k=>stores.delete(k),
   match:async()=>undefined},
  fetch:async r=>{state.fetches.push(r.url);return new Response('net',{status:200});},
 };
 vm.runInNewContext(source,context);
 const fetchOnce=async url=>{let p;handlers.fetch({request:new Request(url),respondWith(x){p=x;},
  waitUntil(x){state.pending.push(x);}});const res=await p;await Promise.all(state.pending);return res;};
 return {handlers,stores,state,fetchOnce};
}
(async()=>{
 const version=source.match(/const VERSION = "([^"]+)"/)[1];
 const many=(n,pre)=>Array.from({length:n},(_,i)=>`https://gamedex.test/${pre}?u=${i}`);
 const w=mediaWorker({
  'gamedex-shell-v0.0.1':['x'],'gamedex-data-v0.0.1':['y'],
  'gamedex-media':many(3005,'api/img'),'gamedex-manuals':many(30,'api/manual'),
 });
 let pending;w.handlers.activate({waitUntil(p){pending=p;}});await pending;
 assert.ok(!w.stores.has('gamedex-shell-v0.0.1')&&!w.stores.has('gamedex-data-v0.0.1'),'Old release caches are evicted');
 const media=[...w.stores.get('gamedex-media').keys()],manuals=[...w.stores.get('gamedex-manuals').keys()];
 assert.equal(media.length,3000,'Media survives the deploy, capped');
 assert.equal(media[0],'https://gamedex.test/api/img?u=5','Oldest media trimmed first');
 assert.equal(manuals.length,25);
 // Routing: images and manual covers to media, PDFs to manuals, API JSON to the versioned data cache.
 await w.fetchOnce('https://gamedex.test/api/img?u=new');
 await w.fetchOnce('https://gamedex.test/api/manual/cover?u=m');
 await w.fetchOnce('https://gamedex.test/api/manual?u=pdf');
 const before=w.state.fetches.length;
 assert.equal(await (await w.fetchOnce('https://gamedex.test/api/img?u=new')).text(),'net');
 assert.equal(w.state.fetches.length,before,'A cached image is served without the network');
 assert.ok(w.stores.get('gamedex-media').has('https://gamedex.test/api/manual/cover?u=m'));
 assert.ok(w.stores.get('gamedex-manuals').has('https://gamedex.test/api/manual?u=pdf'));
 assert.equal(w.stores.get('gamedex-manuals').size,25,'Manuals trim on every write');
 assert.ok(!w.stores.get('gamedex-media').has('https://gamedex.test/api/manual?u=pdf'));
 let dataP;w.handlers.fetch({request:new Request('https://gamedex.test/api/data'),respondWith(p){dataP=p;}});await dataP;
 await new Promise(r=>setTimeout(r,0));
 assert.ok(w.stores.get(`gamedex-data-${version}`).has('https://gamedex.test/api/data'),'API JSON stays in the versioned cache');
 console.log('Service worker: media caches survive deploys, are capped oldest-first, and route by kind.');
})().catch(e=>{console.error(e);process.exitCode=1;});
