'use strict';
// Extract the actual application functions from index.html. Only Firebase and
// the UI/IndexedDB boundaries are simulated. The browser suite covers real IDB.
const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),{webcrypto}=require('node:crypto');
const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
const slice=(a,b)=>{let i=html.indexOf(a),j=html.indexOf(b,i+a.length);assert.ok(i>=0&&j>i,a);return html.slice(i,j)};
const i=html.indexOf('g.BackupV1='),a=html.lastIndexOf('(function(g){',i),b=html.indexOf('})(globalThis);',i);
const backup=html.slice(a,b+'})(globalThis);'.length);
const ROOT='https://firestore.googleapis.com/v1/projects/fixture/databases/(default)/documents/users/fixture/tebikae/';
const clone=x=>JSON.parse(JSON.stringify(x));
const json=(x,status=200)=>new Response(JSON.stringify(x),{status});
const wire=(d,t)=>({updateTime:t,fields:{j:{stringValue:JSON.stringify(d)},rev:{integerValue:String(d.rev)},dev:{stringValue:d.dev||''},t:{integerValue:'1'}}});
function setup(){
 let counter=0,time=0,fail=false,cloud=new Map(),calls=[],race=null,afterWrite=null,durable=null;
 const S={memos:new Map(),cats:[],held:new Map(),retired:[],trash:[],cur:null,view:'list'},M={memos:{},cats:{base:0,dirty:false,seq:0},deleted:{},uid:'fixture',lastConfirmed:0};
 const Store={mode:'db',ready:true,user:{uid:'fixture',getIdToken:async()=>'fixture-token'},base:'users/fixture/tebikae',projectId:'fixture',generation:1,auth:null,suspending:false};
 function serverSet(id,doc){cloud.set(id,{doc:clone(doc),t:'2026-12-26T00:00:'+String(++time).padStart(2,'0')+'.000000Z'})}
 const fetch=async(url,opt)=>{
   assert.ok(url.startsWith(ROOT),url);assert.equal(opt.headers.Authorization,'Bearer fixture-token');
   let u=new URL(url),id=decodeURIComponent(u.pathname.split('/').pop()),method=opt.method;
   calls.push({id,method,condition:u.search,body:opt.body&&JSON.parse(opt.body)});
   if(method==='GET'){let r=cloud.get(id);return r?json(wire(r.doc,r.t)):json({},404)}
   if(method==='DELETE'){
     let r=cloud.get(id);
     if(!r)return json({},404);
     if(u.searchParams.get('currentDocument.updateTime')!==r.t)return json({error:{status:'FAILED_PRECONDITION'}},400);
     cloud.delete(id);return json({});
   }
   assert.equal(method,'PATCH');
   if(race){let cb=race;race=null;cb(id)}
   let r=cloud.get(id),ok=r?u.searchParams.get('currentDocument.updateTime')===r.t:u.searchParams.get('currentDocument.exists')==='false';
   if(!ok)return json({error:{status:'FAILED_PRECONDITION'}},400);
   let d=JSON.parse(JSON.parse(opt.body).fields.j.stringValue);serverSet(id,d);
   if(afterWrite){let cb=afterWrite;afterWrite=null;await cb(id,d)}
   r=cloud.get(id);return json(wire(r.doc,r.t));
 };
 const ctx=vm.createContext({TextEncoder,TextDecoder,crypto:webcrypto,AbortController,setTimeout,clearTimeout,fetch,Store,S,M,DEV:'device',PUSH_DELAY:5400,DEVICE:()=>'Mac',
  uid:()=>('id'+(++counter)),nextRev:base=>Math.max((base||0)+1,100),offline:()=>false,editingCur:()=>false,
  withTimeout:p=>p,renderKeep:()=>{},reconnectRemote:async()=>{},warnCut:()=>{},toast:()=>{},cancelJob:()=>{},queue:()=>{},verSave:async()=>{},H:new Map(),ov:{hidden:true},sheet:{querySelector:()=>null},closeSheet:()=>{},
  esc:s=>s,plainOf:s=>s,cleanStr:s=>s,paintStatus:()=>{},
  mmeta:id=>M.memos[id]||(M.memos[id]={base:0,dirty:false,seq:0}),
  backupCats:xs=>xs.map(x=>({id:x.id,name:x.name})),
  backupMemo:x=>x,
  protect:async(fn)=>fn(clone({meta:M,cats:S.cats,memos:[...S.memos.values()].map(m=>({...ctx.serialize(m),id:m.id}))}),'before'),
  commitProtected:async(snap,before,publish)=>{if(fail)throw Error('injected local failure');publish();durable=clone(snap);},
  persistForSync:async()=>{if(fail)throw Error('injected local failure');durable=clone({meta:M,cats:S.cats,memos:[...S.memos.values()].map(m=>({...ctx.serialize(m),id:m.id}))})},
  moveToTrash:async(loc,remote)=>{S.memos.delete(loc.id);delete M.memos[loc.id];}
 });
 vm.runInContext(backup,ctx);ctx.BAK=ctx.BackupV1;
 vm.runInContext(slice('function itemsOf(m){','function cur(){')+
 slice('function cloudSession(){','async function reconnectRemote(){')+
 slice('async function applyRemoteMemo(id,v,','/* 別の端末の変更で、メモの中身が大きく減ったときに知らせる */')+
 slice('async function applyRemoteCats(v,','function showCategoryConflict('),ctx);
 const doc=(body,rev=10)=>({app:'Tebikae',v:2,title:'fixture',body,cat:'',created:1,updated:1,order:0,archived:false,hideDone:false,items:[],rev,dev:'other-device'});
 function local(id,body){S.memos.set(id,ctx.deserialize(id,doc(body)));M.memos[id]={base:0,dirty:true,seq:1}}
 function edit(id,body){S.memos.get(id).body=body;M.memos[id].dirty=true;M.memos[id].seq++}
 return {ctx,S,M,Store,cloud,calls,serverSet,doc,local,edit,get durable(){return durable},setRace:cb=>race=cb,setAfter:cb=>afterWrite=cb,fail:v=>fail=v};
}
test('new memo is created only if absent, existing memo uses server updateTime, no blind writes',async()=>{
 const t=setup();t.local('memo','first');await t.ctx.pushMemo('memo');
 assert.equal(t.calls[1].condition,'?currentDocument.exists=false');assert.equal(t.M.memos.memo.dirty,false);
 t.edit('memo','second');await t.ctx.pushMemo('memo');
 assert.ok(t.calls.at(-1).condition.startsWith('?currentDocument.updateTime='));assert.equal(t.cloud.get('memo').doc.body,'second');assert.equal(t.M.memos.memo.dirty,false);
 assert.equal(t.durable.meta.memos.memo.dirty,false);
});
test('concurrent remote update, including same app revision, never overwrites; both versions remain',async()=>{
 const t=setup();t.local('memo','first');await t.ctx.pushMemo('memo');const rev=t.cloud.get('memo').doc.rev;
 t.edit('memo','local changes');
 t.setRace(id=>t.serverSet(id,t.doc('remote changes',rev)));
 await t.ctx.pushMemo('memo');
 assert.equal(t.cloud.get('memo').doc.body,'remote changes');assert.equal(t.S.memos.get('memo').body,'remote changes');
 assert.equal([...t.S.memos.values()].filter(m=>m.body==='local changes'&&m.title.includes('競合版')).length,1);
});
test('uncertain commit is reconciled by exact persisted operation; later edits stay dirty',async()=>{
 const t=setup();t.local('memo','first');t.setAfter(async()=>{throw Error('lost reply')});
 await assert.rejects(t.ctx.pushMemo('memo'),/lost reply/);
 const op=t.M.memos.memo.pending.doc.syncOp;assert.equal(t.durable.meta.memos.memo.pending.doc.syncOp,op);
 t.edit('memo','later');await t.ctx.pushMemo('memo');
 assert.equal(t.cloud.get('memo').doc.body,'first');assert.equal(t.M.memos.memo.dirty,true);assert.equal(t.M.memos.memo.pending,undefined);
 await t.ctx.pushMemo('memo');assert.equal(t.cloud.get('memo').doc.body,'later');assert.equal(t.M.memos.memo.dirty,false);assert.equal(t.S.memos.size,1);
});
test('local failure while staging operation prevents any cloud write',async()=>{
 const t=setup();t.local('memo','first');t.fail(true);
 await assert.rejects(t.ctx.pushMemo('memo'),/local failure/);assert.equal(t.calls.filter(c=>c.method==='PATCH').length,0);
 assert.equal(t.M.memos.memo.dirty,true);
});
test('dirty legacy baseline without a fingerprint never overwrites based on revision alone',async()=>{
 const t=setup();t.local('memo','local');t.M.memos.memo.base=10;t.serverSet('memo',t.doc('cloud',10));
 await t.ctx.pushMemo('memo');
 assert.equal(t.calls.filter(c=>c.method==='PATCH').length,0);
 assert.equal(t.S.memos.get('memo').body,'cloud');assert.equal([...t.S.memos.values()].some(m=>m.body==='local'),true);
});
test('different category names with the same ID are held for explicit decision',async()=>{
 const t=setup();t.S.cats=[{id:'c1',name:'original'}];t.M.cats.dirty=true;t.M.cats.seq=1;
 await t.ctx.pushCats();t.S.cats[0].name='local';t.M.cats.dirty=true;t.M.cats.seq++;
 t.serverSet('_meta',{app:'Tebikae',categories:[{id:'c1',name:'remote'}],rev:100,dev:'other'});
 await t.ctx.pushCats();
 assert.equal(t.S.cats[0].name,'local');assert.equal(t.M.cats.conflict.remote[0].name,'remote');assert.equal(t.cloud.get('_meta').doc.categories[0].name,'remote');
 assert.equal(t.durable.meta.cats.conflict.remote[0].name,'remote');
});
test('auth generation changes before the write: reject without sending any patch',async()=>{
 const t=setup();t.local('memo','first');
 const orig=t.ctx.persistForSync;t.ctx.persistForSync=async()=>{await orig();t.Store.generation++};
 await assert.rejects(t.ctx.pushMemo('memo'),/セッションが変更/);assert.equal(t.calls.filter(c=>c.method==='PATCH').length,0);
});
test('malformed server payload never overwrites the local memo',async()=>{
 const t=setup();t.local('memo','mine');t.serverSet('memo',{app:'Tebikae',rev:10,dev:'other',body:'bad'});
 await assert.rejects(t.ctx.pushMemo('memo'),/メモ同期データ/);assert.equal(t.S.memos.get('memo').body,'mine');assert.equal(t.calls.filter(c=>c.method==='PATCH').length,0);
});

