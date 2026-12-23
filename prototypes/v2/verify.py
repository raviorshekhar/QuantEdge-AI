from pathlib import Path
import json,socket,subprocess,tempfile,time,base64,struct,os,http.client
browser="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
pageurl=Path("prototypes/v2/index.html").resolve().as_uri()
dest=Path("docs/v2/screens")
dest.mkdir(parents=True,exist_ok=True)
errors=[]
with tempfile.TemporaryDirectory(dir='/private/tmp') as td:
 root=Path(td)
 proc=subprocess.Popen([browser,'--headless=new','--disable-background-networking','--no-first-run','--disable-default-apps','--disable-sync','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--user-data-dir='+str(root/'profile'),'--remote-debugging-port=0','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  dev=root/'profile/DevToolsActivePort'
  for _ in range(200):
   if dev.exists():break
   time.sleep(.05)
  port=int(dev.read_text().splitlines()[0])
  h=http.client.HTTPConnection('127.0.0.1',port);h.request('GET','/json/list')
  page=next(p for p in json.loads(h.getresponse().read()) if p['type']=='page')
  s=socket.create_connection(('127.0.0.1',port),timeout=12)
  path='/devtools/page/'+page['id']
  s.sendall(f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n'.encode())
  r=s.makefile('rb')
  assert b'101' in r.readline()
  while r.readline()!=b'\r\n':pass
  def cmd(method,**params):
   b=json.dumps(dict(id=1,method=method,params=params)).encode()
   mask=os.urandom(4)
   s.sendall(b'\x81'+(bytes([128+len(b)]) if len(b)<126 else b'\xfe'+struct.pack('!H',len(b)))+mask+bytes(v^mask[i%4] for i,v in enumerate(b)))
   while True:
    l=r.read(2)[1]&127
    n=int.from_bytes(r.read(8 if l==127 else 2),'big') if l>=126 else l
    x=json.loads(r.read(n))
    if x.get("method")=="Runtime.exceptionThrown":errors.append(x['params']['exceptionDetails']['exception']['description'])
    if x.get("method")=="Log.entryAdded" and x['params']['entry']['level']=='error':errors.append(x['params']['entry']['text'])
    if x.get("method")=="Network.requestWillBeSent" and not x["params"]["request"]["url"].startswith("file:"): errors.append("nonfile request")
    if x.get('id')==1:return x['result']
  def js(expression):
   a=cmd('Runtime.evaluate',expression=expression,returnByValue=True,awaitPromise=True)
   assert 'exceptionDetails' not in a,a
   return a['result'].get('value')
  def click(selector,f=.5,justmove=False):
   x,y=js(f"""(()=>{{const el=document.querySelector({json.dumps(selector)});el.scrollIntoView({{block:'center'}});const r=el.getBoundingClientRect();return [r.x+r.width*{f},r.y+r.height/2]}})()""")
   cmd('Input.dispatchMouseEvent',type='mouseMoved',x=x,y=y)
   if not justmove:
    for ev in ['mousePressed','mouseReleased']:
     cmd('Input.dispatchMouseEvent',type=ev,x=x,y=y,button='left',clickCount=1)
   time.sleep(.1)
  for domain in ['Runtime','Network','Log','Page']:
   cmd(domain+'.enable')
  cmd("Network.setBlockedURLs",urls=["http://*","https://*","ws://*","wss://*"])
  for w,h,suffix in [(1440,1000,''),(390,844,'-mobile')]:
   cmd('Emulation.setDeviceMetricsOverride',width=w,height=h,deviceScaleFactor=1,mobile=bool(suffix))
   cmd('Page.navigate',url='about:blank')
   time.sleep(.1)
   cmd('Page.navigate',url=pageurl+'#terminal')
   time.sleep(.4)
   for k in ['terminal','flow','lab']:
    if k!='terminal':
     click(f'#concepts a[href="#{k}"]')
     time.sleep(.25)
    cmd('Input.dispatchMouseEvent',type='mouseMoved',x=2,y=1)
    js('scrollTo(0,0)')
    time.sleep(.12)
    assert js('location.hash')=='#'+k
    metrics=js("[document.documentElement.scrollWidth, document.documentElement.scrollHeight, performance.getEntriesByType('navigation')[0].loadEventEnd,document.querySelectorAll('*').length]")
    intervals=js("new Promise(done=>{let t=[]; function frame(now){t.push(now); if(t.length==13)done(t.slice(1).map((v,i)=>Math.round(v-t[i]))); else requestAnimationFrame(frame)} requestAnimationFrame(frame)})")
    print(k,suffix,metrics,'12-frame median/max (ms)',sorted(intervals)[6],max(intervals),errors,flush=True)
    (dest/(k+suffix+'.png')).write_bytes(base64.b64decode(cmd('Page.captureScreenshot',format='png',captureBeyondViewport=True,clip=dict(x=0,y=0,width=w,height=metrics[1],scale=1))['data']))
    assert metrics[0]<=w
    if k=='terminal':
     count='document.querySelectorAll("#chart svg rect").length'
     before=js(count)
     click('[aria-label="Zoom in"]')
     assert js(count)<before
     click('#chart svg',.3,True)
     assert js('document.querySelectorAll("#chart svg g line").length')>=2
    if k=='flow':
     click('.node[data-key="1-0"]')
     assert js("document.querySelector('.node[data-key=\"1-0\"]').getAttribute('aria-pressed')")=='true'
     assert js("document.querySelector('#flowMap span').textContent").startswith("Banking")
     click('[aria-label="Pause ribbon animation"]')
     assert js("!!document.querySelector('[aria-label=\"Play ribbon animation\"]')")
    if k=='lab':
     before=js("document.querySelector('#range').value")
     click('#range',.22)
     assert js("document.querySelector('#range').value")!=before
     before=js("document.querySelector('#answer').textContent")
     click('.question + .question')
     assert js("document.querySelector('#answer').textContent")!=before
   click('#draw')
   assert 'Drawdown' in js('document.querySelector("#cursor").textContent')
   click('#reset')
   click('#play')
   time.sleep(.5)
   click('#play')
   assert int(js('document.querySelector("#range").value'))>0
   click('#rail a[href="#edge"]')
   time.sleep(.12)
   js("document.querySelector('#filter').value='Missed';document.querySelector('#filter').dispatchEvent(new Event('change'))")
   assert js("document.querySelectorAll('tbody tr').length")==1
   click('td button')
   assert js('document.querySelector("dialog").open')
   click('#close')
   click('#rail a[href="#journal"]')
   time.sleep(.12)
   click('td button')
   assert 'Simulated trade' in js('document.querySelector("dialog").innerText')
   click('#close')
   click('#rail a[href="#terminal"]')
   time.sleep(.15)
   for i in [1,2,3,0]:
    js(f"document.querySelector('#feed').selectedIndex={i};document.querySelector('#feed').dispatchEvent(new Event('change'))")
    assert js('!!document.querySelector("#chart")')==(i<2)
  assert not errors, errors
 finally:
  proc.terminate()
  proc.wait(timeout=5)
