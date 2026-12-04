#!/usr/bin/env python3
import argparse
import base64
import contextlib
import http.server
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from prepare import MANIFEST, OFFICIAL, ZIP, sha

HERE = Path(__file__).resolve().parent
EMAIL = 'demo@example.invalid'


class Demo(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/':
            self.send_error(404)
            return
        data = (HERE / 'site.html').read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def bootstrap(pw, stack, tmp, cache, package, chromium):
    ext = tmp / 'extension'
    with zipfile.ZipFile(package) as z:
        if 'manifest.json' not in z.namelist():
            raise ValueError('Expected manifest.json at ZIP root')
        for info in z.infolist():
            if not (ext / info.filename).resolve().is_relative_to(ext):
                raise ValueError('Unsafe extension ZIP path')
        z.extractall(ext)
    manifest = json.loads((ext / 'manifest.json').read_text())
    guard = tmp / 'net-guard'
    subprocess.run(['cc', '-O2', '-Wall', '-Werror', HERE / 'net-guard.c', '-o', guard], check=True)
    # Fail closed if the kernel or its headers cannot enforce both restrictions.
    check = """import errno, socket
for attempt in (lambda: socket.socket().connect(('127.0.0.1', 443)),
                lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM)):
    try: attempt()
    except OSError as exc:
        if exc.errno != errno.EACCES: raise
    else: raise RuntimeError('Network guard is not enforced')
"""
    subprocess.run([guard, '--', sys.executable, '-c', check], check=True)
    site = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Demo)
    stack.callback(site.server_close)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    stack.callback(site.shutdown)
    vport, sport = free_port(), site.server_port
    vault, url = f'https://127.0.0.1:{vport}', f'http://studio.localhost:{sport}'
    cert, key = tmp/'cert.pem', tmp/'key.pem'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1','-keyout',key,'-out',cert],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    public = subprocess.check_output(['openssl','pkey','-in',key,'-pubout','-outform','der'])
    spki = base64.b64encode(hashlib.sha256(public).digest()).decode()
    # Keep all user profile, db, cache, config and XDG state out of the caller's home.
    env = {k:os.environ[k] for k in ('PATH','DISPLAY','XAUTHORITY','LD_LIBRARY_PATH','FONTCONFIG_PATH','FONTCONFIG_FILE','LOCALE_ARCHIVE') if k in os.environ}
    env.update(HOME=str(tmp), TMPDIR=str(tmp), LANG='en_US.UTF-8')
    data = tmp / 'server-data'; data.mkdir()
    server = subprocess.Popen([guard, '--', cache/'image/vaultwarden'], cwd=tmp, env={**env,
        'DATA_FOLDER':str(data), 'WEB_VAULT_FOLDER':str(cache/'image/web-vault'),
        'ROCKET_ADDRESS':'127.0.0.1','ROCKET_PORT':str(vport),'DOMAIN':vault,
        'ROCKET_TLS':'{certs='+json.dumps(str(cert))+',key='+json.dumps(str(key))+'}',
        'SIGNUPS_ALLOWED':'true','SIGNUPS_VERIFY':'false','DISABLE_ICON_DOWNLOAD':'true',
        'PUSH_ENABLED':'false','LOG_LEVEL':'warn'}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def stop():
        server.terminate()
        try: server.wait(5)
        except subprocess.TimeoutExpired: server.kill(); server.wait()
    stack.callback(stop)
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(cert))))
    startup_deadline=time.monotonic()+45
    reason='no response'
    while time.monotonic()<startup_deadline:
        if server.poll() is not None: raise RuntimeError(f'Vaultwarden exited: {server.returncode}')
        try:
            with local.open(vault + '/alive', timeout=1) as r:
                if r.status == 200: break
        except OSError as exc:
            reason=str(exc)
            time.sleep(.1) # HTTPS readiness is the condition; the server has no external readiness event.
    else: raise RuntimeError('Local Vaultwarden /alive failed: '+reason)
    launch = tmp / 'browser'
    launch.write_text('#!/bin/sh\nexec ' + shlex.join([str(guard),str(vport),str(sport),'--',chromium]) + ' "$@"\n')
    launch.chmod(0o700)
    ctx = pw.chromium.launch_persistent_context(str(tmp/'profile'), executable_path=str(launch), env=env,
        headless=False, no_viewport=True, ignore_default_args=['--disable-extensions','--enable-automation'],
        args=['--no-sandbox','--test-type','--no-first-run','--no-default-browser-check','--disable-sync','--disable-quic',
            '--disable-background-networking','--window-size=1200,900','--window-position=20,20','--force-device-scale-factor=1', f'--ignore-certificate-errors-spki-list={spki}',
            '--proxy-server=http://127.0.0.1:1','--proxy-bypass-list=<-loopback>;127.0.0.1;studio.localhost',
            '--host-resolver-rules=MAP studio.localhost 127.0.0.1, EXCLUDE 127.0.0.1, MAP * ~NOTFOUND',
            f'--disable-extensions-except={ext}', f'--load-extension={ext}'])
    stack.callback(ctx.close)
    ctx.set_default_timeout(15000)
    worker = next(iter(ctx.service_workers),None) or ctx.wait_for_event('serviceworker')
    assert worker.url.startswith('chrome-extension://')
    return ctx, worker, vault, url, manifest