test('actual deletion verifies the exact acknowledged fingerprint and current server updateTime',async()=>{
 const t=setup();t.serverSet('memo',t.doc('known'));const fp=await t.ctx.fingerprint(t.cloud.get('memo').doc);
 t.M.deleted.memo={base:10,fp,gen:'delete'};
 await t.ctx.pushDelete('memo');
 assert.equal(t.cloud.has('memo'),false);
 assert.ok(t.calls.at(-1).condition.startsWith('?currentDocument.updateTime='));
 assert.equal(t.M.deleted.memo,undefined);
});
test('legacy or same-revision changed deletion target remains on server',async()=>{
 for(const known of [false,true]){
  const t=setup();t.serverSet('memo',t.doc('old'));const fp=await t.ctx.fingerprint(t.cloud.get('memo').doc);
  t.serverSet('memo',t.doc('new',10));t.M.deleted.memo={base:10,fp:known?fp:null,gen:'delete'};
  await t.ctx.pushDelete('memo');
  assert.equal(t.cloud.get('memo').doc.body,'new');assert.equal(t.calls.some(c=>c.method==='DELETE'),false);
 }
});
test('a queued snapshot of a memo already in trash must be checked against server before showing it',async()=>{
 const t=setup();t.S.trash.push({doc:'memo'});
 await t.ctx.applyRemoteMemo('memo',t.doc('stale'),true,t.ctx.cloudSession());
 assert.equal(t.S.memos.has('memo'),false);assert.equal(t.calls[0].method,'GET');
});

