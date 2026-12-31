"""Test the actual application with isolated browser storage and mock REST.
No real Firebase, sign-in, or user data. Uses the same hook technique as history tests."""
import os, json, re, http.server, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=socketserver.TCPServer(('127.0.0.1',0),lambda *a,**k:Quiet(*a,directory=str(ROOT),**k))
threading.Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_address[1]}'
src=(ROOT/'index.html').read_text()
# Read the canonical app version; do not hard-code a release number in this regression.
version_matches=re.findall(r"\b(?:VERSION|BAK_VER)\s*=\s*['\"](\d+\.\d+\.\d+)['\"]",src)
assert len(version_matches)==1,version_matches
version_label='Version '+version_matches[0]
i=src.index('var BAK=BackupV1');pos=src.rfind('})();',src.rfind('<script',0,i),src.index('</script>',i))
assert pos>i
hook=r"""
var fixtureCloud={},fixtureTick=0,fixtureCalls=[],fixtureRace=null,fixtureLost=false,fixtureAuthChange=false,fixtureListener=null,fixturePause=null,listenCount=0;
const fixtureURL='https://firestore.googleapis.com/v1/projects/fixture/databases/(default)/documents/users/fixture-user/tebikae/';
const fcClone=x=>JSON.parse(JSON.stringify(x));
const fcResponse=(x,status=200)=>new Response(JSON.stringify(x),{status});
const fcWire=r=>({updateTime:r.time,fields:{j:{stringValue:JSON.stringify(r.doc)},rev:{integerValue:String(r.doc.rev)},dev:{stringValue:r.doc.dev||''},t:{integerValue:'1'}}});
function fcSet(id,doc){fixtureCloud[id]={doc:fcClone(doc),time:new Date(1800000000000+(++fixtureTick)*1000).toISOString()};}
function fcStart(rows){
  Store.generation++;Store.mode='db';Store.ready=true;Store.configured=true;Store.authKnown=true;Store.auth=null;Store.user={uid:'fixture-user',email:'fixture@example.invalid',getIdToken:async()=>'fixture-token'};
  Store.projectId='fixture';Store.base='users/fixture-user/tebikae';Store.suspending=false;M.uid='fixture-user';
  fixtureCloud=rows?fcClone(rows):{};fixtureTick=Object.keys(fixtureCloud).length+100;fixtureCalls=[];lastError=null;syncErrors={};
  // Avoid nondeterministic automatic cloud jobs; actual run() is invoked below.
  queue=function(key,fn){jobs[key]=fn;paintStatus()};
  Store.db={collection:p=>({onSnapshot:(next,err)=>{if(p!==Store.base)throw Error('wrong collection');fixtureListener=next;listenCount++;return ()=>{fixtureListener=null}}})};
  window.fetch=async function(url,opt){
    if(!url.startsWith(fixtureURL)||opt.headers.Authorization!=='Bearer fixture-token')throw Error('non-fixture network attempt');
    var u=new URL(url),id=decodeURIComponent(u.pathname.split('/').pop()),method=opt.method,r=fixtureCloud[id];
    fixtureCalls.push({id,method,condition:u.search,body:opt.body||null});
    if(method==='GET'){if(fixtureAuthChange){fixtureAuthChange=false;Store.generation++}return r?fcResponse(fcWire(r)):fcResponse({},404)}
    if(method!=='PATCH')throw Error('unexpected method');
    if(fixtureRace){fcSet(id,fixtureRace);fixtureRace=null;r=fixtureCloud[id]}
    if(r?u.searchParams.get('currentDocument.updateTime')!==r.time:u.searchParams.get('currentDocument.exists')!=='false')return fcResponse({error:{status:'FAILED_PRECONDITION'}},400);
    var d=JSON.parse(JSON.parse(opt.body).fields.j.stringValue);fcSet(id,d);
    if(fixtureLost){fixtureLost=false;throw Error('lost reply after commit')}
    return fcResponse(fcWire(fixtureCloud[id]));
  };
  updateOwnerLock();return ensureLocal();
}
let copyFixture=null,copyReceived=null;
window.T={
 outlineCopyFixture:()=>{
  const old={cur:S.cur,view:S.view,clip:Object.getOwnPropertyDescriptor(navigator,'clipboard')},m=newMemo('範囲選択の検証','');
  const parent=mkNode('親の項目を選択'),child=mkNode('子の項目を選択'),last=mkNode('最後の項目を選択'),hidden=mkNode('非表示の子'),archived=mkNode('アーカイブ');
  parent.ch=[child];last.ch=[hidden];last.c=true;archived.a=true;m.root.ch=[parent,last,archived];
  copyFixture={old,m};copyReceived=null;
  Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async t=>{copyReceived=t}}});
  S.memos.set(m.id,m);S.cur=m.id;S.view='memo';render();return {ids:[parent.id,child.id,last.id],data:JSON.stringify(itemsOf(m))};
 },
 outlineSelection:()=>({ids:outlineCopyIds(),text:outlineCopyText(),received:copyReceived,data:JSON.stringify(itemsOf(copyFixture.m))}),
 outlineCopyFinish:()=>{const {old,m}=copyFixture;endOutlineCopy();S.memos.delete(m.id);H.delete(m.id);S.cur=old.cur;S.view=old.view;if(old.clip)Object.defineProperty(navigator,'clipboard',old.clip);else delete navigator.clipboard;copyFixture=null;render()},

 detailFixture:(n,err)=>{const p=pendingSyncCount,e=lastError;try{pendingSyncCount=()=>n;lastError=err?Error("fixture"):null;paintStatus();return Object.fromEntries(["pending","receive"].map(k=>[k,getComputedStyle(document.getElementById("sync-"+k).parentElement).display!=="none"]))}finally{pendingSyncCount=p;lastError=e;paintStatus()}},
 ready:()=>IDB.db&&S.mode==='ready'&&Store.authKnown,
 start:fcStart,
 status:()=>statusInfo().text,last:()=>lastSyncConfirmed(),unsent:()=>pendingSyncCount(),listenCount:()=>listenCount,
 manual:()=>syncNow(),openSettings:()=>openSettings(),closeSettings:()=>closeSheet(),reloadStamp:()=>{lastSyncRecord=null;return lastSyncConfirmed()},
 offline:state=>Object.defineProperty(navigator,"onLine",{configurable:true,value:!state}),state:()=>JSON.parse(stateStr()),durable:async()=>JSON.parse(await IDB.get('state')),cloud:()=>fcClone(fixtureCloud),calls:()=>fcClone(fixtureCalls),
 menuDividerFixture:()=>{
  const previous=S.cur,m=newMemo('罫線の検証',''),ref={id:'menu-line-fixture',name:'fixture.png'};m.images=[ref];S.memos.set(m.id,m);S.cur=m.id;
  const inspect=()=>Array.from(sheet.querySelectorAll(':scope > .lst'),g=>{const c=getComputedStyle(g);return {top:c.borderTopWidth,bottom:c.borderBottomWidth,rows:Array.from(g.children,e=>[getComputedStyle(e).borderTopWidth,getComputedStyle(e).borderBottomWidth])}});
  try{
    openMemoImage(ref.id);const missing=inspect();closeSheet();
    imageURLs.set(ref.id,'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jMZsAAAAASUVORK5CYII=');
    openMemoImage(ref.id);const present=inspect();closeSheet();imageURLs.delete(ref.id);
    $('bMenu').click();const more=inspect();
    return {missing,present,more};
  }finally{closeSheet();imageURLs.delete(ref.id);S.memos.delete(m.id);S.cur=previous}
 },
 seed:async(id,body)=>{var m=newMemo('fixture','');m.id=id;m.body=body;S.memos.set(id,m);markDirty(id);await ensureLocal();},
 edit:(id,body)=>{var m=S.memos.get(id);m.body=body;touch(m);},
 save:ensureLocal,
 run:async(id)=>{var key=id==='_meta'?'cats':'m:'+id;jobs[key]=id==='_meta'?pushCats:()=>pushMemo(id);await run(key);},
 remote:(id,doc)=>fcSet(id,doc),
 race:doc=>{fixtureRace=doc},lost:()=>{fixtureLost=true},authChange:()=>{fixtureAuthChange=true},
 failLocal:async(id)=>{var orig=persistSnapshot;persistSnapshot=()=>Promise.reject(Error('injected IDB error'));try{await T.run(id)}finally{persistSnapshot=orig}},
 pause:()=>{var orig=BAK.write,release;var gate=new Promise(r=>release=r);fixturePause={release,orig};BAK.write=async function(db,stores,fn){if(db===IDB.db)await gate;return orig(db,stores,fn)};persistLocalNow();},
 release:async()=>{var p=fixturePause;BAK.write=p.orig;p.release();fixturePause=null;await persistTail;},
 cats:async(name)=>{S.cats=[{id:'cat1',name:name}];saveMeta();await ensureLocal();},
 chooseLocal:async()=>{await resolveCategoryConflict(true);},
 subscribe:()=>{Store.ready=false;subscribe()},
 emit:async(cache,pending)=>{var docs=Object.entries(fixtureCloud).map(([id,r])=>({id,pending:false,data:()=>fcClone(r.doc)}));fixtureListener({fromCache:cache,pending:pending,docs,docChanges:()=>docs.map(d=>({type:'modified',doc:d}))});await remoteTail;},
 ownerView:()=>({locked:ownerLocked(),main:getComputedStyle($('main')).display,inert:$('main').inert,notice:!$('ownerLock').hidden,message:$('ownerMessage').textContent,login:!$('ownerLogin').hidden&&getComputedStyle($('ownerLogin')).display!=='none'}),
 authChecking:()=>{Store.authKnown=false;Store.user=null;updateOwnerLock();return T.ownerView()},
 ownerMismatch:()=>{Store.authKnown=true;Store.user={uid:'other-fixture'};updateOwnerLock();return T.ownerView()},
 lock:()=>{Store.onUser(null);return {locked:ownerLocked(),main:getComputedStyle($('main')).display,notice:!$('ownerLock').hidden}},
};
"""
instrumented=src[:pos]+hook+src[pos:]
with sync_playwright() as p:
    browser=getattr(p,os.environ.get('TEST_BROWSER','chromium')).launch(headless=True)
    c=browser.new_context(service_workers='block',accept_downloads=True)
    c.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base+'/') and not re.search(r'firebase(?:-config)?\.js',r.request.url) else r.abort())
    page=c.new_page(); errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('dialog',lambda d:d.accept())
    page.route(base+'/index.html',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=instrumented))
    def load():
        page.goto(base+'/index.html',wait_until='domcontentloaded')
        page.wait_for_function('window.T && T.ready()',timeout=20000)
    def ev(expr,arg=None):return page.evaluate(expr,arg)
    def state():return ev('T.state()')
    def cloud():return ev('T.cloud()')
    def memo(id):return next(m for m in state()['memos'] if m['id']==id)
    load();assert ev('T.start(null)')
    ev("T.seed('memo','first')");ev("T.run('memo')")
    assert cloud()['memo']['doc']['body']=='first'
    assert state()['meta']['memos']['memo']['dirty'] is False
    assert ev('T.calls()')[-1]['condition']=='?currentDocument.exists=false'
    assert ev('T.durable()')['meta']['memos']['memo']['fp']

    # Open production image/overflow menus on a temporary in-memory fixture.
    lines=ev('T.menuDividerFixture()')
    assert [x['top'] for x in lines['missing']]==['0px','1px'],lines
    assert [x['top'] for x in lines['present']]==['0px'],lines
    assert [x['top'] for x in lines['more']]==['0px','1px','1px'],lines
    assert all(x['bottom']=='0px' and all(r==['0px','0px'] for r in x['rows']) for groups in lines.values() for x in groups),lines

    # Timestamp is the full confirmation, not the legacy per-record timestamp.
    stamp=ev('T.last()');assert stamp>0 and ev('T.reloadStamp()')==stamp
    # Actual toolbar and nested menu, using the production click path.
    # Pane boundaries match Tebikae; the toolbar keeps its original color.
    colors=ev("()=>{const r=document.documentElement,old=r.getAttribute('data-theme');try{return ['light','dark'].map(theme=>{r.setAttribute('data-theme',theme);const hair=getComputedStyle(r).getPropertyValue('--hair').trim();const pane=['#side','#listCol'].map((sel)=>{const e=document.querySelector(sel);const p=sel==='#cmts'?'::before':null;const c=getComputedStyle(e,p);return p?c.backgroundColor:c.borderRightColor});const toolbar='.tsep';return {hair,pane,toolbar:toolbar?getComputedStyle(document.querySelector(toolbar)).backgroundColor:null}})}finally{if(old===null)r.removeAttribute('data-theme');else r.setAttribute('data-theme',old)}}")
    assert colors==[{'hair': '#E1E1E1', 'pane': ['rgb(225, 225, 225)', 'rgb(225, 225, 225)'], 'toolbar': 'rgb(213, 213, 213)'}, {'hair': '#2C3335', 'pane': ['rgb(44, 51, 53)', 'rgb(44, 51, 53)'], 'toolbar': 'rgb(52, 60, 62)'}],colors
    # The quick-entry region is visually distinct, in both themes; text entry is unchanged.
    quick=ev("""()=>{const r=document.documentElement,old=r.getAttribute('data-theme'),q=document.querySelector('#qform'),i=document.querySelector('#qin');try{return ['light','dark'].map(theme=>{r.setAttribute('data-theme',theme);const c=getComputedStyle(q);return {bg:c.backgroundColor,radius:c.borderRadius,border:c.borderBottomWidth,placeholder:getComputedStyle(i,'::placeholder').color,color:getComputedStyle(i).color}})}finally{if(old===null)r.removeAttribute('data-theme');else r.setAttribute('data-theme',old)}}""")
    assert quick==[{'bg':'rgb(240, 240, 240)','radius':'5px','border':'0px','placeholder':'rgb(99, 108, 109)','color':'rgb(29, 34, 36)'},{'bg':'rgb(38, 44, 46)','radius':'5px','border':'0px','placeholder':'rgb(146, 157, 159)','color':'rgb(231, 228, 221)'}],quick
    # Direct mouse selection across real independent outline editors.
    f=ev('T.outlineCopyFixture()')
    def typography(sel):
        return page.locator(sel).first.evaluate("e=>{const c=getComputedStyle(e);return [c.fontSize,c.fontWeight,c.fontFamily]}")
    for sel,expected in [('#side .ph b',['16px','400']),('#side .ph .n',['14px','300']),('#side .si',['16px','300']),('.row .rt',['16px','300']),('#qin',['16px','300']),('#q',['14px','300']),('#mt',['18px','400']),('#mb',['16px','300']),('#outline .tx',['16px','300']),('.mdate',['14px','300'])]:
        actual=typography(sel)
        assert actual[:2]==expected and 'Writing Hiragino Sans' in actual[2],(sel,actual)
    # Use two adjacent real list row clones to verify the normal/selected styles
    # without changing any memo data, ordering, or selection state in the app.
    list_styles=ev("""()=>{const row=document.querySelector('#rows .row'),a=row.cloneNode(true),b=row.cloneNode(true),r=document.documentElement,old=r.getAttribute('data-theme');a.classList.remove('on');b.classList.add('on');row.parentElement.append(a,b);try{return ['light','dark'].map(theme=>{r.setAttribute('data-theme',theme);const properties=e=>{const c=getComputedStyle(e.querySelector('.rt'));return [c.fontSize,c.fontWeight,getComputedStyle(e,'::before').content,getComputedStyle(e).backgroundColor]};const heading=getComputedStyle(document.querySelector('#listCol .ph'));return {normal:properties(a),selected:properties(b),heading:heading.borderBottomWidth}})}finally{a.remove();b.remove();if(old===null)r.removeAttribute('data-theme');else r.setAttribute('data-theme',old)}}""")
    for st in list_styles:
        assert st['normal'][:3]==['16px','300','none'] and st['selected'][:3]==['16px','300','none'],st
        assert st['normal'][3]!=st['selected'][3] and st['heading']=='1px',st
    rhythm=ev("""()=>{const measure=(sel,parent)=>{const e=document.querySelector(sel),a=e.cloneNode(true),b=e.cloneNode(true);e.parentElement.insertBefore(a,e);e.parentElement.insertBefore(b,e);try{const x=(parent?a.querySelector(parent):a).getBoundingClientRect(),y=(parent?b.querySelector(parent):b).getBoundingClientRect();return [x.height,y.top-x.top]}finally{a.remove();b.remove()}};return [measure('#side .si:not(.archlink)'),measure('#rows .row','.rmain')] }""")
    assert all(abs(n-36)<1 for row in rhythm for n in row),rhythm
    assert ev("getComputedStyle(document.body).backgroundColor")=='rgb(248, 248, 248)'
    assert ev("getComputedStyle(document.querySelector('#top')).backgroundColor")=='rgb(248, 248, 248)'
    first=page.locator('#t-'+f['ids'][0]);last=page.locator('#t-'+f['ids'][2])
    first.scroll_into_view_if_needed()
    a=first.bounding_box();b=last.bounding_box()
    y=a['y']+a['height']/2
    page.mouse.move(a['x']+5,y);page.mouse.down();page.mouse.move(a['x']+45,y,steps=5);page.mouse.up()
    assert not page.locator('#outlineCopyBar').is_visible()
    # Start a new selection, not a native drag-and-drop of already selected text.
    ev("window.getSelection().removeAllRanges()")
    a=first.bounding_box();b=last.bounding_box();y=a['y']+a['height']/2
    page.mouse.move(a['x']+5,y);page.mouse.down();page.mouse.move(b['x']+40,b['y']+b['height']/2,steps=12);page.mouse.up()
    assert page.locator('#outlineCopyBar').is_visible(),{'errors':errors,'selection':ev('T.outlineSelection()')}
    selected=ev('T.outlineSelection()')
    expected='親の項目を選択\n\t子の項目を選択\n最後の項目を選択'
    assert selected['ids']==f['ids'] and selected['text']==expected and selected['data']==f['data'],selected
    assert page.locator('#outline .row2.copy-selected').count()==3
    page.keyboard.press('Control+c')
    page.wait_for_function('T.outlineSelection().received!==null')
    assert ev('T.outlineSelection()')['received']==expected
    page.get_by_role('button',name='選択を解除').click()
    assert not page.locator('#outlineCopyBar').is_visible() and first.get_attribute('contenteditable')=='true'
    assert ev('T.outlineSelection()')['data']==f['data']
    ev('T.outlineCopyFinish()')
    gear=page.get_by_role('button',name='メニュー',exact=True)
    assert gear.locator('svg').evaluate("e=>getComputedStyle(e).width")=='16px'
    bounds=gear.bounding_box()
    search=page.locator('#top label[for="q"]').bounding_box()
    assert abs(bounds['x']-16)<=1 and search['x']>=bounds['x']+bounds['width']+7,(bounds,search)
    gear.click()
    menu=page.get_by_role('menu',name='メニュー',exact=True)
    menu.wait_for(state='visible')
    assert not page.locator('.common-settings:visible').count()
    assert round(menu.bounding_box()['width'])==276,menu.bounding_box()
    assert abs(menu.bounding_box()['y']-(gear.bounding_box()['y']+gear.bounding_box()['height']+4))<=1
    assert menu.locator('.wsm-label').all_text_contents()==['カテゴリの編集', '配色', 'バックアップ', 'データ管理', '同期', 'ヘルプ']
    assert menu.locator('.wsm-separator:visible').count()>0
    assert menu.locator('.wsm-separator:visible').evaluate_all("""es=>{const p=document.createElement('span');p.style.color='var(--wu-hair)';document.body.append(p);const color=getComputedStyle(p).color;p.remove();return es.every(e=>{const c=getComputedStyle(e);return c.height==='1px'&&c.backgroundColor===color})}""")
    assert typography('.wsm-label')[:2]==['14px','300']
    assert typography('.wsm-version')[:2]==['14px','300']
    assert menu.locator('.wsm-version').inner_text()==version_label
    assert menu.locator('.wsm-version').evaluate("e=>e===e.parentElement.lastElementChild&&!e.matches('button,[tabindex]')")
    # Pointer-opened settings never draws a focus rectangle; keyboard navigation still does.
    assert menu.locator('.wsm-item').first.evaluate("e=>getComputedStyle(e).outlineStyle")=='none'
    assert menu.get_attribute('data-keyboard') is None
    page.keyboard.press('ArrowDown')
    assert menu.locator('.wsm-item:focus').evaluate("e=>[getComputedStyle(e).outlineStyle,getComputedStyle(e).outlineWidth]")==['solid','2px']
    menu.get_by_role('menuitem',name='バックアップ',exact=True).hover()
    assert menu.get_attribute('data-keyboard') is None
    assert menu.locator('.wsm-item:focus').evaluate("e=>getComputedStyle(e).outlineStyle")=='none'
    menu.get_by_role('menuitem',name='配色',exact=True).click()
    sub=page.get_by_role('menu',name='配色',exact=True)
    assert round(sub.bounding_box()['width'])==round(menu.bounding_box()['width'])==276,sub.bounding_box()
    assert sub.locator('.wsm-label').evaluate_all("es=>es.every(e=>{const r=document.createRange();r.selectNodeContents(e);const a=[...r.getClientRects()];return a.length>0&&Math.max(...a.map(x=>x.top))-Math.min(...a.map(x=>x.top))<1&&e.scrollWidth<=e.clientWidth+1})")
    assert sub.get_by_role('menuitemradio',name='端末に合わせる',exact=True).is_visible()
    assert sub.get_by_role('menuitemradio',name='端末に合わせる',exact=True).get_attribute('aria-checked')=='true'
    page.keyboard.press('Escape')
    assert not sub.is_visible() and menu.is_visible()
    menu.get_by_role('menuitem',name='バックアップ',exact=True).click()
    sub=page.get_by_role('menu',name='バックアップ',exact=True)
    assert sub.get_by_role('menuitem',name='バックアップを保存',exact=True).is_visible()
    assert sub.get_by_role('menuitem',name='バックアップから読み込む',exact=True).is_visible()
    assert round(sub.bounding_box()['width'])==276,sub.bounding_box()
    label=sub.get_by_role('menuitem',name='バックアップから読み込む',exact=True).locator('.wsm-label')
    assert label.evaluate("e=>{const r=document.createRange();r.selectNodeContents(e);const a=[...r.getClientRects()];return a.length>0&&Math.max(...a.map(x=>x.top))-Math.min(...a.map(x=>x.top))<1&&e.scrollWidth<=e.clientWidth+1}")
    assert sub.get_attribute('data-keyboard') is None
    page.keyboard.press('Escape')
    menu.get_by_role('menuitem',name='データ管理',exact=True).click()
    sub=page.get_by_role('menu',name='データ管理',exact=True)
    assert round(sub.bounding_box()['width'])==round(menu.bounding_box()['width'])==276,sub.bounding_box()
    assert sub.locator('.wsm-label').evaluate_all("es=>es.every(e=>{const r=document.createRange();r.selectNodeContents(e);const a=[...r.getClientRects()];return a.length>0&&Math.max(...a.map(x=>x.top))-Math.min(...a.map(x=>x.top))<1&&e.scrollWidth<=e.clientWidth+1})")
    assert sub.get_by_role('menuitem',name='ゴミ箱',exact=True).is_visible()
    assert sub.get_by_role('menuitem',name='端末データを緊急退避',exact=True).is_visible()
    page.keyboard.press('Escape')
    menu.get_by_role('menuitem',name='ヘルプ',exact=True).click()
    help_table=page.locator('.common-help-table')
    help_table.wait_for(state='visible')
    assert '左上のメニューの「バックアップ」からJSON形式' in help_table.inner_text()
    assert re.search(r'Version \d+\.\d+\.\d+',help_table.locator('..').inner_text()) is None
    help_style=help_table.evaluate("t=>{const p=t.parentElement,a=getComputedStyle(p),h=getComputedStyle(p.querySelector('h2')),first=getComputedStyle(t.querySelector('th')),last=getComputedStyle(t.querySelector('tr:last-child td'));return {width:Math.round(p.getBoundingClientRect().width),padding:a.padding,gap:a.gap,title:h.fontSize,weight:h.fontWeight,line:first.borderBottomWidth,color:first.borderBottomColor,last:last.borderBottomWidth,cellPadding:first.paddingTop}}")
    assert help_style=={'width':960,'padding':'20px','gap':'12px','title':'18px','weight':'400','line':'1px','color':help_style['color'],'last':'0px','cellPadding':'9px'} and help_style['color'] in ('rgb(225, 225, 225)','rgb(44, 51, 53)'),help_style
    assert help_table.locator('td').first.evaluate("e=>[getComputedStyle(e).fontSize,getComputedStyle(e).fontWeight]")==['16px','300']
    assert not menu.is_visible()
    size=page.viewport_size
    # Tablet landscape, tablet portrait, and phone: adapt to available width,
    # keep the label column compact, and ensure the last row can be reached.
    for vw,vh,expected in [(1024,768,960),(768,1024,736),(375,667,343)]:
        page.set_viewport_size({'width':vw,'height':vh})
        result=help_table.evaluate("t=>{const p=t.parentElement,b=p.getBoundingClientRect(),th=t.querySelector('th'),td=t.querySelector('td');p.scrollTop=p.scrollHeight;const lr=t.querySelector('tr:last-child').getBoundingClientRect();const result={width:Math.round(b.width),left:b.left,right:b.right,top:b.top,bottom:b.bottom,th:th.getBoundingClientRect().width,td:td.getBoundingClientRect().width,tableFits:t.scrollWidth<=t.clientWidth+1,reachable:lr.bottom<=Math.min(b.bottom,innerHeight)+1&&lr.top>=b.top-1};p.scrollTop=0;return result}")
        assert abs(result['width']-expected)<=1 and result['left']>=0 and result['right']<=vw+1 and result['top']>=0 and result['bottom']<=vh+1 and 75<result['th']<=193 and result['td']>140 and result['tableFits'] and result['reachable'],result
    page.get_by_role('button',name='閉じる',exact=True).click()
    assert menu.is_visible() and not help_table.is_visible()
    # On a phone the same-width submenu replaces the root and can return.
    assert round(menu.bounding_box()['width'])==276,menu.bounding_box()
    for name in ['配色','バックアップ','データ管理']:
        menu.get_by_role('menuitem',name=name,exact=True).click()
        sub=page.get_by_role('menu',name=name,exact=True)
        assert sub.is_visible() and not menu.is_visible()
        b=sub.bounding_box()
        assert round(b['width'])==276 and b['x']>=0 and b['x']+b['width']<=375 and b['y']>=0 and b['y']+b['height']<=667,b
        sub.get_by_role('menuitem',name='戻る',exact=True).click()
        assert menu.is_visible() and not sub.is_visible()
    page.set_viewport_size(size)
    menu.wait_for(state="hidden")
    gear.click()
    assert menu.is_visible()
    menu.get_by_role('menuitem',name='同期',exact=True).click()
    panel=page.locator('.common-settings:visible')
    panel.wait_for(state='visible')
    assert page.get_by_role('heading',name='同期',exact=True).is_visible()
    assert not menu.is_visible()
    assert not page.get_by_role('heading',name='バックアップ',exact=True).is_visible()
    assert round(panel.bounding_box()['width'])==420,panel.bounding_box()
    page.set_viewport_size({'width':375,'height':800})
    bounds=panel.bounding_box()
    assert bounds and bounds['x']>=0 and bounds['x']+bounds['width']<=375 and 300<bounds['width']<420,bounds
    page.set_viewport_size(size)
    page.get_by_role('button',name='閉じる',exact=True).click()
    assert menu.is_visible() and not panel.is_visible()
    menu.get_by_role('menuitem',name='同期',exact=True).click()
    panel.wait_for(state='visible')
    box=panel.locator('.cm-box:visible').first
    assert box.evaluate("e=>getComputedStyle(e).borderLeftWidth")=='0px'
    assert box.evaluate("e=>getComputedStyle(e).borderRightWidth")=='0px'
    assert page.locator('#sync-last').is_visible() and re.match(r'\d{4}/\d{2}/\d{2} \d{2}:\d{2}',page.locator('#sync-last').inner_text())
    assert not page.locator('#sync-pending').is_visible() and not page.locator('#sync-receive').is_visible()
    assert ev('T.detailFixture(1,false)')=={'pending':True,'receive':False}
    assert ev('T.detailFixture(0,true)')=={'pending':False,'receive':True}
    assert ev('T.detailFixture(0,false)')=={'pending':False,'receive':False}
    scope_text=page.locator('.sync').inner_text()
    assert '同期対象：メモ・カテゴリ・画像の参照情報' in scope_text and '端末のみ：画像ファイル・履歴・ゴミ箱' in scope_text
    n=ev('T.listenCount()');posts=sum(x['method']=='PATCH' for x in ev('T.calls()'))
    page.locator('#sync-now').click();page.wait_for_function(f'T.listenCount()>{n}')
    assert ev('T.status()')=='最新の版を確認中…' and ev('T.last()')==stamp
    ev('T.manual()');assert ev('T.listenCount()')==n+1
    ev('T.emit(true,false)');assert ev('T.last()')==stamp
    ev('T.emit(false,true)');assert ev('T.last()')==stamp
    ev('T.emit(false,false)');assert ev('T.status()')=='同期済み' and ev('T.last()')>stamp
    assert sum(x['method']=='PATCH' for x in ev('T.calls()'))==posts
    stamp=ev('T.last()')
    ev('T.offline(true)');ev('T.manual()');assert ev('T.listenCount()')==n+1 and ev('T.last()')==stamp;ev('T.offline(false)')
    ev('T.closeSettings()')

    # While a real IndexedDB write is pending, do not report saved.
    ev("T.edit('memo','saving')");ev('T.pause()')
    assert '保存中' in ev('T.status()'),ev('T.status()')
    assert ev('T.last()')==stamp and ev('T.unsent()')==1
    ev("T.edit('memo','later')");ev('T.release()')
    assert ev('T.save()')
    assert ev('T.durable()')['memos'][0]['body']=='later'
    ev("T.run('memo')")
    assert cloud()['memo']['doc']['body']=='later' and ev('T.last()')>stamp and ev('T.unsent()')==0
    # Same revision and ID, but different server content between GET and PATCH.
    ev("T.edit('memo','local edit')");ev('T.save()')
    x=cloud()['memo']['doc'];x['body']='remote edit';x['syncOp']='external'
    ev('x=>T.race(x)',x);ev("T.run('memo')")
    assert memo('memo')['body']=='remote edit'
    assert sum(m['body']=='local edit' and '競合版' in m['title'] for m in state()['memos'])==1
    assert cloud()['memo']['doc']['body']=='remote edit'
    # Commit succeeded but reply was lost. Persist op, then restart with later edit.
    ev("T.seed('lost','first lost')");ev('T.lost()');ev("T.run('lost')")
    assert state()['meta']['memos']['lost']['pending']['doc']['syncOp']==cloud()['lost']['doc']['syncOp']
    ev("T.edit('lost','newer edit')");ev('T.save()');rows=cloud()
    load();assert ev('x=>T.start(x)',rows)
    ev("T.run('lost')")
    assert state()['meta']['memos']['lost']['dirty'] and cloud()['lost']['doc']['body']=='first lost'
    ev("T.run('lost')");assert cloud()['lost']['doc']['body']=='newer edit'
    assert state()['meta']['memos']['lost']['dirty'] is False
    # Failure before local commit: no PATCH.
    ev("T.edit('lost','local failure')");n=len(ev('T.calls()'))
    ev("T.failLocal('lost')");assert len(ev('T.calls()'))==n
    assert '保存できません' in ev('T.status()')
    assert ev('T.save()');ev("T.run('lost')");assert cloud()['lost']['doc']['body']=='local failure'
    # Different names of the same category; user explicitly chooses local.
    ev("T.cats('original')");ev("T.run('_meta')")
    ev("T.cats('local category')");cat=cloud()['_meta']['doc'];cat['categories'][0]['name']='remote category';cat['syncOp']='other'
    ev("x=>T.remote('_meta',x)",cat);ev("T.run('_meta')")
    assert state()['cats'][0]['name']=='local category'
    assert state()['meta']['cats']['conflict']['remote'][0]['name']=='remote category'
    ev('T.chooseLocal()');assert any('remote category' in m['body'] and 'local category' in m['body'] for m in state()['memos'])
    ev("T.run('_meta')");assert cloud()['_meta']['doc']['categories'][0]['name']=='local category'
    # Session change invalidates the GET result before PATCH.
    ev("T.seed('session','protected')");n=len(ev('T.calls()'));ev('T.authChange()');ev("T.run('session')")
    assert not any(c['method']=='PATCH' for c in ev('T.calls()')[n:])
    # Cached and pending subscription snapshots may not remove or overwrite data.
    ev('T.subscribe()');x=cloud()['memo']['doc'];x['body']='remote snapshot';x['rev']+=1;x['syncOp']='snap'
    ev("x=>T.remote('memo',x)",x);ev('T.emit(true,false)');assert memo('memo')['body']=='remote edit'
    ev('T.emit(false,true)');assert memo('memo')['body']=='remote edit'
    ev('T.emit(false,false)');assert memo('memo')['body']=='remote snapshot'
    # The real lock UI distinguishes pending authentication from missing/wrong accounts.
    rows=cloud()
    checking=ev('T.authChecking()')
    assert checking['locked'] and checking['main']=='none' and checking['inert'] and checking['notice'],checking
    assert checking['message']=='読み込み中…' and not checking['login'],checking
    assert ev('x=>T.start(x)',rows)
    signed_in=ev('T.ownerView()')
    assert not signed_in['locked'] and signed_in['main']!='none' and not signed_in['inert'] and not signed_in['notice'] and not signed_in['login'],signed_in
    lock=ev('T.lock()');assert lock['locked'] and lock['main']=='none' and lock['notice'],lock
    logged_out=ev('T.ownerView()')
    assert logged_out['inert'] and logged_out['login'] and '元のアカウントでログインしてください' in logged_out['message'],logged_out
    gate=page.locator('#ownerLock')
    assert gate.is_visible()
    assert gate.locator('#ownerLogin').evaluate("e=>getComputedStyle(e).borderTopWidth")=='0px'
    mismatch=ev('T.ownerMismatch()')
    assert mismatch==logged_out,mismatch
    assert ev('T.last()')==0;ev('T.manual()');assert ev('T.last()')==0
    assert not errors,errors
    print('PASS: real IndexedDB, durable pending operation/restart, conflict copy, categories, account generation, cached snapshots and lock',flush=True)
    c.close()
    # Real worker, isolated HTTP origin and synthetic app shell: stale online HTML
    # must be replaced immediately; offline opening uses the refreshed shell.
    if os.environ.get('TEST_BROWSER','chromium')=='chromium':
        class SWFixture(http.server.BaseHTTPRequestHandler):
            version='old'
            def log_message(self,*args):pass
            def do_GET(self):
                if self.path.split('?')[0]=='/sw.js':
                    body=(ROOT/'sw.js').read_bytes();kind='application/javascript'
                elif self.path.split('?')[0] in ('/','/index.html'):
                    body=('<!doctype html><html><body><main>'+SWFixture.version+'</main></body></html>').encode();kind='text/html'
                else:
                    body=b'fixture';kind='text/plain'
                self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        fixture=socketserver.TCPServer(('127.0.0.1',0),SWFixture)
        threading.Thread(target=fixture.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{fixture.server_address[1]}/index.html'
        swctx=browser.new_context(service_workers='allow');swpage=swctx.new_page()
        swpage.goto(url);assert swpage.locator('main').inner_text()=='old'
        swpage.evaluate("async()=>{await navigator.serviceWorker.register('sw.js',{updateViaCache:'none'});await navigator.serviceWorker.ready}")
        swpage.wait_for_function('navigator.serviceWorker.controller !== null',timeout=20000)
        assert swpage.evaluate("async()=>{const c=await caches.open((await caches.keys()).find(k=>k.startsWith('tebikae-v')));return (await (await c.match('index.html')).text()).includes('old')}")
        SWFixture.version='current'
        swpage.reload(wait_until='domcontentloaded');assert swpage.locator('main').inner_text()=='current'
        swpage.reload(wait_until='domcontentloaded');assert swpage.locator('main').inner_text()=='current'
        swctx.set_offline(True);swpage.reload(wait_until='domcontentloaded');assert swpage.locator('main').inner_text()=='current'
        swctx.close();fixture.shutdown();fixture.server_close()
        print('PASS: online shell update on reopen and offline fallback from real service worker',flush=True)
    # Verify real computed input text sizes in touch device emulation. iPhone Safari
    # itself is not emulated exactly; the 16px anti-zoom rule is verified here.
    for w,h,expected in [(390,844,'16px'),(1024,768,'14px')]:
        c=browser.new_context(viewport={'width':w,'height':h},has_touch=True,is_mobile=True,device_scale_factor=2,service_workers='block')
        c.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base+'/') and not re.search(r'firebase(?:-config)?\.js',r.request.url) else r.abort())
        page=c.new_page()
        page.route(base+'/index.html',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=instrumented))
        load()
        assert ev("()=>matchMedia('(pointer:coarse)').matches")
        assert ev('T.start(null)')
        menu_btn=page.locator('#bSet').bounding_box()
        search=page.locator('#bSearch' if w<760 else '#top label[for="q"]').bounding_box()
        sync=page.locator('#syncMark').bounding_box()
        assert abs(menu_btn['x']-16)<=1 and menu_btn['width']==44 and menu_btn['height']==44,(w,menu_btn)
        assert search['x']>=menu_btn['x']+menu_btn['width']+7 and sync['x']>=search['x']+search['width'],(w,menu_btn,search,sync)
        assert page.locator('#qin').evaluate("e=>getComputedStyle(e).fontSize")=='16px'
        assert page.locator('#q').evaluate("e=>getComputedStyle(e).fontSize")==expected
        f=ev('T.outlineCopyFixture()')
        assert typography('#mt')[:2]==['18px','400']
        assert typography('#mb')[:2]==['16px','300']
        assert typography('#outline .tx')[:2]==['16px','300']
        assert ev("document.documentElement.scrollWidth<=innerWidth+1")
        page.get_by_role('button',name='メモの操作').tap()
        page.get_by_role('button',name='複数項目を選択').tap()
        page.locator('#t-'+f['ids'][0]).tap()
        page.locator('#t-'+f['ids'][2]).tap()
        assert ev('T.outlineSelection()')['ids']==f['ids']
        page.locator('#outlineCopyButton').tap()
        page.wait_for_function('T.outlineSelection().received!==null')
        selected=ev('T.outlineSelection()')
        assert selected['received']=='親の項目を選択\n\t子の項目を選択\n最後の項目を選択' and selected['data']==f['data'],selected
        page.get_by_role('button',name='選択を解除').tap()
        assert not page.locator('#outlineCopyBar').is_visible()
        ev('T.outlineCopyFinish()')
        c.close()
    print('PASS: phone and tablet touch input font sizes',flush=True)
    browser.close()
