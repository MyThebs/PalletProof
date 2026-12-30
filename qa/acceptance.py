"""Headless acceptance tests with disposable, synthetic files only. Run from the repository root."""
import json, os, tempfile, sys, time, subprocess, shutil, socket, urllib.request
from collections import Counter
from pathlib import Path
from playwright.sync_api import sync_playwright

def launch_server(bindir):
    for fn in ['main.go','main_test.go','index.html','icon.png']:
        shutil.copy2(('server/' if fn.endswith('.go') else 'web/')+fn,bindir/fn)
    env=dict(os.environ,GOTOOLCHAIN='local',GOPROXY='off',CGO_ENABLED='0')
    subprocess.run(['go','test','main.go','main_test.go'],check=True,env=env,cwd=bindir)
    exe=bindir/('local.exe' if sys.platform=='win32' else 'local')
    subprocess.run(['go','build','-trimpath','-o',exe,'main.go'],check=True,env=env,cwd=bindir)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    address='127.0.0.1:'+str(port)
    p=subprocess.Popen([str(exe),'-addr',address],cwd=bindir)
    try:
        for _ in range(60):
            if p.poll() is not None:raise RuntimeError('server stopped')
            try:
                with urllib.request.urlopen('http://'+address+'/health',timeout=.4) as r:
                    assert r.read()==b'ok\n'
                    break
            except OSError:time.sleep(.1)
        else: raise RuntimeError('server did not start')
        return p,'http://'+address
    except BaseException:
        p.terminate();p.wait();raise

def test(browser,tmp,url):
    page=browser.new_page(viewport=dict(width=1350,height=992),accept_downloads=True)
    page.set_default_timeout(6000)
    seen=[]; errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:seen.append((r.method,r.url)))
    page.goto(url+'/help')
    assert page.locator('#info').is_visible()
    page.click('#close')
    page.goto(url+'/')
    assert '12' in page.inner_text('#resultTitle')
    assert page.locator('#verify').is_disabled()
    for en in (False,True):
        if en:page.click('#lang')
        for w in (320,360,390,720,750,1024,1440):
            page.set_viewport_size(dict(width=w,height=942))
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(w,en)
            if w==1440 and os.getenv('CAPTURE')=='1':
                page.screenshot(path='docs/'+('en' if en else 'zh')+'.png')
    page.click('#lang')
    page.click('#clear')
    assert page.locator('#report').is_disabled()
    def select(i,action,f):
        with page.expect_file_chooser() as choose:
            page.click(f'[data-i="{i}"][data-action="{action}"]')
        choose.value.set_files(str(f.resolve()))
    def download(sel):
        with page.expect_download() as req:page.click(sel)
        return json.loads(Path(req.value.path()).read_text('utf8'))
    a,b=tmp/'Source',tmp/'Archive'
    for folder in a,b:
        (folder/'借阅').mkdir(parents=True)
        (folder/'借阅'/'封面.pdf').write_bytes(b'SYNTHETIC DATA')
        (folder/'zero.dat').touch()
        (folder/'big.bin').write_bytes(b'a'*1048576+(b'b' if folder==a else b'c'))
        (folder/'size.txt').write_text('long' if folder==a else 'no')
        (folder/'first.bin').write_bytes(b'123' if folder==a else b'523')
        for i in range(45):(folder/f'test-{i}.txt').write_bytes(b'ABC')
    (a/'Camera.txt').write_bytes(b'camera')
    (b/'camera.txt').write_bytes(b'camera')
    select(0,'dir',a)
    page.locator('[data-action="out"]').first.wait_for()
    assert page.locator('#demo').is_hidden()
    ma=download('[data-action="out"][data-i="0"]')
    assert ma['count']==51 and ma['sample']==False
    assert 'SYNTHETIC DATA' not in json.dumps(ma)
    select(1,'dir',b)
    page.locator('#verify:enabled').wait_for()
    assert Counter(x['status'] for x in download('#report')['rows'])==dict(missing=1,extra=1,different=1,pending=49)
    page.click('#next')
    assert page.locator('#rows tr').count()==12
    page.click('#prev')
    page.click('#verify')
    page.locator('#verify:disabled').wait_for()
    page.click('[data-filter="different"]')
    assert page.locator('#rows tr').count()==3
    page.fill('#query','big.bin')
    assert '1048576' in page.inner_text('#rows')
    r=download('#report')
    assert len(r['rows'])==52
    byname={x['path']:x for x in r['rows']}
    assert byname['first.bin']['firstDifferentByte']==0
    assert byname['big.bin']['firstDifferentByte']==1048576
    assert byname['zero.dat']['status']=='equal'
    assert byname['借阅/封面.pdf']['status']=='equal'
    assert byname['camera.txt']['status']=='extra'
    assert byname['Camera.txt']['status']=='missing'
    assert Counter(x['status'] for x in r['rows'])==dict(missing=1,extra=1,different=3,equal=47)
    page.click('#swap')
    assert next(x for x in download('#report')['rows'] if x['path']=='Camera.txt')['status']=='extra'
    f=tmp/'files.json'
    f.write_text(json.dumps(ma),encoding='utf8')
    select(1,'json',f)
    page.locator('#b .sub').get_by_text('清单').wait_for()
    assert page.locator('#verify').is_disabled()
    assert Counter(x['status'] for x in download('#report')['rows'])['pending']==49
    for bad in ('..','/absolute','a//b','a/../b','\u202eabc',ma['files'][1]['path']):
        corrupt=json.loads(json.dumps(ma))
        corrupt['files'][0]['path']=bad
        f.write_text(json.dumps(corrupt),encoding='utf8')
        select(0,'json',f)
        page.locator('#alert').get_by_text('没能读取',exact=False).wait_for()
        assert 'Archive' in page.inner_text('#a')
        page.click('#swap');page.click('#swap')
    for w in (320,390,720,800,1240):
        page.set_viewport_size(dict(width=w,height=834))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),w
    assert not errors,errors
    assert all(method=='GET' and u in [url+'/',url+'/help',url+'/icon.png',url+'/favicon.ico'] for method,u in seen),seen
    print('52 paths, 2 byte offsets, round trip and 6 invalid lists passed. Requests:',len(seen))
    page.close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        proc,url=launch_server(tmp)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True,executable_path=os.getenv('BROWSER_EXE') or None)
                test(browser,tmp,url)
                browser.close()
        finally:
            proc.terminate();proc.wait(timeout=8)
