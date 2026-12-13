from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy import text
from app.core.config import settings
from app.db.session import engine
from app.api.routes import router

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()

app = FastAPI(title=settings.app_name, description="Event-driven B2B agent network with explainable relevance routing", version="0.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True, allow_methods=["GET","POST","PATCH","OPTIONS"], allow_headers=["Content-Type","Authorization","X-Agent-Key","X-AgentConnect-Timestamp","X-AgentConnect-Signature","X-AgentConnect-Event-ID"])
app.include_router(router, prefix="/api")

@app.get("/")
async def root(): return {"application":settings.app_name,"version":"0.2.0","docs":"/docs"}

@app.get("/health")
async def health():
    checks={"database":"healthy","redis":"healthy"}
    try:
        async with engine.connect() as c: await c.execute(text("SELECT 1"))
    except Exception: checks["database"]="unavailable"
    r=Redis.from_url(settings.redis_url)
    try: await r.ping()
    except Exception: checks["redis"]="unavailable"
    finally: await r.aclose()
    return {"status":"healthy" if all(v=="healthy" for v in checks.values()) else "degraded","services":checks}
