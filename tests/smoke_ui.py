"""Run from root: python tests/smoke_ui.py. Uses disposable keys and real editor backend."""
import sys,os,tempfile,json,secrets,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'hub')]
from test_editors import doll,Model
import store
from core import runtime
def smoke(browser,path,app):
    (path/'grant.json').unlink(missing_ok=True)
    runtime.init(app,'testdevice',store.public(),path,path)
    with store.tx() as db:_,k=store.issue(db,'ALL',0,1)
    tok=store.grant(app,'testdevice','1',key=k)
    runtime.windows_post=lambda *args:(200,json.dumps(tok))
    m=doll()
    (path/'in'/'base.dff').write_bytes(m.write(m.view(),'SA'))
    shutil.copy(root/'tests'/'pack.obj',path/'in')
    shutil.copy(root/'assets/branding/livermore_icon.png',path/'in')
    picks=[['base.dff'],['pack.obj']] if app=='rhenium' else [['livermore_icon.png']]
    from test_mobile import samples
    if app=='livermore':
        samples(path/'in')
        picks.extend([['db.txt','db.dxt.toc','db.dxt.dat'],['map.img'],['db.txt','db.dxt.toc','db.dxt.dat']])
    from fixtures import make
    if app=='rhenium':picks.extend(make(path/'in'))
    page=browser.new_page(viewport={'width':390,'height':840})
    page.set_default_timeout(9000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('console',lambda e:print(e.text[:180]) if e.type=='error' else None)
    page.expose_function('rpc',runtime.request)
    page.expose_function('files',lambda multiple:picks.pop(0))
    page.add_init_script("window.pywebview={api:{call:s=>rpc(s),pick:m=>files(m),save:n=>true}}")
    page.goto((root/'dist/index.html').as_uri())
    try:
        page.wait_for_selector('#hint:has-text("Введи")')
        page.fill('#key',k);page.click('button[type=submit]')
        page.click('#open' if app=='rhenium' else '#dict')
        if app=='rhenium':
            page.wait_for_selector('#bone option:nth-child(2)',state='attached')
            page.click('[data-mode=scale]')
            page.click('#bigger')
            page.click('#export')
            page.wait_for_selector('output:has-text("Сохранено")')
            assert abs(Model((path/'out'/'Rhenium.dff').read_bytes()).c.geometry_list[0].vertices[2].z-2.5)<.001
            page.click('#unity')
            page.click('[data-mode=translate]')
            page.evaluate("document.querySelector('output').hidden=true")
            page.click('#import')
            page.wait_for_selector('#objects option:nth-child(2)',state='attached')
            page.select_option('#bone','1')
            page.locator('#xyz input').nth(1).fill('-0.27')
            page.locator('#xyz input').nth(2).fill('1.14')
            page.click('#attach')
            page.wait_for_selector('#link:has-text("Spine1")')
            page.click('#export')
            page.wait_for_selector('output:has-text("Сохранено")')
            read=Model((path/'out'/'Rhenium.dff').read_bytes())
            assert read.c.geometry_list[1].extensions['skin'].vertex_bone_indices[0][0]==1
            assert abs(read.c.geometry_list[1].vertices[0].z-1.14)<.001
            for i in range(4):
                print('Testing',picks[0])
                page.click('#import')
                page.wait_for_selector('#objects option:nth-child('+str(i+3)+')',state='attached')
            page.click('#export')
            page.wait_for_selector('#busy',state='hidden')
            assert len(Model((path/'out'/'Rhenium.dff').read_bytes()).c.atomic_list)==6
        else:
            page.click('#import')
            page.wait_for_selector('#print canvas')
            page.fill('#w','128');page.fill('#h','128')
            page.click('#resize');page.click('#flip');page.click('#set')
            page.wait_for_selector('#items button')
            page.click('#save')
            page.wait_for_selector('output:has-text("Сохранено")')
            from core.archive import Dictionary
            assert Dictionary((path/'out'/'textures.txd').read_bytes()).read('livermore_icon')[:2]==(128,128)
            page.click('#mobile');page.click('#dbopen')
            for name in ['skin','etc','pv','raw']:
                page.locator('#dblist').get_by_text(name,exact=True).click()
                page.wait_for_selector('#dbpic canvas')
                if name=='skin':assert page.eval_on_selector('#dbpic canvas','e=>e.getContext("2d").getImageData(0,0,1,1).data[0]')==255
            page.click('#world');page.click('#mapImg')
            page.wait_for_selector('#mapInfo:has-text("объектов 1")')
            page.click('#mapTXD')
            page.wait_for_selector('#mapInfo:has-text("текстур 1")')
        assert not errors,errors
        if os.getenv('UI_SNAP'):page.screenshot(path=os.environ['UI_SNAP']+'/'+app+'.png')
        print(app,'UI passed')
    except Exception:
        print('errors',errors,page.locator('output').text_content(),page.locator('#hint').text_content())
        raise
    page.close()
with tempfile.TemporaryDirectory() as p,sync_playwright() as pw:
    path=Path(p)
    store.ROOT=path;store.DB=path/'test.db'
    (path/'signing.key').write_bytes(secrets.token_bytes(32))
    store.init()
    browser=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
    for app in ('rhenium','livermore'):smoke(browser,path,app)
    browser.close()
