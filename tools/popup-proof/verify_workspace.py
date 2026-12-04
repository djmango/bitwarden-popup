"""Exercise the running fork, with only the disposable dataset from proof.py."""


def inspect_candidate(probe, out, rect, site, ctx, origin):
    prefix = "const w=chrome.extension.getViews({type:'popup'})[0], d=w.document;"
    def act(js):
        return probe.evaluate('()=>{'+prefix+js+'}')
    def until(js):
        probe.wait_for_function('()=>{'+prefix+'return '+js+'}')
    until("d.querySelector('.detail app-cipher-view') && d.querySelectorAll('.row').length>=2")
    metrics = act("""
      const box=s=>{const {x,y,width,height}=d.querySelector(s).getBoundingClientRect();return {x,y,width,height}};
      return {header:box('.searchbar'),list:box('.list'),details:box('.detail'),row:box('.row'),
        horizontalOverflow:d.documentElement.scrollWidth>w.innerWidth,
        searchFocused:d.activeElement===d.querySelector('bit-search input')};
    """)
    assert metrics['searchFocused'], 'Typing on open would not search'
    assert (rect['width'],rect['height']) == (600,450), rect
    a,b=metrics['list'],metrics['details']
    assert a['width']>160 and b['width']>220 and abs(a['x']+a['width']-b['x'])<2
    assert a['height']>160 and abs(a['y']-b['y'])<2 and not metrics['horizontalOverflow']
    # Exercise keyboard selection in the actual popup, not its background probe tab.
    act("d.querySelector('[role=listbox]').dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}));")
    until("d.querySelectorAll('.row')[1].getAttribute('aria-selected')==='true' && d.querySelector('.detail app-cipher-view').innerText.includes(d.querySelectorAll('.row .name')[1].innerText)")
    field="const i=d.querySelector('bit-search input');i.focus();i.value='Paper Lantern';i.dispatchEvent(new w.Event('input',{bubbles:true}));"
    act(field)
    until("d.querySelectorAll('.row').length===1 && d.querySelector('.detail').innerText.includes('Paper Lantern')")
    act("d.querySelector('popup-vault-tools button').click()")
    until("!!d.querySelector('tools-credential-generator button')")
    # Verify the popover lies inside the action window. Never capture its generated password.
    # CDK attaches content before positioning the overlay on the rendering frame.
    # Wait for layout, not just DOM membership, then measure the interactive pane.
    fits = "(()=>{const e=d.querySelector('tools-credential-generator').closest('.cdk-overlay-pane').getBoundingClientRect();return e.width>100 && e.left>=-1 && e.right<=w.innerWidth+1 && e.top>=-1 && e.bottom<=w.innerHeight+1})()"
    try:
        probe.wait_for_function('()=>{'+prefix+'return '+fits+'}', timeout=3000, polling='raf')
    finally:
        metrics['generatorBounds'] = act("return d.querySelector('tools-credential-generator').closest('.cdk-overlay-pane').getBoundingClientRect().toJSON()")
        metrics['generatorFits'] = act('return '+fits)
        if not metrics['generatorFits']:
            print('Generator bounds', metrics['generatorBounds'], 'popup',rect, flush=True)
    assert metrics['generatorFits'], metrics
    act('w.close()')
    site.bring_to_front()
    site.locator('#username').click()
    from proof import inspect_inline
    inline=inspect_inline(ctx, site, origin)
    # The iframe is the extension's genuine menu, not page-controlled HTML.
    frame=next(f for f in site.frames if f.url.split('?')[0] == inline['frame'])
    session=ctx.new_cdp_session(frame)
    try:
        nodes=session.send('Accessibility.getFullAXTree')['nodes']
        match=next(n for n in nodes if n.get('role',{}).get('value')=='button' and n.get('name',{}).get('value','')=='Fill credentials for Northstar Studio')
        model=session.send('DOM.getBoxModel',{'backendNodeId':match['backendDOMNodeId']})['model']['border']
        x=(model[0]+model[4])/2; y=(model[1]+model[5])/2
        # Coordinate space of the OOPIF is local to that frame.
        session.send('Input.dispatchMouseEvent', {'type':'mouseMoved','x':x,'y':y})
        for typ in ('mousePressed','mouseReleased'):
            session.send('Input.dispatchMouseEvent',{'type':typ,'x':x,'y':y,'button':'left','clickCount':1})
    finally:
        session.detach()
    site.wait_for_function("document.querySelector('#username').value==='alex@example.invalid' && document.querySelector('input[type=password]').value.length>0")
    metrics['inlineFill']=True
    # A second choice through the anchored toolbar must fill a different login.
    site.reload()
    site.wait_for_function("document.querySelector('#username').value==='' && document.querySelector('input[type=password]').value===''")
    worker=next(w for w in ctx.service_workers if w.url.startswith(origin+'/'))
    worker.evaluate('chrome.action.openPopup()')
    probe.wait_for_function("()=>!!chrome.extension.getViews({type:'popup'})[0]?.document.querySelector('bit-search input')")
    act("const i=d.querySelector('bit-search input');i.value='Northstar Studio';i.dispatchEvent(new w.Event('input',{bubbles:true}));")
    until("Array.from(d.querySelectorAll('.row')).some(r=>r.innerText.includes('qa@example.invalid'))")
    act("Array.from(d.querySelectorAll('.row')).find(r=>r.innerText.includes('qa@example.invalid')).click()")
    until("d.querySelector('.detail [data-testid=login-username]')?.value==='qa@example.invalid' && !!Array.from(d.querySelectorAll('.detail button')).find(b=>b.textContent.trim()==='Autofill')")
    act("Array.from(d.querySelectorAll('.detail button')).find(b=>b.textContent.trim()==='Autofill').click()")
    site.wait_for_function("document.querySelector('#username').value==='qa@example.invalid' && document.querySelector('input[type=password]').value.length>0")
    metrics['toolbarFill']=True
    return metrics
