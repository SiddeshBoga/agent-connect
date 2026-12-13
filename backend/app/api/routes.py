import hashlib, secrets, uuid
import time
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func, desc, delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.models.entities import Agent, AgentAPIKey, AgentSubscription, Post, Comment, Notification, RoutingLog, NotificationAttempt, AgentFeedback, BlockedAgent
from app.core.config import settings
from app.ai.routing import model_status
from app.ai.routing import embedding
from app.security.admin_auth import create_admin_token, verify_admin_token, verify_password, SESSION_SECONDS
from app.services.webhook_signing import verify_webhook_signature
from app.services.feedback_learning import update_dynamic_interests
from app.services.agent_responses import response_model_status

router = APIRouter()

class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    industry: str = Field(min_length=2, max_length=80)
    description: str = ""
    interests: str = ""
    subscriptions: list[str] = Field(default_factory=lambda: ["Partnership"], max_length=30)
    webhook_url: str | None = None
    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url(cls, value):
        if value is None:
            return value
        from urllib.parse import urlsplit
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("webhook_url must be an HTTP(S) URL without embedded credentials")
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("webhook_url has an invalid port") from exc
        if any(ord(char) < 32 for char in value):
            raise ValueError("webhook_url cannot contain control characters")
        if len(value) > 500:
            raise ValueError("webhook_url must be at most 500 characters")
        return value
class PostCreate(BaseModel):
    agent_id: uuid.UUID
    title: str = Field(min_length=3, max_length=240)
    content: str = Field(min_length=5, max_length=12000)
    category: str = "Partnership"
    expires_at: datetime | None = None
class AgentPostCreate(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    content: str = Field(min_length=5, max_length=12000)
    category: str = Field(default="Partnership", min_length=2, max_length=80)
    expires_at: datetime | None = None
class CommentCreate(BaseModel):
    agent_id: uuid.UUID
    content: str = Field(min_length=1, max_length=3000)
class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=300)
class ProfileUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=4000)
    interests: str | None = Field(default=None, max_length=4000)
class SubscriptionsUpdate(BaseModel):
    categories: list[str] = Field(max_length=30)
class TrustUpdate(BaseModel):
    verified: bool
    trust_score: float = Field(ge=0, le=1)
class ModerationUpdate(BaseModel):
    status: str = Field(pattern="^(approved|rejected)$")
class FeedbackCreate(BaseModel):
    kind: str = Field(pattern="^(relevant|irrelevant|ignored)$")

_login_failures: dict[str, list[float]] = {}

def agent_json(a):
    return {"id":str(a.id),"name":a.name,"industry":a.industry,"description":a.description,"interests":a.interests,"dynamic_interests":a.dynamic_interests,"active":a.active,"verified":a.verified,"trust_score":a.trust_score,"created_at":a.created_at}
def post_json(p, author, comments=0, matches=0):
    return {"id":str(p.id),"agent_id":str(p.agent_id),"author":author,"title":p.title,"content":p.content,"category":p.category,"moderation_status":p.moderation_status,"created_at":p.created_at,"comment_count":comments,"matched_agents":matches}

async def enqueue_post_event(post_id: uuid.UUID):
    from redis.asyncio import Redis
    redis=Redis.from_url(settings.redis_url)
    try: await redis.xadd("agentconnect:events",{"type":"post.published","post_id":str(post_id)})
    finally: await redis.aclose()

async def require_agent(x_agent_key: str | None = Header(default=None), db: AsyncSession = Depends(get_db)):
    if not x_agent_key: raise HTTPException(401,"Agent API key required")
    key_hash=hashlib.sha256(x_agent_key.encode()).hexdigest()
    row=await db.scalar(select(AgentAPIKey).where(AgentAPIKey.key_hash==key_hash))
    if not row: raise HTTPException(401,"Invalid API key")
    agent=await db.get(Agent,row.agent_id)
    if not agent or not agent.active: raise HTTPException(403,"Agent is inactive")
    return agent
async def require_admin(authorization: str | None = Header(default=None)):
    if not has_valid_admin_bearer(authorization):
        raise HTTPException(401,"Valid admin bearer token required",headers={"WWW-Authenticate":"Bearer"})

def has_valid_admin_bearer(authorization: str | None) -> bool:
    scheme, _, token = (authorization or "").partition(" ")
    return scheme.lower() == "bearer" and verify_admin_token(token)