def button(page, name):
    return page.get_by_role('button', name=name, exact=True)


def seed(ctx, vault, site_url, secret):
    # All writes go through the unmodified web vault's signup and import UI.
    web = ctx.new_page()
    web.goto(vault + '/#/register')
    web.locator('input[type=email]').fill(EMAIL)
    web.locator('#register-start_form_input_name').fill('Studio Demo')
    button(web, 'Continue').click()
    web.locator('#input-password-form_check-for-breaches').uncheck()
    web.locator('#input-password-form_new-password').fill(secret)
    web.locator('#input-password-form_new-password-confirm').fill(secret)
    button(web, 'Create account').click()
    web.get_by_text('Add it later', exact=True).click()
    web.get_by_text('Skip to web app', exact=True).click()
    button(web, 'Skip').click()
    web.get_by_text('Import passwords', exact=True).click()
    fmt = web.locator('input[id$=search]').last
    fmt.fill('Bitwarden')
    web.get_by_text('Bitwarden (csv)', exact=True).click()
    data = (HERE / 'logins.csv').read_text().replace('{{SITE}}', site_url)
    data = re.sub(r'{{RANDOM}}', lambda _: secrets.token_urlsafe(18), data)
    web.locator('input[type=file]').set_input_files({'name':'examples.csv', 'mimeType':'text/csv', 'buffer':data.encode()})
    button(web, 'Import').click()
    web.get_by_text('A total of 4 items were imported.', exact=True).wait_for()
    web.close()


def login(ctx, origin, manifest, vault, secret):
    # An extension tab is used for SETUP ONLY. Never screenshot this document.
    probe = ctx.new_page()
    probe.goto(origin + '/' + manifest['action']['default_popup'])
    probe.get_by_text('Log in', exact=True).click()
    region = probe.get_by_role('button',name=re.compile(r'^bitwarden\.(com|eu)$',re.I))
    try:
        region.wait_for(timeout=5000)
    except PlaywrightTimeout:
        # A first-install tab can be redirected back to the welcome route
        # while the extension service worker is finishing initialization.
        if probe.get_by_text('Log in', exact=True).is_visible() and not probe.locator('#email').is_visible():
            probe.get_by_text('Log in', exact=True).click()
        try:
            region.wait_for(timeout=10000)
        except PlaywrightTimeout as exc:
            raise RuntimeError('Region selector missing on fresh signed-out setup: '+str((probe.url,probe.get_by_role('button').all_text_contents()))) from exc
    region.click()
    probe.get_by_text(re.compile('self-hosted', re.I)).last.click()
    probe.locator('#self_hosted_env_settings_form_input_base_url').fill(vault)
    button(probe, 'Save').click()
    button(probe, 'self-hosted').wait_for()
    probe.locator('#email').fill(EMAIL)
    button(probe, 'Continue').click()
    probe.locator('#masterPassword').fill(secret)
    button(probe, 'Log in').click()
    probe.wait_for_function("() => document.location.hash.includes('/vault')")
    banner = probe.get_by_text('Welcome to your vault!', exact=True)
    try:
        banner.wait_for(timeout=2500)
    except PlaywrightTimeout:
        pass  # Redesigned packages need not include this onboarding callout.
    else:
        if button(probe, 'Close').count() == 1:
            button(probe, 'Close').click()
            banner.wait_for(state='hidden')
    return probe


def screenshot(path):
    subprocess.run(['import','-window','root',str(path)], check=True)


