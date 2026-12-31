/* オフラインでも起動できるように、アプリのファイルを端末に保存しておく。
   起動時はオンラインなら最新版を取得し、取得できないときだけ端末の保存済み画面を使う。
   ファイルを更新したら、下の CACHE の番号を1つ増やすと、確実に入れ替わる。
   同じアドレス（github.io）のほかのアプリ（Kousei・Hongaki・Bunpitu）の保存分を消さないよう、名前が「tebikae-」で始まるものだけを扱う。 */
const CACHE='tebikae-v100';
const FONTS='tebikae-fonts';
const FILES=['./','index.html','firebase-config.js','firebase.js','manifest.webmanifest','icon-180.png','icon-192.png','icon-512.png','favicon-16.png','favicon-32.png','favicon-48.png'];
self.addEventListener('install',e=>{ e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES.map(f=>new Request(f,{cache:"reload"})))).then(()=>self.skipWaiting())); });
self.addEventListener('activate',e=>{ e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('tebikae-')&&k!==CACHE&&k!==FONTS).map(k=>caches.delete(k)))).then(()=>self.clients.claim())); });
/* ほかのアプリの更新で保存分が消えていた場合に、起動時に取り直す */
self.addEventListener('message',e=>{
  if(e.data!=='ensure') return;
  e.waitUntil(caches.open(CACHE).then(c=>Promise.all(FILES.map(f=>c.match(f,{ignoreSearch:true}).then(h=>h||c.add(f).catch(()=>null))))));
});
self.addEventListener('fetch',e=>{
  const req=e.request; if(req.method!=='GET') return;
  const url=new URL(req.url);
  if(url.hostname==='fonts.googleapis.com'||url.hostname==='fonts.gstatic.com'){
    e.respondWith(caches.open(FONTS).then(async c=>{
      const hit=await c.match(req);
      const net=fetch(req).then(res=>{ if(res&&(res.ok||res.type==='opaque')) c.put(req,res.clone()); return res; }).catch(()=>null);
      if(hit){ e.waitUntil(net); return hit; }
      const res=await net; return res||new Response('',{status:504});
    }));
    return;
  }
  if(url.origin!==self.location.origin) return;
  // An older active worker must not make a cached HTML document win over a successful online request.
  // Cache only the app shell; IndexedDB, user content and synchronization are untouched.
  if(req.mode==='navigate'){
    e.respondWith(caches.open(CACHE).then(async c=>{
      let res=null;
      try{res=await fetch(req,{cache:'no-store'});}catch(e){}
      if(res&&res.ok&&res.type==='basic'){
        try{await c.put('index.html',res.clone());}catch(e){}
        return res;
      }
      const hit=await c.match('index.html',{ignoreSearch:true});
      return hit||res||new Response('オフラインのため開けません',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8'}});
    }));
    return;
  }
  e.respondWith(caches.open(CACHE).then(async c=>{
    const key=req;
    const hit=await c.match(key,{ignoreSearch:true});
    const net=fetch(req).then(res=>{ if(res&&res.ok&&res.type==='basic') c.put(key,res.clone()); return res; }).catch(()=>null);
    if(hit){ e.waitUntil(net); return hit; }
    const res=await net; return res||new Response('オフラインのため開けません',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8'}});
  }));
});