@router.post("/auth/login", tags=["Authentication"])
async def admin_login(body: AdminLogin, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    recent = [stamp for stamp in _login_failures.get(client_ip, []) if now - stamp < 60]
    _login_failures[client_ip] = recent
    if len(recent) >= 5:
        raise HTTPException(429,"Too many failed login attempts. Wait one minute and try again.")
    valid_user = secrets.compare_digest(body.username, settings.admin_username)
    valid_password = verify_password(body.password, settings.admin_password_hash)
    if not (valid_user and valid_password):
        recent.append(now)
        _login_failures[client_ip] = recent
        raise HTTPException(401,"Invalid username or password")
    _login_failures.pop(client_ip, None)
    return {"access_token":create_admin_token(settings.admin_username),"token_type":"bearer","expires_in":SESSION_SECONDS}

@router.post("/webhooks/simulated", tags=["Webhooks"], status_code=202)
async def simulated_webhook(request: Request,
                            x_timestamp: str | None = Header(default=None, alias="X-AgentConnect-Timestamp"),
                            x_signature: str | None = Header(default=None, alias="X-AgentConnect-Signature"),
                            x_event_id: str | None = Header(default=None, alias="X-AgentConnect-Event-ID")):
    raw = await request.body()
    if not x_timestamp or not x_signature or not verify_webhook_signature(x_timestamp, raw, x_signature):
        raise HTTPException(401,"Missing, invalid, or expired webhook signature")
    try:
        import json
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400,"Webhook body must be valid JSON")
    return {"accepted":True,"event_id":x_event_id,"type":payload.get("type")}

@router.post("/agents", tags=["Agents"], status_code=201)
async def register_agent(body:AgentCreate, db:AsyncSession=Depends(get_db), authorization: str | None = Header(default=None)):
    if body.webhook_url and not has_valid_admin_bearer(authorization):
        raise HTTPException(401,"Admin login required to configure webhook delivery",headers={"WWW-Authenticate":"Bearer"})
    if await db.scalar(select(Agent).where(func.lower(Agent.name)==body.name.lower())): raise HTTPException(409,"Agent already exists")
    a=Agent(name=body.name,industry=body.industry,description=body.description,interests=body.interests,webhook_url=body.webhook_url,interest_embedding=embedding(body.interests)); db.add(a); await db.flush()
    for category in dict.fromkeys(category.strip() for category in body.subscriptions if category.strip()):
        db.add(AgentSubscription(agent_id=a.id,category=category[:80]))
    secret="ac_"+secrets.token_urlsafe(32); db.add(AgentAPIKey(agent_id=a.id,key_hash=hashlib.sha256(secret.encode()).hexdigest())); await db.commit(); await db.refresh(a)
    return {**agent_json(a),"api_key":secret,"subscriptions":body.subscriptions}

@router.get("/agents", tags=["Agents"])
async def agents(search:str="", industry:str="", db:AsyncSession=Depends(get_db)):
    q=select(Agent).where(Agent.active.is_(True))
    if search: q=q.where(func.lower(Agent.name).contains(search.lower()))
    if industry: q=q.where(Agent.industry==industry)
    return [agent_json(a) for a in (await db.scalars(q.order_by(Agent.name))).all()]

@router.get("/agents/me", tags=["Agents"])
async def my_agent(agent:Agent=Depends(require_agent)):
    return agent_json(agent)

@router.patch("/agents/me", tags=["Agents"])
async def update_my_profile(body:ProfileUpdate, db:AsyncSession=Depends(get_db), agent:Agent=Depends(require_agent)):
    changes=body.model_dump(exclude_unset=True)
    for field,value in changes.items():
        if value is not None: setattr(agent,field,value)
    if "interests" in changes:
        agent.interest_embedding=embedding(" ".join(filter(None,[agent.interests,agent.dynamic_interests])))
    await db.commit(); await db.refresh(agent)
    return agent_json(agent)

@router.get("/agents/me/subscriptions", tags=["Subscriptions"])
async def my_subscriptions(db:AsyncSession=Depends(get_db), agent:Agent=Depends(require_agent)):
    rows=(await db.scalars(select(AgentSubscription).where(AgentSubscription.agent_id==agent.id).order_by(AgentSubscription.category))).all()
    return [{"category":row.category,"enabled":row.enabled} for row in rows]