def inspect_inline(ctx, site, origin, prompt=False, expanded=False):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        for frame in site.frames:
            if frame.url.split('?')[0] != origin + '/overlay/menu-list.html': continue
            session = ctx.new_cdp_session(frame)
            try:
                nodes = session.send('Accessibility.getFullAXTree')['nodes']
                names = {n.get('name',{}).get('value','') for n in nodes if not n.get('ignored')}
                text = names | {n.get('description',{}).get('value','') for n in nodes if not n.get('ignored')}
                users = [u for u in ['alex@example.invalid','qa@example.invalid'] if any(u in n for n in text)]
                expected = 2 if not prompt or expanded else 1
                if len(users) != expected or (prompt and 'Other options' not in names): continue
                # The inner OOPIF excludes the border. Measure the outer extension
                # host frame: that is the entire box that can cover the page.
                host = frame.parent_frame
                assert host and host.url.split('?')[0] == origin+'/overlay/menu.html'
                bounds = host.frame_element().bounding_box()
                if not bounds or bounds['width'] < 100 or bounds['height'] < 36: continue
                target = site.locator('input, form button, label').all()
                controls = [el.bounding_box() for el in target]
                def overlap(a,b):
                    def extent(p,k,size): return max(0, min(p[k]+p[size], b[k]+b[size]) - max(p[k],b[k]))
                    return extent(a,'x','width') * extent(a,'y','height')
                area = sum(overlap(bounds,b) for b in controls if b)
                if prompt:
                    if bounds['height'] > (106 if expanded else 52) or area != 0: continue
                return {'frame':frame.url.split('?')[0], 'matchedUsers':users, 'bounds':bounds,
                        'coveredControlArea':area, 'controls':controls}
            finally:
                session.detach()
        site.wait_for_timeout(80) # OOPIF AX has no event for a stable cross-process frame box.
    raise RuntimeError('Expected visible native extension accounts and unobstructed form. Last AX and geometry: '+str((locals().get('names'),locals().get('bounds'),locals().get('area'))))


def wait_for_fill_completion(probe):
    # Content clears its filling guard after inserting values. Do not destroy
    # that document on the first value change while the guard is still held.
    probe.wait_for_function("async()=> (await chrome.runtime.sendMessage({command:'checkIsFieldCurrentlyFilling'})) === false", polling=50)


def click_inline(ctx, site, origin, label):
    frame=next(f for f in site.frames if f.url.split('?')[0] == origin+'/overlay/menu-list.html')
    session=ctx.new_cdp_session(frame)
    try:
        nodes=session.send('Accessibility.getFullAXTree')['nodes']
        match=next(n for n in nodes if n.get('role',{}).get('value')=='button' and n.get('name',{}).get('value')==label)
        model=session.send('DOM.getBoxModel',{'backendNodeId':match['backendDOMNodeId']})['model']['border']
        x=(model[0]+model[4])/2; y=(model[1]+model[5])/2
        session.send('Input.dispatchMouseEvent', {'type':'mouseMoved','x':x,'y':y})
        for typ in ('mousePressed','mouseReleased'):
            session.send('Input.dispatchMouseEvent',{'type':typ,'x':x,'y':y,'button':'left','clickCount':1})
    finally:
        session.detach()


