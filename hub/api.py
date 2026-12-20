from typing import Literal
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field
import store
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
class Client(BaseModel):
    app:Literal["livermore","rhenium"]
    device_id:str=Field(min_length=8,max_length=200)
    app_version:str=Field(default='1.0',max_length=60)
class Activation(Client):
    key:str=Field(min_length=1,max_length=220)
class Verify(Client):
    session:str=Field(min_length=32,max_length=128)
@app.exception_handler(store.Denied)
async def rejected(request,exc):
    return JSONResponse(status_code=403,content={'detail':str(exc)},headers={'Cache-Control':'no-store'})
@app.get('/license-api/v1/health')
def health():
    with store.tx() as db:db.execute('SELECT id FROM licenses LIMIT 1')
    return dict(ok=True,public_key=store.public())
@app.post('/license-api/v1/activate')
def activate(v:Activation):
    return store.grant(v.app,v.device_id,v.app_version,key=v.key)
@app.post('/license-api/v1/verify')
def verify(v:Verify):
    return store.grant(v.app,v.device_id,v.app_version,session=v.session)

