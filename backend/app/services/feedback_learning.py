from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.ai.routing import embedding
from app.models.entities import Agent, AgentFeedback, Post

def learned_categories(original_interests: str, current_dynamic: str, feedback_rows) -> str:
    tallies={}
    for kind,category in feedback_rows:
        positive,negative=tallies.get(category,(0,0))
        if kind in {"relevant","commented"}: positive+=1
        elif kind in {"irrelevant","ignored"}: negative+=1
        tallies[category]=(positive,negative)
    original=original_interests.casefold()
    dynamic={part.strip() for part in current_dynamic.split(";") if part.strip()}
    for category,(positive,negative) in tallies.items():
        if positive>=3 and positive>=negative+2 and category.casefold() not in original:
            dynamic.add(category)
        elif negative>=3 and negative>=positive+2:
            dynamic.discard(category)
    return "; ".join(sorted(dynamic))

async def update_dynamic_interests(db: AsyncSession, agent: Agent) -> None:
    rows=(await db.execute(
        select(AgentFeedback.kind,Post.category)
        .join(Post,AgentFeedback.post_id==Post.id)
        .where(AgentFeedback.agent_id==agent.id,AgentFeedback.kind.in_(["relevant","irrelevant","ignored","commented"]))
    )).all()
    agent.dynamic_interests=learned_categories(agent.interests,agent.dynamic_interests,rows)
    agent.interest_embedding=embedding(" ".join(filter(None,[agent.interests,agent.dynamic_interests])))