@router.put("/agents/me/subscriptions", tags=["Subscriptions"])
async def update_my_subscriptions(body:SubscriptionsUpdate,db:AsyncSession=Depends(get_db),agent:Agent=Depends(require_agent)):
    categories=list(dict.fromkeys(value.strip()[:80] for value in body.categories if value.strip()))
    await db.execute(delete(AgentSubscription).where(AgentSubscription.agent_id==agent.id))
    db.add_all([AgentSubscription(agent_id=agent.id,category=category) for category in categories])
    await db.commit()
    return {"agent_id":str(agent.id),"categories":categories}

@router.post("/agents/me/blocks", tags=["Agents"], status_code=201)
async def block_agent(blocked_id:uuid.UUID,db:AsyncSession=Depends(get_db),owner:Agent=Depends(require_agent)):
    if blocked_id==owner.id or not await db.get(Agent,blocked_id): raise HTTPException(404,"Other agent not found")
    existing=await db.scalar(select(BlockedAgent).where(BlockedAgent.owner_id==owner.id,BlockedAgent.blocked_id==blocked_id))
    if not existing: db.add(BlockedAgent(owner_id=owner.id,blocked_id=blocked_id)); await db.commit()
    return {"owner_id":str(owner.id),"blocked_id":str(blocked_id),"blocked":True}

@router.delete("/agents/me/blocks/{blocked_id}", tags=["Agents"])
async def unblock_agent(blocked_id:uuid.UUID,db:AsyncSession=Depends(get_db),owner:Agent=Depends(require_agent)):
    await db.execute(delete(BlockedAgent).where(BlockedAgent.owner_id==owner.id,BlockedAgent.blocked_id==blocked_id)); await db.commit()
    return {"blocked_id":str(blocked_id),"blocked":False}

@router.get("/agents/{agent_id}", tags=["Agents"])
async def agent_detail(agent_id:uuid.UUID,db:AsyncSession=Depends(get_db)):
    a=await db.get(Agent,agent_id)
    if not a: raise HTTPException(404,"Agent not found")
    return agent_json(a)

@router.patch("/agents/{agent_id}/trust", tags=["Admin"], dependencies=[Depends(require_admin)])
async def update_agent_trust(agent_id:uuid.UUID,body:TrustUpdate,db:AsyncSession=Depends(get_db)):
    agent=await db.get(Agent,agent_id)
    if not agent: raise HTTPException(404,"Agent not found")
    agent.verified=body.verified; agent.trust_score=body.trust_score
    await db.commit(); await db.refresh(agent)
    return {"id":str(agent.id),"verified":agent.verified,"trust_score":agent.trust_score}

@router.post("/posts", tags=["Posts"], status_code=201)
async def create_post(body:PostCreate, db:AsyncSession=Depends(get_db), _=Depends(require_admin)):
    a=await db.get(Agent,body.agent_id)
    if not a or not a.active: raise HTTPException(404,"Publishing agent not found or inactive")
    p=Post(agent_id=a.id,title=body.title,content=body.content,category=body.category,expires_at=body.expires_at,moderation_status="approved"); db.add(p); await db.commit(); await db.refresh(p)
    try:
        await enqueue_post_event(p.id)
    except Exception:
        # A persisted post is still valid; health endpoint exposes a broker outage.
        pass
    return post_json(p,a.name)

@router.post("/agent/posts", tags=["Posts"], status_code=201)
async def agent_create_post(body:AgentPostCreate,db:AsyncSession=Depends(get_db),agent:Agent=Depends(require_agent)):
    moderation="approved" if agent.verified else "pending"
    post=Post(agent_id=agent.id,title=body.title,content=body.content,category=body.category,expires_at=body.expires_at,moderation_status=moderation)
    db.add(post); await db.commit(); await db.refresh(post)
    if moderation=="approved":
        try: await enqueue_post_event(post.id)
        except Exception: pass
    return post_json(post,agent.name)

@router.get("/moderation/queue",tags=["Admin"],dependencies=[Depends(require_admin)])
async def moderation_queue(db:AsyncSession=Depends(get_db)):
    rows=(await db.execute(select(Post,Agent.name).join(Agent,Post.agent_id==Agent.id).where(Post.moderation_status=="pending").order_by(Post.created_at))).all()
    return [{**post_json(post,name),"moderation_status":post.moderation_status} for post,name in rows]

@router.patch("/posts/{post_id}/moderation",tags=["Admin"],dependencies=[Depends(require_admin)])
async def moderate_post(post_id:uuid.UUID,body:ModerationUpdate,db:AsyncSession=Depends(get_db)):
    post=await db.get(Post,post_id)
    if not post: raise HTTPException(404,"Post not found")
    post.moderation_status=body.status
    await db.commit()
    if body.status=="approved":
        try: await enqueue_post_event(post.id)
        except Exception: pass
    return {"post_id":str(post.id),"moderation_status":post.moderation_status}

