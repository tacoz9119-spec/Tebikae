"""Isolated browser tests, including failure injection. No production Firebase or user data."""
import os, sys, json, io, zipfile, re, http.server, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=socketserver.TCPServer(('127.0.0.1',0),lambda *a,**k:Quiet(*a,directory=str(ROOT),**k))
threading.Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_address[1]}'
src=(ROOT/'index.html').read_text()
i=src.index('var BAK=BackupV1'); pos=src.rfind('})();',src.rfind('<script',0,i),src.index('</script>',i))
hook="""
window.T={
 openTrash:()=>openDeleted(),
  ready:()=>IDB.db&&S.mode==='ready'&&Store.authKnown,
  state:()=>JSON.parse(stateStr()),
  seed:async(id,title)=>{var m=newMemo(title,'');m.id=id;m.body='本文 '+title;S.memos.set(id,m);M.memos[id]={base:0,dirty:true,seq:1};await persistSnapshot(stateStr());return id;},
  history:async id=>await verOf(id),
  pin:async(id,name)=>await verSave(S.memos.get(id),'fixed',true,name),
  auto:async id=>await verSave(S.memos.get(id),'auto',true),
  edit:async(id,body,archived)=>{var m=S.memos.get(id);m.body=body;m.archived=!!archived;await persistSnapshot(stateStr());},
  move:async(id,remote)=>await moveToTrash(S.memos.get(id),!!remote),
  restore:restoreTrash, purge:purgeTrash,
  restoreVer:async(id,k)=>restoreVersion(id,(await verOf(id)).find(x=>x.k===k)),
  updateMeta:async(id,meta)=>{M.memos[id]=meta;await persistSnapshot(stateStr());},
  failSave:async(id,kind)=>{let orig=kind==='history'?vtx:persistSnapshot;
     let n=0;if(kind==='history')vtx=function(rw,fn){if(rw==='readwrite')return Promise.reject(Error('injected history error'));return orig(rw,fn)};
     else persistSnapshot=function(str){if(++n===2)return Promise.reject(Error('injected state error'));return orig(str)};
     try{await moveToTrash(S.memos.get(id),false);return false}catch(e){return true}
     finally{if(kind==='history')vtx=orig;else persistSnapshot=orig;}},
  retention:async id=>{
    let now=Date.now();
    for(let k=0;k<12;k++)await vtx('readwrite',st=>st.add({doc:id,at:now-k*3600000*24*4,why:'auto',title:'fixture',body:JSON.stringify(serialize(S.memos.get(id))),h:'h'+k}));
    await vtx('readwrite',st=>st.add({doc:id,at:now-365*86400000,why:'fixed',fixed:true,name:'old pin',title:'fixture',body:JSON.stringify(serialize(S.memos.get(id))),h:'fixed'}));
    await verPrune(id);return verOf(id);
  },
  age:async(key,days)=>{S.trash.find(t=>t.key===key).deletedAt=Date.now()-days*86400000;await persistSnapshot(stateStr());},
  expiry:async key=>mayExpire(S.trash.find(t=>t.key===key),await cleanupNow()),
  cleanup:()=>verCleanup(),
  cleanupUnavailable:async()=>{const original=window.fetch;window.fetch=(url,opt)=>opt?.method==='HEAD'?Promise.reject(Error('test clock offline')):original(url,opt);try{await verCleanup()}finally{window.fetch=original}},
  export:()=>exportBackup(document.createElement('p')),
  import:async data=>{var f=typeof data==='string'?new File([data],'test.json'):new File([Uint8Array.from(data)],'test.zip',{type:'application/zip'});var e=document.getElementById('fileIn'),dt=new DataTransfer();dt.items.add(f);e.files=dt.files;e.dispatchEvent(new Event('change'));},
  conditional:async conflict=>{
    let oldFetch=window.fetch,oldUser=Store.user,oldBase=Store.base,oldProject=Store.projectId,old=M.deleted['test-conditional'];
    let user={uid:'fixture-user',getIdToken:async()=>'fake-test-token'},calls=[],token={base:10,gen:'fixture'};
    Store.user=user;Store.base='users/fixture-user/tebikae';Store.projectId='fixture-project';M.deleted['test-conditional']=token;
    window.fetch=async (url,opt)=>{calls.push({url,method:opt.method});if(opt.method==='GET')return new Response(JSON.stringify({fields:{rev:{integerValue:conflict==='rev'?'11':'10'}},updateTime:'2026-12-26T00:00:00.123456Z'}),{status:200});return new Response(JSON.stringify(conflict==='time'?{error:{status:'FAILED_PRECONDITION'}}:{}),{status:conflict==='time'?400:200});};
    try{return {result:await conditionalDelete('test-conditional',token,user,Store.base),calls}}
    finally{window.fetch=oldFetch;Store.user=oldUser;Store.base=oldBase;Store.projectId=oldProject;if(old)M.deleted['test-conditional']=old;else delete M.deleted['test-conditional'];}
  }
}
"""
instrumented=src[:pos]+hook+src[pos:]
with sync_playwright() as p:
    browser=getattr(p,os.environ.get('TEST_BROWSER','chromium')).launch(headless=True)
    def fresh(legacy=False):
        c=browser.new_context(service_workers='block',accept_downloads=True)
        c.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base+'/') and not re.search(r'firebase(?:-config)?\.js',r.request.url) else r.abort())
        page=c.new_page();errors=[];dialogs=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
        page.route(base+'/index.html',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=instrumented))
        if legacy:
            page.route(base+'/legacy',lambda r:r.fulfill(status=200,content_type='text/html',body='<p>fixture</p>'))
            page.goto(base+'/legacy')
            page.evaluate("""async()=>{
              let db=await new Promise((res,rej)=>{let r=indexedDB.open('tebikae-history',1);r.onupgradeneeded=()=>{let s=r.result.createObjectStore('snaps',{keyPath:'k',autoIncrement:true});s.createIndex('doc','doc')};r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error)});
              await new Promise((res,rej)=>{let t=db.transaction('snaps','readwrite');t.objectStore('snaps').add({doc:'legacy',at:1,title:'old',body:JSON.stringify({title:'old',body:'legacy text',items:[]}),why:'auto'});t.oncomplete=res;t.onerror=rej});db.close();
            }""")
        page.goto(base+'/index.html',wait_until='domcontentloaded');page.wait_for_function('T.ready()',timeout=20000)
        assert not errors,errors
        return c,page,errors,dialogs
    def js(page,expr,arg=None):return page.evaluate(expr,arg)
    def state(page):return js(page,'T.state()')
    def export(page):
        with page.expect_download(timeout=20000) as d:page.evaluate('T.export()')
        return Path(d.value.path()).read_bytes()
    c,a,errors,dialogs=fresh(legacy=True)
    assert len(js(a,"T.history('legacy')"))==1
    js(a,"T.seed('memo-a','test')")
    js(a,"T.pin('memo-a','初稿完成')")
    js(a,"T.edit('memo-a','直前の編集',true)")
    row=js(a,"T.move('memo-a',false)")
    assert not any(x['id']=='memo-a' for x in state(a)['memos'])
    assert row['body']['body']=='直前の編集' and row['body']['archived']
    # Actual trash rendering is independent of historic storage format.
    js(a,'T.openTrash()')
    trash_ui=a.locator('.sheet.writing-history-panel')
    trash_ui.wait_for(state='visible')
    assert trash_ui.get_by_role('heading',name='ゴミ箱',exact=True).is_visible()
    x=trash_ui.get_by_role('button',name='閉じる',exact=True)
    assert x.locator('svg').count()==1 and x.evaluate("e=>getComputedStyle(e).borderTopWidth")=='0px'
    assert trash_ui.evaluate("e=>e.spellcheck") is False
    assert '旧方式' not in trash_ui.inner_text()
    assert trash_ui.locator('section h3').count()==1
    acts=trash_ui.locator('.history-v2-actions')
    restore=acts.get_by_role('button',name='復元',exact=True); delete=acts.get_by_role('button',name='完全削除',exact=True)
    assert restore.is_visible() and delete.is_visible()
    assert abs(restore.bounding_box()['y']-delete.bounding_box()['y'])<=1
    assert delete.evaluate("e=>getComputedStyle(e).color")!=restore.evaluate("e=>getComputedStyle(e).color")
    x.click();trash_ui.wait_for(state='hidden')

    assert any(x.get('fixed') and x['name']=='初稿完成' for x in js(a,"T.history('memo-a')"))
    a.reload(wait_until='domcontentloaded');a.wait_for_function('T.ready()',timeout=20000)
    assert state(a)['trash'][0]['key']==row['key']
    js(a,"k=>T.restore(k)",row['key'])
    assert any(x['id']=='memo-a' and x['body']=='直前の編集' and x['archived'] for x in state(a)['memos'])
    assert not state(a)['trash']
    before=state(a)
    for kind in ['history','state']:
        # change body so history saving is actually required
        js(a,"k=>T.edit('memo-a','故障検証 '+k,true)",kind)
        assert js(a,"k=>T.failSave('memo-a',k)",kind),kind
        assert any(x['id']=='memo-a' for x in state(a)['memos']) and not state(a)['trash']
    js(a,"T.seed('retain','retention')")
    rows=js(a,"T.retention('retain')")
    assert any(x.get('fixed') and x['name']=='old pin' for x in rows) and 5<=len([x for x in rows if not x.get('fixed')])<=9,rows
    # restored previous version preserves current before undo
    pin=next(x for x in js(a,"T.history('memo-a')") if x.get('fixed'))
    js(a,"k=>T.restoreVer('memo-a',k)",pin['k'])
    assert next(x for x in state(a)['memos'] if x['id']=='memo-a')['body']=='本文 test'
    # Simulate a dirty local document plus a remote delete. Both conflict copy and complete trash survive.
    js(a,"T.seed('remote','remote')")
    js(a,"T.updateMeta('remote',{base:10,dirty:true,seq:2})")
    remote=js(a,"T.move('remote',true)")
    assert any('削除競合' in x['title'] for x in state(a)['memos'])
    assert any(x['key']==remote['key'] and x['body']['body']=='本文 remote' for x in state(a)['trash'])
    js(a,"k=>T.restore(k)",remote['key'])
    assert not any(x['id']=='remote' for x in state(a)['memos']) and any(x['title']=='remote' for x in state(a)['memos'])
    # Explicit purge and automatic expiry based on deletion time, not history time.
    js(a,"T.seed('expire','expire')");js(a,"T.pin('expire','pin')")
    row=js(a,"T.move('expire',false)")
    assert not js(a,'k=>T.expiry(k)',row['key'])
    js(a,'k=>T.age(k,31)',row['key']);assert js(a,'k=>T.expiry(k)',row['key'])
    js(a,'T.cleanupUnavailable()');assert any(t['key']==row['key'] for t in state(a)['trash'])
    js(a,'T.cleanup()')
    assert not any(t['key']==row['key'] for t in state(a)['trash'])
    assert not js(a,"T.history('expire')")
    for mode,expected,n in [('rev','conflict',1),('time','conflict',2),('ok','deleted',2)]:
        r=js(a,'m=>T.conditional(m)',mode);assert r['result']==expected and len(r['calls'])==n,r
        if n==2:assert 'currentDocument.updateTime=2026-12-26T00%3A00%3A00.123456Z' in r['calls'][1]['url']
    js(a,"T.seed('backup-trash','archive')")
    js(a,"T.pin('backup-trash','保存版')")
    row=js(a,"T.move('backup-trash',false)")
    raw=export(a)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        data=json.loads(z.read('data.json'));hist=json.loads(z.read('history.json'))
        assert any(t['key']==row['key'] for t in data['trash'])
        assert any(h.get('fixed') and h['name']=='保存版' for h in hist)
    b,other,e2,d2=fresh()
    other.evaluate('x=>T.import(x)',list(raw));other.wait_for_function("T.state().trash.length===1",timeout=10000)
    imported=state(other)['trash'][0]
    assert imported['body']['title']=='archive'
    assert any(x.get('fixed') and x['name']=='保存版' for x in js(other,'id=>T.history(id)',imported['doc']))
    other.evaluate('x=>T.import(x)',list(raw));other.wait_for_timeout(1000)
    assert len(state(other)['trash'])==1,(state(other),d2)
    # Two same-origin tabs: stale tab's CAS must not overwrite a newer save.
    js(a,"T.seed('lease','concurrent')")
    stale=c.new_page();stale.route(base+'/index.html',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=instrumented))
    stale.goto(base+'/index.html',wait_until='domcontentloaded');stale.wait_for_function('T.ready()',timeout=20000)
    js(a,"T.edit('lease','newer edit',false)")
    rejected=js(stale,"async()=>{try{await T.move('lease',false);return false}catch(e){return true}}")
    assert rejected and any(x['id']=='lease' and x['body']=='newer edit' for x in state(a)['memos'])
    stale.close()
    assert not errors and not e2,(errors,e2)
    print('PASS legacy migration, retention/pin, history/state failure, trash/reload/restore, remote conflict, expiry/purge, conditional delete, ZIP+dedup',flush=True)
    b.close();c.close()
    # A real multi-item trash list at desktop and phone widths, with row-local actions.
    c,page,errors,dialogs=fresh()
    names=['一番目の原稿','二番目の原稿','三番目の原稿：'+('長い題名の確認' * 12)]
    ids=['trash-a','trash-b','trash-c']
    for ident,name in zip(ids,names):
        js(page,'x=>T.seed(x[0],x[1])',[ident,name])
        js(page,'id=>T.move(id,false)',ident)
    trashdata=lambda:state(page)['trash']
    assert {r['doc'] for r in trashdata()}==set(ids)
    for width,height in [(1280,900),(390,844)]:
        page.set_viewport_size({'width':width,'height':height})
        js(page,'T.openTrash()')
        dialog=page.locator('.sheet.writing-history-panel')
        dialog.wait_for(state='visible')
        rows=dialog.locator('.trash-row')
        assert rows.count()==3
        assert dialog.get_by_role('heading',name='ゴミ箱',exact=True).evaluate("e=>e.spellcheck===false&&!e.isContentEditable")
        geometries=[]
        for row in rows.all():
            info=row.locator('.trash-info');actions=row.locator('.history-v2-actions');h3=info.locator('h3')
            assert h3.evaluate("e=>[getComputedStyle(e).borderBottomWidth,e.spellcheck]")==['0px',False]
            assert row.evaluate("r=>r.scrollWidth<=r.clientWidth+1")
            assert actions.get_by_role('button',name='復元',exact=True).get_attribute('aria-describedby')==h3.get_attribute('id')
            assert actions.get_by_role('button',name='完全削除',exact=True).get_attribute('aria-describedby')==h3.get_attribute('id')
            rb,ib,ab=row.bounding_box(),info.bounding_box(),actions.bounding_box()
            assert ab['x']>=rb['x']-1 and ab['x']+ab['width']<=rb['x']+rb['width']+1
            if width>560:
                assert ab['x']>=ib['x']+ib['width']-1 and abs((ab['y']+ab['height']/2)-(ib['y']+ib['height']/2))<=2
            else:
                assert ab['y']>=ib['y']+ib['height']-1 and ab['y']+ab['height']<=rb['y']+rb['height']+1
            geometries.append(rb)
        assert all(y['y']>=x['y']+x['height']-1 for x,y in zip(geometries,geometries[1:]))
        dialog.get_by_role('button',name='閉じる',exact=True).click()
        dialog.wait_for(state='hidden')
    page.set_viewport_size({'width':1280,'height':900})
    js(page,'T.openTrash()');dialog.wait_for(state='visible')
    def item(name):return dialog.locator('.trash-row').filter(has=page.get_by_role('heading',name=name,exact=True))
    item(names[1]).get_by_role('button',name='復元',exact=True).click()
    page.wait_for_function("T.state().trash.length===2")
    assert {r['doc'] for r in trashdata()}=={ids[0],ids[2]}
    if not dialog.is_visible():js(page,'T.openTrash()')
    dialog.wait_for(state='visible')
    item(names[2]).get_by_role('button',name='完全削除',exact=True).click()
    page.wait_for_function("T.state().trash.length===1")
    assert {r['doc'] for r in trashdata()}=={ids[0]}
    assert any('「'+names[2]+'」を完全削除しますか？' in d for d in dialogs),dialogs
    assert not errors,errors
    print('PASS: multi-row trash geometry, mobile stacking, named confirmation and exact restore/purge target',flush=True)
    c.close();browser.close()