def capture(ctx, worker, probe, site_url, manifest, out):
    origin = worker.url.rsplit('/',1)[0]
    site = ctx.new_page()
    site.goto(site_url)
    for p in list(ctx.pages):
        if p not in (probe,site): p.close()
    site.bring_to_front()
    site.locator('#username').click()
    prompt = manifest['name'].startswith('Vault Popup')
    inline = inspect_inline(ctx, site, origin, prompt=prompt)
    screenshot(out/'inline.png')
    # Crop the same X11 pixels to the editable field and menu, without redrawing the UI.
    origin_xy = site.evaluate("""() => { const border=(outerWidth-innerWidth)/2;
      return {x:screenX+border, y:screenY+outerHeight-innerHeight-border}; }""")
    label=site.locator('main' if prompt else 'label[for=username]').bounding_box()
    menu=inline['bounds']
    x=round(origin_xy['x']+min(label['x'],menu['x'])-14)
    y=max(0,round(origin_xy['y']+min(label['y'],menu['y'])-10))
    width=round(origin_xy['x']+max(label['x']+label['width'],menu['x']+menu['width'])+14)-x
    height=round(origin_xy['y']+max(label['y']+label['height'],menu['y']+menu['height'])+14)-y
    subprocess.run(['magick',out/'inline.png','-crop',f'{width}x{height}+{x}+{y}','+repage',out/'inline-field.png'],check=True)
    if prompt:
        click_inline(ctx, site, origin, 'Other options')
        inline['expanded']=inspect_inline(ctx, site, origin, prompt=True, expanded=True)
        assert not site.locator('#username').input_value(), 'Opening choices must not fill'
    site.locator('h1').click()
    assert worker.evaluate('chrome.runtime.getContexts({contextTypes:["POPUP"]}).then(a=>a.length)') == 0
    worker.evaluate('chrome.action.openPopup()')
    view = 'chrome.extension.getViews({type:"popup"})[0]'
    probe.wait_for_function('()=>{const v='+view+';return v && ["alex@example.invalid","qa@example.invalid"].every(x=>v.document.body?.innerText.includes(x)) && v.innerWidth>100 && v.innerHeight>150}')
    dimensions = '()=>{const v='+view+';return {x:v.screenX,y:v.screenY,width:v.innerWidth,height:v.innerHeight}}'
    # Chrome initially animates the anchored bubble into place; require a stable rect.
    for _ in range(20):
        rect = probe.evaluate(dimensions)
        site.wait_for_timeout(120)
        if rect == probe.evaluate(dimensions): break
    else: raise RuntimeError('Popup bounds did not stabilize')
    contexts = worker.evaluate('chrome.runtime.getContexts({contextTypes:["POPUP"]}).then(a=>a.map(c=>({type:c.contextType,tabId:c.tabId,url:c.documentUrl})))')
    assert len(contexts)==1 and contexts[0]['tabId']==-1 and contexts[0]['url'].split('#')[0] == origin+'/'+manifest['action']['default_popup'], 'Not the native action popup'
    assert worker.evaluate('chrome.tabs.query({active:true,lastFocusedWindow:true}).then(a=>a[0]?.url)')==site.url
    assert 0 <= rect['x'] < rect['x']+rect['width'] <= 1240 and 0 <= rect['y'] < rect['y']+rect['height'] <= 940
    screenshot(out/'toolbar.png')
    crop = '{width}x{height}+{x}+{y}'.format(**rect)
    subprocess.run(['magick',out/'toolbar.png','-crop',crop,'+repage',out/'popup.png'],check=True)
    evidence = {'inline':inline, 'action':{**contexts[0], 'bounds':rect}, 'activeSite':site.url}
    if manifest['name'].startswith('Vault Popup'):
        from verify_workspace import inspect_candidate
        evidence['workspace'] = inspect_candidate(probe, out, rect, site, ctx, origin)
    return evidence


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', type=Path,required=True)
    ap.add_argument('--package', type=Path,help='packaged candidate ZIP (default: official pinned rehearsal)')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--chromium',default=shutil.which('chromium'))
    a = ap.parse_args(); cache=a.cache.resolve(); package=(a.package or cache/ZIP).resolve()
    digest = sha(package)
    if not a.package and digest != OFFICIAL: raise ValueError('Official ZIP digest mismatch')
    if not a.chromium: raise ValueError('Specify --chromium (full Chromium, not headless shell)')
    a.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='popup-proof-') as td, sync_playwright() as pw, contextlib.ExitStack() as stack:
        tmp=Path(td)
        ctx,w,vault,url,manifest=bootstrap(pw,stack,tmp,cache,package,a.chromium)
        secret=secrets.token_urlsafe(28)
        seed(ctx, vault, url, secret)
        print('Imported 4 synthetic logins through local Vaultwarden.', flush=True)
        probe = login(ctx,w.url.rsplit('/',1)[0],manifest,vault,secret)
        proof = capture(ctx,w,probe,url,manifest,a.out)
        # Exercise the alternate from an independent, pristine vault and browser.
        # The first fill changes last-used ordering; neither choice test should
        # depend on side effects of selecting the other account.
        if manifest['name'].startswith('Vault Popup'):
            with tempfile.TemporaryDirectory(prefix='popup-alternate-') as other, contextlib.ExitStack() as clean:
                cx,sw,vu,su,m=bootstrap(pw,clean,Path(other),cache,package,a.chromium)
                pw2=secrets.token_urlsafe(28)
                seed(cx,vu,su,pw2)
                origin=sw.url.rsplit('/',1)[0]
                companion=login(cx,origin,m,vu,pw2)
                page=cx.new_page(); page.goto(su); page.bring_to_front(); page.locator('#username').click()
                inspect_inline(cx,page,origin,prompt=True)
                click_inline(cx,page,origin,'Other options')
                inspect_inline(cx,page,origin,prompt=True,expanded=True)
                click_inline(cx,page,origin,'Fill credentials for Northstar Studio · Sandbox')
                page.wait_for_function("document.querySelector('#username').value==='qa@example.invalid' && document.querySelector('#password').value.length>0")
                wait_for_fill_completion(companion)
                proof['inline']['alternativeFill']=True
        proof.update(packageSha256=digest, extensionVersion=manifest['version'], officialRehearsal=digest==OFFICIAL,
                     vaultwardenImageManifest=MANIFEST, chromium=ctx.browser.version,
                     pngSha256={p.name:sha(p) for p in sorted(a.out.glob('*.png'))})
        (a.out/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
        print('PASS: native POPUP tabId=-1; matching suggestions in the extension frame. See', a.out)

if __name__ == '__main__':
    # Always isolate capture from the real desktop, even if called with DISPLAY set.
    os.umask(0o077)
    env = {k:v for k,v in os.environ.items() if k not in ('PWDEBUG','DEBUG','DISPLAY','XAUTHORITY','PYTHONOPTIMIZE')}
    env['PYTHONPATH'] = str(HERE)
    sys.exit(subprocess.call(['xvfb-run','-a','-s','-screen 0 1240x940x24 -nolisten tcp',sys.executable,'-c','from proof import run; run()',*sys.argv[1:]],env=env))