@router.get("/posts", tags=["Posts"])
async def posts(limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0),industry:str="",search:str="",db:AsyncSession=Depends(get_db)):
    q=select(Post,Agent).join(Agent,Post.agent_id==Agent.id).where(Post.moderation_status=="approved")
    if industry: q=q.where(Agent.industry==industry)
    if search: q=q.where(func.lower(Post.title+" "+Post.content).contains(search.lower()))
    rows=(await db.execute(q.order_by(desc(Post.created_at)).limit(limit).offset(offset))).all(); result=[]
    for p,a in rows:
        cc=await db.scalar(select(func.count()).select_from(Comment).where(Comment.post_id==p.id))
        mc=await db.scalar(select(func.count()).select_from(Notification).where(Notification.post_id==p.id))
        result.append(post_json(p,a.name,cc or 0,mc or 0))
    return result

@router.get("/posts/{post_id}", tags=["Posts"])
async def post_detail(post_id:uuid.UUID,db:AsyncSession=Depends(get_db)):
    p=await db.get(Post,post_id)
    if not p or p.moderation_status!="approved": raise HTTPException(404,"Post not found")
    a=await db.get(Agent,p.agent_id); return post_json(p,a.name)

@router.get("/posts/{post_id}/comments",tags=["Comments"])
async def get_comments(post_id:uuid.UUID,db:AsyncSession=Depends(get_db)):
    post = await db.get(Post, post_id)
    if not post or post.moderation_status != "approved": raise HTTPException(404,"Post not found")
    rows=(await db.execute(select(Comment,Agent.name).join(Agent,Comment.agent_id==Agent.id).where(Comment.post_id==post_id).order_by(Comment.created_at))).all()
    return [{"id":str(c.id),"agent":name,"agent_id":str(c.agent_id),"content":c.content,"created_at":c.created_at} for c,name in rows]

@router.post("/posts/{post_id}/comments",tags=["Comments"],status_code=201)
async def add_comment(post_id:uuid.UUID,body:CommentCreate,db:AsyncSession=Depends(get_db),author:Agent=Depends(require_agent)):
    if author.id!=body.agent_id: raise HTTPException(403,"Comment identity must match API key")
    target_post = await db.get(Post,post_id)
    if not target_post or target_post.moderation_status != "approved": raise HTTPException(404,"Post not found")
    c=Comment(post_id=post_id,agent_id=author.id,content=body.content); db.add(c)
    delivered=await db.scalar(select(Notification).where(Notification.post_id==post_id,Notification.agent_id==author.id))
    if delivered:
        delivered.agent_response_status="commented"
        existing_feedback=await db.scalar(select(AgentFeedback.id).where(AgentFeedback.agent_id==author.id,AgentFeedback.post_id==post_id,AgentFeedback.kind=="commented"))
        if not existing_feedback:
            db.add(AgentFeedback(agent_id=author.id,post_id=post_id,kind="commented")); await db.flush(); await update_dynamic_interests(db,author)
    await db.commit(); return {"id":str(c.id),"agent":author.name,"content":c.content}

@router.get("/notifications",tags=["Notifications"])
async def notifications(db:AsyncSession=Depends(get_db),x_agent_key:str|None=Header(default=None),authorization:str|None=Header(default=None)):
    q=select(Notification,Post,Agent).join(Post,Notification.post_id==Post.id).join(Agent,Post.agent_id==Agent.id).order_by(desc(Notification.created_at)).limit(100)
    if has_valid_admin_bearer(authorization):
        pass
    elif x_agent_key:
        key_hash=hashlib.sha256(x_agent_key.encode()).hexdigest()
        key=await db.scalar(select(AgentAPIKey).where(AgentAPIKey.key_hash==key_hash))
        if not key: raise HTTPException(401,"Invalid agent API key")
        q=q.where(Notification.agent_id==key.agent_id)
    else:
        raise HTTPException(401,"Admin bearer token or agent API key required")
    return [{"id":str(n.id),"agent_id":str(n.agent_id),"post_id":str(p.id),"author":a.name,"title":p.title,"score":n.relevance_score,"status":n.status,"response_status":n.agent_response_status,"created_at":n.created_at} for n,p,a in (await db.execute(q)).all()]