test('account-bound data stays locked while login state is unknown, without a premature login prompt',()=>{
 const nodes={main:{style:{},inert:false},ownerLock:{hidden:true},ownerMessage:{textContent:''},ownerLogin:{hidden:true},bSearch:{hidden:false},q:{disabled:false}};
 const M={uid:'fixture'},Store={authKnown:false,user:null},S={cur:'memo',view:'detail',mode:'ready'};
 let rendered=0,copyCancelled=0;
 const ctx=vm.createContext({M,Store,S,$:id=>nodes[id],endOutlineCopy(){copyCancelled++},closeSheet(){},renderMemoImages(){},closeContentMenu(){},render(){rendered++}});
 vm.runInContext(slice('function ownerLocked(){','function resetPass(){'),ctx);
 const update=()=>ctx.updateOwnerLock();
 const protectedView=()=>{
  assert.equal(nodes.main.style.display,'none');assert.equal(nodes.main.inert,true);
  assert.equal(nodes.ownerLock.hidden,false);assert.equal(nodes.bSearch.hidden,true);assert.equal(nodes.q.disabled,true);
  assert.equal(S.cur,null);assert.equal(S.view,'list');assert.ok(copyCancelled>0);
 };
 update();protectedView();assert.equal(nodes.ownerMessage.textContent,'読み込み中…');assert.equal(nodes.ownerLogin.hidden,true);assert.equal(rendered,0);
 Store.authKnown=true;Store.user={uid:'fixture'};update();
 assert.equal(nodes.main.style.display,'');assert.equal(nodes.main.inert,false);assert.equal(nodes.ownerLock.hidden,true);
 assert.equal(nodes.ownerLogin.hidden,true);assert.equal(nodes.bSearch.hidden,false);assert.equal(nodes.q.disabled,false);assert.equal(rendered,1);
 for(const user of [null,{uid:'another'}]){
  Store.user=user;update();protectedView();assert.match(nodes.ownerMessage.textContent,/元のアカウントでログインしてください/);assert.equal(nodes.ownerLogin.hidden,false);
 }
 M.uid=null;Store.authKnown=false;Store.user=null;update();
 assert.equal(nodes.main.inert,false);assert.equal(nodes.ownerLock.hidden,true);assert.equal(nodes.ownerLogin.hidden,true);
});

