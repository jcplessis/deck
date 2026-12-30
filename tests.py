# Tests du serveur, sans envoyer de vraies touches : a lancer sous Linux ou macOS (python3 tests.py)
import subprocess,time,json,urllib.request as U,urllib.error,ctypes,sys,os
sys.path.insert(0,'.');import server
assert ctypes.sizeof(server.INPUT)==40

p=subprocess.Popen([sys.executable,'server.py','--discret'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT);time.sleep(1.2)
tok=open('cle.txt').read();B='http://127.0.0.1:8765'
class N(U.HTTPRedirectHandler):
    def redirect_request(*a):return None
def r(path,d=None,h={},auth=True):
    h=dict(h)
    if auth:h['Cookie']='deck='+tok
    try:
        x=U.build_opener(N).open(U.Request(B+path,data=d and json.dumps(d).encode(),headers=h),timeout=5);return x.status,x.read()
    except urllib.error.HTTPError as e:return e.code,e.read()
X={'X-Deck':'1'}
def T(i,ph,**k):return r('/api/touche',{'id':i,'phase':ph},k.get('h',X),k.get('auth',True))[0]
try:
    assert r('/',auth=False)[0]==401;assert r('/?k=bad',auth=False)[0]==403;assert r('/?k='+tok,auth=False)[0]==303
    assert r('/')[0]==200;assert r('/icones/../cle.txt')[0]==404;assert r('/icones/..%2fcle.txt')[0]==404
    assert r('/pc.json',auth=False)[0]==200;assert r('/pc.json',auth=False,h={'Host':'evil.com:8765'})[0]==403
    c=r('/api/config')[1].decode();assert 'epicgames' not in c and 'brave.exe' not in c
    ks=[t for q in json.loads(c)['profils'] for s in q['sections'] for t in s['touches']]
    for t in ks: assert r('/icones/'+t['icone'])[0]==200,t
    assert T('ksp/etage','appui',auth=False)==401;assert T('ksp/etage','appui',h={})==401
    assert T('ksp/etage','appui')==200;assert T('nope','appui')==404;assert T('ksp/freins','appui')==400
    assert T('ksp/freins','maintien')==200;assert T('ksp/freins','relache')==200
    assert T('ksp/gazplus','maintien')==200;time.sleep(2.2)
    assert T('bureau/volplus','appui')==200
    print(len(ks),'touches OK')
finally:
    p.terminate();print(p.stdout.read().decode())
