'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),{webcrypto}=require('node:crypto');
const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
const js=[...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m=>m[1]).join('\n');
const slice=(a,b)=>{const i=js.indexOf(a),j=js.indexOf(b,i+a.length);assert.ok(i>=0&&j>i,a);return js.slice(i,j)};
const blob=new Blob(['synthetic'],{type:'image/png'}),other=new Blob(['different'],{type:'image/png'});
const refs=[{id:'image-a',name:'a.png'},{id:'image-b',name:'b.png'}],copy=x=>JSON.parse(JSON.stringify(x));
function setup(extra={}){
 const c=vm.createContext({TextEncoder,TextDecoder,Uint8Array,Uint32Array,ArrayBuffer,DataView,Blob,crypto:webcrypto,console,VERSION:'1.63.15',esc:x=>x,cleanStr:x=>x,plainOf:x=>x,Map,Set,...extra});
 for(const name of ['backup-v1.js'])vm.runInContext(fs.readFileSync(path.join(__dirname,name),'utf8'),c);
 c.BAK=c.BackupV1;
 vm.runInContext(slice('function itemsOf(m){','function cur(){')+slice('function isBlank(m){','function historyContent(')+slice('function stateOf(m){','function hist(')+slice('function applyState(m, st){','function undo(')+slice('function bodyQuiet(){','function paintBody(')+slice('function contentAddItems(m){','function openContentMenu(')+slice('function memoImageIds(records){','// A missing image is associated'),c);
 return c;
}
test('image UI is in executable script and the toolbar follows the title/body/outline/image structure',()=>{
 assert.ok(js.includes('installListReorder(memoImageArea,'));
 const pos=id=>html.indexOf('id="'+id+'"');
 assert.ok(pos('mt')<pos('mb')&&pos('mb')<pos('outline')&&pos('outline')<pos('memoImages'));
 assert.ok(pos('bAddContent')<pos('bMenu'));
 assert.ok(!html.includes('id="bAddFirst"'));
});
test('image references serialize independently of file data; legacy absence and explicit empty remain distinct',()=>{
 const c=setup(),m=c.deserialize('m',{title:'memo',items:[]});
 assert.equal(c.serialize(m).images,undefined);assert.equal(c.isBlank(c.deserialize('m',{})),true);
 m.title='';m.images=refs;assert.equal(c.isBlank(m),false);
 assert.deepEqual(copy(c.serialize(m).images),refs);assert.deepEqual(copy(c.deserialize('m',c.serialize(m)).images),refs);
 assert.deepEqual(copy(c.serialize(c.deserialize('m',{images:[]})).images),[]);
 for(const value of [null,{},[{id:'bad/id'}],[refs[0],refs[0]]])assert.throws(()=>c.deserialize('m',{images:value}));
});
test('menu and blank body adapt to outline and image combinations',()=>{
 let m,mb={};const c=setup({cur:()=>m,mb,document:{activeElement:null},openBody(){},addFirst(){}});
 m=c.deserialize('m',{});const labels=()=>copy(c.contentAddItems(m).map(x=>x[0]));
 assert.deepEqual(labels(),['アウトラインを追加','画像を追加']);assert.equal(c.bodyQuiet(),false);
 m.images=refs;assert.deepEqual(labels(),['本文を書く','アウトラインを追加','画像を追加']);assert.equal(c.bodyQuiet(),true);
 c.document.activeElement=mb;assert.equal(c.bodyQuiet(),false);c.document.activeElement=null;
 m.root.ch=[{id:'n',a:false,ch:[]}];assert.deepEqual(labels(),['本文を書く','画像を追加']);
 m.body='text';assert.deepEqual(labels(),['画像を追加']);assert.equal(c.bodyQuiet(),false);
 m.body='';m.images=[];m.root.ch[0].a=true;assert.equal(c.bodyQuiet(),false);
});
test('undo and redo restore ordered references, without needing or deleting blob data',()=>{
 const c=setup({curFocus:()=>null,markDirty(){},render(){},updUR(){}}),m=c.deserialize('m',{title:'memo'});
 const old=c.stateOf(m);m.images=refs;const next=c.stateOf(m);
 c.applyState(m,old);assert.deepEqual(copy(m.images),[]);c.applyState(m,next);assert.deepEqual(copy(m.images),refs);
});
test('full backup contains references only, with live/trash/history retained and no image bytes',async()=>{
 const c=setup(),r=c.imageRecords({memos:[{images:[refs[0]]}],trash:[{body:{images:[refs[1]]}}]},[{body:JSON.stringify({images:[{id:'historical',name:'old'}]})}],true,[]);
 const ids=c.memoImageIds(r);assert.deepEqual([...ids],['image-a','image-b','historical']);
 const B=c.BAK,data={app:'Tebikae',version:c.VERSION,memos:r};
 const pack=await B.pack('Tebikae',c.VERSION,data,[],{},[]);
 const input=await B.read(pack.blob,'Tebikae',[],c.VERSION);
 assert.deepEqual(copy(input.data),copy(data));assert.equal(input.assets.size,0);
 const plan=await B.assetPlan('Tebikae',ids,input.assets,id=>id==='image-a'?other:undefined,[]);
 assert.notEqual(plan.map.get('image-a'),'image-a');assert.equal(plan.add.size,0);
 assert.deepEqual(copy(c.remapMemoImages(r[0],plan.map).images),[{id:plan.map.get('image-a'),name:'a.png'}]);
});
test('state and image bytes use a single state CAS transaction with non-overwriting insert',async()=>{
 let stored=new Map([['state','old']]);const state=JSON.stringify({trash:[],retired:[],meta:{uid:'fixture'}});
 const BAK={write:async(db,stores,fn)=>{
   assert.deepEqual([...stores],['kv']);const staged=new Map(stored);let request,aborted=false;
   const tx={abort:()=>aborted=true,objectStore:()=>({get:key=>(request={result:staged.get(key)}),add:(value,key)=>{if(staged.has(key))throw Error('collision');staged.set(key,value)},put:(value,key)=>staged.set(key,value)})};
   fn(tx);request.onsuccess();if(aborted)throw Error('CAS');stored=staged;
 }};
 const c=vm.createContext({BackupV1:{id:x=>x},BAK,IDB:{db:{},get:k=>stored.get(k)},persistTail:Promise.resolve(),persistedState:'old',savingCount:0});
 vm.runInContext(slice('function memoImageKey(id){','function savedHere(){'),c);
 await c.persistSnapshot(state,new Map([['image-a',blob]]));assert.equal(stored.get('state'),state);assert.equal(stored.get('memo-image:image-a'),blob);
 await assert.rejects(c.persistSnapshot(state+' ',new Map([['image-a',other]])),/collision/);
 assert.equal(stored.get('state'),state);assert.equal(stored.get('memo-image:image-a'),blob);
 stored.set('state','changed in another tab');await assert.rejects(c.persistSnapshot(state,new Map([['image-b',blob]])),/CAS/);
 assert.equal(stored.has('memo-image:image-b'),false);
});
test('adding an image publishes refs only after successful atomic commit; owner change or write failure leaves memo untouched',async()=>{
 const m={id:'memo',images:[]},M={memos:{memo:{base:0,dirty:false,seq:0}}};let fail=false,ownerOK=true,writes=0,rendered=0,toasts=[];
 const c=setup({cur:()=>m,M,IDB:{db:{}},addingMemoImages:false,imageOwner:()=>({owner:'fixture'}),ownerLocked:()=>false,sameImageOwner:()=>ownerOK,getMemoImage:async()=>undefined,
  toast:x=>toasts.push(x),snapNow(){},render(){rendered++},
  protect:async fn=>fn({memos:[{id:m.id,images:m.images.slice()}],meta:copy(M)},'before'),
  commitProtected:async(snap,before,publish,assets)=>{assert.equal(assets.size,1);assert.ok(assets.get(snap.memos[0].images.at(-1).id)===blob);if(fail)throw Error('disk full');writes++;publish()}
 });
 vm.runInContext(slice('async function addMemoImages(files){',"$('memoImageIn').addEventListener"),c);
 fail=true;await c.addMemoImages([Object.assign(blob,{name:'a.png'})]);assert.equal(m.images.length,0);assert.equal(rendered,0);assert.match(toasts.at(-1),/disk full/);
 fail=false;ownerOK=false;await c.addMemoImages([Object.assign(blob,{name:'a.png'})]);assert.equal(m.images.length,0);assert.equal(writes,0);
 ownerOK=true;await c.addMemoImages([Object.assign(blob,{name:'a.png'})]);assert.equal(m.images.length,1);assert.equal(m.images[0].name,'a.png');assert.equal(writes,1);assert.equal(M.memos.memo.dirty,true);assert.equal(rendered,1);
});
test('missing local image renders a reference placeholder and available image renders its object URL',async()=>{
 const m={id:'memo',images:refs};
 function el(tag,cls,text){return {tag,cls,text,dataset:{},children:[],isConnected:true,setAttribute(){},append(...xs){this.children.push(...xs)},replaceChildren(...xs){this.children=xs}}}
 const area=el('section'),urls=new Map(),revoked=[];
 let stored=new Map([['image-a',blob]]);
 const c=setup({imageRenderKey:null,imageURLs:urls,memoImageArea:area,cur:()=>m,ownerLocked:()=>false,imageOwner:()=>({}),sameImageOwner:()=>true,closeContentMenu(){},el,getMemoImage:async id=>stored.get(id),URL:{createObjectURL:()=> 'blob:test',revokeObjectURL:url=>revoked.push(url)}});
 vm.runInContext(slice('function clearMemoImageURLs(){','function changeMemoImages('),c);
 c.renderMemoImages(m);await new Promise(resolve=>setImmediate(resolve));assert.equal(area.hidden,false);assert.equal(area.children[0].children[0].src,'blob:test');assert.match(area.children[1].children[0].text,/この端末には画像がありません/);
 c.renderMemoImages(null,true);assert.equal(area.hidden,true);assert.deepEqual(revoked,['blob:test']);
});

