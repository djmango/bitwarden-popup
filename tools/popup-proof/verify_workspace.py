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
    # Exercise a second real layout: the page puts its submit button exactly
    # where the prompt was in the screenshot. The prompt must yield the spot.
    site.locator('form button').evaluate("b=>Object.assign(b.style,{position:'fixed',width:'240px',left:'50%',top:'12px',transform:'translateX(-50%)',margin:'0'})")
    site.locator('#username').click()
    from proof import inspect_inline, click_inline, wait_for_fill_completion
    shifted=inspect_inline(ctx, site, origin, prompt=True)
    assert abs(shifted['bounds']['x']+shifted['bounds']['width']/2-site.evaluate('innerWidth')/2)>20, shifted
    metrics['occupiedTopCenter']=shifted
    visible=shifted['matchedUsers'][0]
    label='Northstar Studio' if visible=='alex@example.invalid' else 'Northstar Studio · Sandbox'
    click_inline(ctx, site, origin, 'Fill credentials for '+label)
    site.wait_for_function("email=>document.querySelector('#username').value===email && document.querySelector('#password').value.length>0",arg=visible)
    metrics['inlineFill']=True
    # The unchanged toolbar also fills an explicitly selected login.
    wait_for_fill_completion(probe)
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
