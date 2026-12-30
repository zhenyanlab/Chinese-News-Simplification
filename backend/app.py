"""中文新闻简化的 HTTP 接口。只监听本机，通过 SSH 转发使用。"""
import sys,threading,hashlib
from typing import Literal
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse,JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field
from dotenv import dotenv_values
import uvicorn
from .core import ROOT,prepare,protect,simplify,client,sentences
from .db import Store
from .local_model import add_comparison,predict
from . import reports
DIST=ROOT/'frontend'/'dist'
class Input(BaseModel):
    text:str=Field(min_length=1,max_length=1000)
    names:list[str]=Field(default_factory=list,max_length=20)
    model_config={"extra":"forbid"}
class Request(Input):
    compare:bool=False
    id:str=Field(pattern=r'^[0-9a-f]{32}$')
class Review(BaseModel):
    version:int=Field(ge=0)
    verdict:Literal['accepted','rejected','pending']
def create(store,ask,generate=predict,word_options=None):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])
    locks=[threading.Lock() for _ in range(32)]
    @app.middleware('http')
    async def private(request,call_next):
        if request.method!='GET' and (request.headers.get('content-type','').split(';')[0]!='application/json'
            or request.headers.get('sec-fetch-site')=='cross-site'):
            return JSONResponse({'detail':'请求来源或格式有误。'},403)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Frame-Options']='DENY'
        return response
    @app.exception_handler(RequestValidationError)
    async def invalid(req,exc):return JSONResponse({'detail':'请输入有效中文新闻与专名。'},422)
    @app.get('/')
    @app.get('/words')
    @app.get('/report')
    def page():return FileResponse(ROOT/'frontend'/'index.html')
    reports.routes(app,store)
    from .demand import routes as word_routes
    word_routes(app,store,**(word_options or {}))
    @app.get('/report.css')
    def report_css():return FileResponse(ROOT/'frontend'/'report.css')
    @app.get('/app.js')
    def js():return FileResponse(DIST/'app.js',media_type='application/javascript')
    @app.get('/style.css')
    def css():return FileResponse(ROOT/'frontend'/'style.css')
    @app.post('/api/check')
    def scan(data:Input):
        try:src=protect(prepare(data.text),data.names)
        except ValueError as e:raise HTTPException(422,str(e))
        return dict(segments=sentences(src))
    @app.get('/api/news')
    def history():return store.history()
    @app.post('/api/news')
    def run(data:Request):
        if ask is None:raise HTTPException(503,'当前服务仅启用本地查词，请访问 /words')
        scan(data)
        signature=hashlib.sha256(data.model_dump_json(exclude={'id'} if data.compare else {'id','compare'}).encode()).hexdigest()
        with locks[int(data.id[:2],16)%len(locks)]:
            existing=store.get(data.id)
            if existing:
                if existing.get('signature')!=signature:raise HTTPException(409,'请求编号重复，请重新提交。')
                return existing
            try:
                result=simplify(data.text,data.names,ask)
                if data.compare:add_comparison(result,generate)
            except (ValueError,RuntimeError) as e:raise HTTPException(502,str(e))
            store.insert(data.id,dict(**result,signature=signature))
            return store.get(data.id)
    @app.put('/api/news/{key}')
    def review(key:str,data:Review):
        try:store.review(key,data.version,data.verdict)
        except KeyError:raise HTTPException(404,'这条记录不存在。')
        except ValueError as e:raise HTTPException(409,str(e))
        return store.get(key)
    return app
if __name__=='__main__':
    s=Store()
    tunnel='--tunnel' in sys.argv
    supplied=sys.stdin.readline().strip() if tunnel else ''
    local='--words' in sys.argv
    ask=None if local else client(dotenv_values(s.env).get('DEEPSEEK_API_KEY') or supplied or ('' if tunnel else sys.stdin.readline().strip()))
    if local:
        from .demand import instance
        context=instance(s)
    else:context=s.server()
    with context:
        reports.schema(s)
        server=uvicorn.Server(uvicorn.Config(create(s,ask),host='127.0.0.1',port=8786 if local else 8785,access_log=False))
        if tunnel:
            def watch():
                sys.stdin.readline()
                server.should_exit=True
            threading.Thread(target=watch,daemon=True).start()
        server.run()
