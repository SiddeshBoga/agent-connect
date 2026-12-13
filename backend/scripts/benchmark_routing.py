"""Measure routing stages against the current local PostgreSQL dataset."""
import asyncio
import statistics
import time
from sqlalchemy import select
from app.ai.routing import embedding, score_pair, model_status
from app.db.session import AsyncSessionLocal
from app.models.entities import Agent

def report(samples):
    ordered=sorted(samples)
    return {"runs":len(samples),"mean_ms":round(statistics.mean(samples),2),"p95_ms":round(ordered[int(.95*(len(ordered)-1))],2)}

async def main(rounds=10):
    text="Diwali food delivery cashback partnership for UPI customers"
    vector=embedding(text)
    embedding_ms=[]
    for _ in range(rounds):
        start=time.perf_counter(); embedding(text); embedding_ms.append((time.perf_counter()-start)*1000)

    async with AsyncSessionLocal() as db:
        query_agent=await db.scalar(select(Agent).where(Agent.interest_embedding.is_not(None)).limit(1))
        if not query_agent:
            raise RuntimeError("No agent interest vectors found. Run the migration and seed script first.")
        vector_query=(select(Agent.id).where(Agent.active.is_(True),Agent.verified.is_(True),Agent.interest_embedding.is_not(None))
                      .order_by(Agent.interest_embedding.cosine_distance(vector)).limit(50))
        retrieval_ms=[]; reranking_ms=[]; combined_ms=[]
        for _ in range(rounds):
            start=time.perf_counter()
            ids=(await db.scalars(vector_query)).all()
            retrieval_ms.append((time.perf_counter()-start)*1000)
            candidates=(await db.scalars(select(Agent).where(Agent.id.in_(ids)))).all() if ids else []
            start=time.perf_counter()
            for agent in candidates:
                score_pair(text," ".join(filter(None,[agent.interests,agent.dynamic_interests])))
            reranking_ms.append((time.perf_counter()-start)*1000)
            combined_ms.append(retrieval_ms[-1]+reranking_ms[-1])
    print({
        "model_status":model_status(),"candidate_count_last_round":len(ids),
        "embedding":report(embedding_ms),"vector_retrieval":report(retrieval_ms),
        "reranking_current_top_candidates":report(reranking_ms),
        "retrieval_plus_reranking":report(combined_ms),
        "note":"Measurements describe this local dataset and hardware only; they are not scale or latency guarantees.",
    })

if __name__=="__main__": asyncio.run(main())