test('direct missing-image restore stores original bytes under the existing reference only, never overwrites or updates memo metadata',async()=>{
 const m={id:'memo',images:copy(refs)},owner={owner:'fixture'},target={memo:m,ref:m.images[0],owner};
 let current=m,ownerOK=true,stored=new Map(),rendered=0,writes=0,toasts=[],fail=false;
 const before=JSON.stringify(m);
 const c=setup({document:{body:{inert:false}},cur:()=>current,memoImages:m=>m.images,sameImageOwner:()=>ownerOK,IDB:{db:{}},protectionBusy:false,inflight:0,remoteWorking:0,persistTail:Promise.resolve(),
  stateStr:()=>JSON.stringify(m),getMemoImage:async id=>stored.get(id),
  persistSnapshot:async(state,assets)=>{assert.equal(state,before);assert.equal(assets.size,1);const [id,b]=[...assets][0];assert.equal(id,'image-a');assert.equal(b,blob);if(fail)throw Error('disk full');writes++;stored.set(id,b)},
  renderMemoImages:()=>rendered++,toast:x=>toasts.push(x)});
 vm.runInContext(slice('async function restoreMemoImage(target,file){',"$('memoImageRestoreIn').addEventListener"),c);
 await c.restoreMemoImage(target,blob);assert.equal(writes,1);assert.equal(rendered,1);assert.equal(stored.get('image-a'),blob);assert.equal(JSON.stringify(m),before);
 await c.restoreMemoImage(target,other);assert.equal(writes,1);assert.equal(stored.get('image-a'),blob);assert.match(toasts.at(-1),/すでに画像/);
 stored.clear();ownerOK=false;await c.restoreMemoImage(target,blob);assert.equal(writes,1);ownerOK=true;
 current={id:'other'};await c.restoreMemoImage(target,blob);assert.equal(writes,1);current=m;
 fail=true;await c.restoreMemoImage(target,blob);assert.equal(writes,1);assert.match(toasts.at(-1),/disk full/);
 assert.equal(JSON.stringify(m),before);
});