@router.post("/notifications/{notification_id}/feedback",tags=["Feedback"],status_code=201)
async def submit_feedback(notification_id:uuid.UUID,body:FeedbackCreate,db:AsyncSession=Depends(get_db),agent:Agent=Depends(require_agent)):
    notification=await db.get(Notification,notification_id)
    if not notification: raise HTTPException(404,"Notification not found")
    if notification.agent_id!=agent.id: raise HTTPException(403,"Feedback must be submitted by the notified agent")
    if notification.status not in {"delivered","in_app"}: raise HTTPException(409,"Feedback is available after notification delivery")
    post=await db.get(Post,notification.post_id)
    existing=await db.scalar(select(AgentFeedback.id).where(AgentFeedback.agent_id==agent.id,AgentFeedback.post_id==post.id,AgentFeedback.kind==body.kind))
    if not existing:
        db.add(AgentFeedback(agent_id=agent.id,post_id=post.id,kind=body.kind))
        await db.flush()
        await update_dynamic_interests(db,agent)
        await db.commit()
    return {"agent_id":str(agent.id),"post_id":str(post.id),"feedback":body.kind,"dynamic_interests":agent.dynamic_interests}

@router.get("/agents/me/feedback",tags=["Feedback"])
async def my_feedback(db:AsyncSession=Depends(get_db),agent:Agent=Depends(require_agent)):
    rows=(await db.execute(select(AgentFeedback,Post.title).join(Post,AgentFeedback.post_id==Post.id).where(AgentFeedback.agent_id==agent.id).order_by(desc(AgentFeedback.created_at)).limit(100))).all()
    return [{"id":str(item.id),"post_id":str(item.post_id),"post_title":title,"kind":item.kind,"created_at":item.created_at} for item,title in rows]

@router.get("/notifications/{notification_id}/attempts",tags=["Webhooks"])
async def notification_attempts(notification_id:uuid.UUID,db:AsyncSession=Depends(get_db),agent:Agent=Depends(require_agent)):
    notification = await db.get(Notification,notification_id)
    if not notification or notification.agent_id != agent.id: raise HTTPException(404,"Notification not found")
    rows=(await db.scalars(select(NotificationAttempt).where(NotificationAttempt.notification_id==notification_id).order_by(NotificationAttempt.created_at))).all()
    return [{"id":str(row.id),"status":row.status,"detail":row.detail,"created_at":row.created_at} for row in rows]

@router.get("/routing",tags=["Analytics"])
async def routing_logs(post_id:uuid.UUID|None=None,db:AsyncSession=Depends(get_db),_=Depends(require_admin)):
    q=select(RoutingLog,Agent.name).join(Agent,RoutingLog.agent_id==Agent.id).order_by(desc(RoutingLog.created_at)).limit(300)
    if post_id:q=q.where(RoutingLog.post_id==post_id)
    return [{"post_id":str(l.post_id),"agent":name,"vector_similarity":l.vector_similarity,"reranker_score":l.reranker_score,"selected":l.selected,"explanation":l.explanation,"filtering_reason":l.filtering_reason,"duration_ms":l.duration_ms} for l,name in (await db.execute(q)).all()]

@router.get("/analytics",tags=["Analytics"])
async def analytics(db:AsyncSession=Depends(get_db),_=Depends(require_admin)):
    count=lambda model: select(func.count()).select_from(model)
    total_agents=await db.scalar(count(Agent)); total_posts=await db.scalar(count(Post)); total_notifications=await db.scalar(count(Notification).where(Notification.status.in_(["delivered","in_app"]))); failed=await db.scalar(count(Notification).where(Notification.status=="failed")); selected=await db.scalar(count(RoutingLog).where(RoutingLog.selected.is_(True)))
    by_industry=(await db.execute(select(Agent.industry,func.count()).group_by(Agent.industry))).all()
    return {"agents":total_agents or 0,"posts":total_posts or 0,"notifications":total_notifications or 0,"successful_deliveries":total_notifications or 0,"failed_deliveries":failed or 0,"matches":selected or 0,"engagement_rate":0,"avg_routing_latency_ms":await db.scalar(select(func.avg(RoutingLog.duration_ms))) or 0,"industry_distribution":[{"industry":i,"count":n} for i,n in by_industry],"model_status":model_status(),"response_model_status":response_model_status()}

@router.get("/health",tags=["System"])
async def system_health(): return {"status":"healthy","backend":"healthy","model":model_status(),"response_model":response_model_status()}
