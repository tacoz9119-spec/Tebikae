"""One focused geometry check of the real rendered outline, isolated storage."""
from pathlib import Path
from playwright.sync_api import sync_playwright
f=Path('tebikae/sync-browser-test.py')
scope={'__file__':str(f.resolve()),'__name__':'__fixture__'}
exec(compile(f.read_text().split('with sync_playwright() as p:',1)[0],str(f),'exec'),scope)
base=scope['base']
def check(browser,width,height,touch,expected):
    c=browser.new_context(viewport={'width':width,'height':height},has_touch=touch,service_workers='block')
    c.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base+'/') and 'firebase' not in r.request.url else r.abort())
    page=c.new_page()
    page.route(base+'/index.html',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=scope['instrumented']))
    page.goto(base+'/index.html',wait_until='domcontentloaded')
    page.wait_for_function('window.T && T.ready()',timeout=20000)
    page.evaluate('T.start(null)')
    fixture=page.evaluate('T.outlineCopyFixture()')
    row=page.locator('#t-'+fixture['ids'][0])
    row.wait_for(state='visible',timeout=5000)
    metrics=row.evaluate("""e=>{const r=e.closest('.row2'),c=getComputedStyle(e);return {row:r.getBoundingClientRect().height,tx:e.getBoundingClientRect().height,bul:r.querySelector('.bul').getBoundingClientRect().height,tog:r.querySelector('.tog').getBoundingClientRect().height,font:parseFloat(c.fontSize),line:parseFloat(c.lineHeight),pointer:matchMedia('(pointer:coarse)').matches}}""")
    assert metrics['pointer']==touch,metrics
    assert all(abs(metrics[k]-expected)<1 for k in ['row','tx','bul','tog']),metrics
    assert abs(metrics['line']/metrics['font']-1.5)<.01,metrics
    wrapped=row.evaluate("""e=>{e.textContent='長い項目の折り返しの確認。'.repeat(30);return e.getBoundingClientRect().height}""")
    assert wrapped>expected,wrapped
    print(f'{width}px touch={touch}: {metrics}; wrapped={wrapped}',flush=True)
    c.close()
with sync_playwright() as p:
    browser=p.chromium.launch(channel='chrome',headless=True)
    for spec in [(1280,800,False,28),(1024,768,True,38),(390,844,True,36)]:
        check(browser,*spec)
    browser.close()
