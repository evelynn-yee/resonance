import base64, asyncio, shutil
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,Response,FileResponse
from .engine import *
from .workshop import *
from .bench import summary

class Work(Model):
    stage:Literal['read','synthesis','bench','calibration','draft','critique']
    ids:list[str]=Field(default_factory=list,max_length=250)
    rev:str|None=None
    force:bool=False

def web():
    done=threading.Event()
    live={'error':False}

    def worker():
        while not done.is_set():
            try:
                if not step(app.state.store):done.wait(.35)
            except Exception:
                live['error']=True
                break

    @asynccontextmanager
    async def lifespan(app):
        key=os.getenv('OWNER_PASSWORD','')
        check(len(key)>=16 and key.isascii() and key.isprintable(),'Set a printable 16+ character owner password')
        app.state.auth=b'Basic '+base64.b64encode(('owner:'+key).encode())
        app.state.store=Store(Path(os.getenv('DATA_DIR','/data')),Path(os.getenv('CONFIG_DIR','/config')))
        with app.state.store.tx() as r: recover(r)
        done.clear()
        thread=threading.Thread(target=worker,daemon=True)
        thread.start()
        yield
        done.set()
        thread.join(timeout=2)

    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    @app.middleware('http')
    async def access(req,call_next):
        if req.url.path not in ('/health/live','/health/ready'):
            if not secrets.compare_digest(req.headers.get('Authorization','').encode(),app.state.auth):
                return Response(status_code=401,headers={'WWW-Authenticate':'Basic realm="Distillery"'})
            if req.method!='GET' and (req.headers.get('X-Distillery')!='1' or req.headers.get('sec-fetch-site')=='cross-site'):
                return Response(status_code=403)
        res=await call_next(req)
        res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
          'Content-Security-Policy':"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return res

    @app.get('/health/live')
    def health():return {'live':True}
    @app.get('/health/ready')
    def ready():
        try:
            with app.state.store.tx() as r:r.settings()
            ok=not live['error'] and shutil.disk_usage(app.state.store.file).free>1024*1024
        except Exception:ok=False
        return JSONResponse({'ready':ok},status_code=200 if ok else 503)
    assets=Path(__file__).parent/'static'
    @app.get('/')
    def home():return FileResponse(assets/'index.html')
    @app.get('/assets/{name}')
    def asset(name:str):
        if name not in ['app.js','style.css']:return Response(status_code=404)
        return FileResponse(assets/name)
    @app.get('/api/state')
    def state():
        with app.state.store.tx() as r:
            d={k:r.all(k) for k in ('source','unit','profile','job','example','bundle')}
            for j in d['job']:j.pop('items',None)
            return dict(**d,calibration=summary(d['job']),settings=r.settings(),cloud=os.getenv('ENABLE_OPENAI')=='yes',
               local=bool(os.getenv('LLAMA_ORIGIN')),disk=shutil.disk_usage(app.state.store.file).free,
               version='0.7.1',worker=not live['error'],schemas={k:schema(k) for k in STAGES})
    @app.get('/api/passage/{i}')
    def text(i:str):
        with app.state.store.tx() as r:
            u=r.get('unit',i)
            check(not u['withdrawn'],'Withdrawn')
            return {'text':r.text(u)}
    @app.exception_handler(Invalid)
    async def invalid(req,exc):return JSONResponse({'error':str(exc)},status_code=400)

    def action(op,d):
        if op=='models':return models()
        with app.state.store.tx() as r:
            if op=='sample':return ingest(r,demo())
            if op in ('inspect','import'):
                return ingest(r,Source(**d),op=='inspect')
            if op=='profile':return save_profile(r,Profile(**d))
            if op=='activate':
                check(type(d['stages'])==list,'Select stages')
                activate(r,d['id'],d['stages'])
            elif op in ('plan','queue'):
                token=d.pop('token',None)
                work=Work(**d)
                check(work.stage in ('bench','calibration') or not work.rev,'Use the pinned profile')
                check(not work.force or work.ids,'Select specific inputs for reinterpretation')
                q=plan(r,**work.model_dump())
                if op=='plan':return q
                return {'run':queue(r,q,token)}
            elif op=='review':review(r,Review(**d))
            elif op=='withdraw':withdraw(r,d['id'])
            elif op=='sync':return sync(r,Feed(**d))
            elif op=='export':
                return Response(bundle(r,d['ids']),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="distillery-dataset.zip"'})
            elif op in ('pause','resume'):r.put('setting',r.settings()|{'paused':op=='pause'})
            elif op=='cancel':
                j=r.get('job',d['id'])
                check(j['state']=='queued','Already started')
                r.put('job',j|{'state':'cancelled'})
            else:raise Invalid('Unknown action')
            return {'ok':True}

    @app.post('/api/{op}')
    async def api(op:str,request:Request):
        try:
            buf=bytearray()
            async for chunk in request.stream():
                check(len(buf)+len(chunk)<=1500000,'Request too large')
                buf.extend(chunk)
            d=json.loads(buf)
            check(isinstance(d,dict),'Expected an object')
            return await asyncio.to_thread(action,op,d)
        except ValidationError as e:
            raise Invalid('Check fields: '+', '.join('.'.join(map(str,a['loc']))[:60] for a in e.errors()[:5]))
        except (TypeError,ValueError,KeyError,RecursionError,sqlite3.ProgrammingError):
            raise Invalid('Invalid request or field')
    return app

app=web()