test('an older client editing text without images does not discard known image references',async()=>{
 const t=setup();t.local('memo','local');t.S.memos.get('memo').images=[{id:'image-a',name:'a.png'}];
 await t.ctx.pushMemo('memo');const rev=t.cloud.get('memo').doc.rev;
 t.serverSet('memo',t.doc('legacy edit',rev+1));
 await t.ctx.applyRemoteMemo('memo',t.cloud.get('memo').doc,false);
 assert.equal(t.S.memos.get('memo').body,'legacy edit');
 assert.deepEqual(clone(t.S.memos.get('memo').images),[{id:'image-a',name:'a.png'}]);
 assert.equal(t.M.memos.memo.dirty,true);
 await t.ctx.pushMemo('memo');assert.deepEqual(t.cloud.get('memo').doc.images,[{id:'image-a',name:'a.png'}]);
});
test('explicit remote removal of image references is not mistaken for a legacy client',async()=>{
 const t=setup();t.local('memo','local');t.S.memos.get('memo').images=[{id:'image-a',name:'a.png'}];
 await t.ctx.pushMemo('memo');const rev=t.cloud.get('memo').doc.rev;
 t.serverSet('memo',{...t.doc('same memo',rev+1),images:[]});
 await t.ctx.applyRemoteMemo('memo',t.cloud.get('memo').doc,false);
 assert.deepEqual(clone(t.S.memos.get('memo').images),[]);assert.equal(t.M.memos.memo.dirty,false);
});
