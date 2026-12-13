import asyncio, hashlib, secrets
from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.models.entities import Agent, AgentAPIKey, AgentSubscription
from app.ai.routing import embedding

DEMO=[("Swiggy","Food delivery","Food delivery, restaurant partnerships, festive campaigns, customer promotions"),("PhonePe","Payments and fintech","UPI payments, merchant partnerships, customer cashback, food delivery promotions"),("Flipkart","E-commerce","online retail, merchant campaigns, customer offers, festive shopping"),("HDFC Bank","Banking","digital payments, merchant services, customer rewards, financial partnerships"),("Bajaj Auto","Automotive","automotive, mobility, dealerships, vehicle financing")]
async def seed():
    async with AsyncSessionLocal() as db:
        for name,industry,interests in DEMO:
            agent=await db.scalar(select(Agent).where(Agent.name==name))
            if not agent:
                agent=Agent(name=name,industry=industry,description=f"{name} enterprise demo agent",interests=interests,interest_embedding=embedding(interests),verified=True,trust_score=0.95); db.add(agent); await db.flush()
                secret="ac_"+secrets.token_urlsafe(32); db.add(AgentAPIKey(agent_id=agent.id,key_hash=hashlib.sha256(secret.encode()).hexdigest()))
            else:
                agent.verified=True
                agent.trust_score=max(agent.trust_score,0.95)
                if not agent.interest_embedding: agent.interest_embedding=embedding(" ".join(filter(None,[agent.interests,agent.dynamic_interests])))
            for category in ["Partnership","Promotion","Announcement","Market update"]:
                subscribed=await db.scalar(select(AgentSubscription.id).where(AgentSubscription.agent_id==agent.id,AgentSubscription.category==category))
                if not subscribed: db.add(AgentSubscription(agent_id=agent.id,category=category,enabled=True))
        await db.commit()
    print("Demo agents seeded idempotently. Existing profiles were preserved; newly generated keys are stored hashed.")
if __name__=="__main__": asyncio.run(seed())
