import time
from datetime import datetime, timezone
from sqlalchemy import exists, select
from app.db.session import AsyncSessionLocal
from app.models.entities import Agent, AgentSubscription, BlockedAgent, Notification, Post, RoutingLog
from app.ai.routing import embedding, score_pair
from app.core.config import settings

async def route_post(post_id):
    started = time.perf_counter()
    async with AsyncSessionLocal() as db:
        post = await db.get(Post, post_id)
        if not post or post.moderation_status != "approved":
            return
        if post.expires_at and post.expires_at <= datetime.now(timezone.utc):
            return

        post_text = f"{post.title} {post.content}"
        post.embedding = embedding(post_text)
        blocked_ids = (await db.scalars(select(BlockedAgent.blocked_id).where(BlockedAgent.owner_id == post.agent_id))).all()
        publisher_blocked = exists(select(BlockedAgent.id).where(
            BlockedAgent.owner_id == Agent.id,
            BlockedAgent.blocked_id == post.agent_id,
        ))
        category_subscription = exists(select(AgentSubscription.id).where(
            AgentSubscription.agent_id == Agent.id,
            AgentSubscription.category == post.category,
            AgentSubscription.enabled.is_(True),
        ))
        vector_query = select(
            Agent, (1 - Agent.interest_embedding.cosine_distance(post.embedding)).label("similarity")
        ).where(
            Agent.active.is_(True), Agent.verified.is_(True), Agent.id != post.agent_id,
            Agent.id.not_in(blocked_ids or [post.agent_id]), Agent.interest_embedding.is_not(None),
            category_subscription, ~publisher_blocked,
        ).order_by(Agent.interest_embedding.cosine_distance(post.embedding)).limit(50)
        candidates = (await db.execute(vector_query)).all()

        ranked = []
        for agent, similarity in candidates:
            profile = " ".join(filter(None, [agent.interests, agent.dynamic_interests]))
            if not profile.strip():
                continue
            reranker_score = score_pair(post_text, profile)
            # Lower-trust verified agents receive a conservative score multiplier.
            trust_adjusted = reranker_score * (0.8 + 0.2 * max(0.0, min(1.0, agent.trust_score)))
            ranked.append((agent, float(similarity or 0), trust_adjusted, profile))

        selected = sorted(
            (row for row in ranked if row[2] >= settings.routing_threshold),
            key=lambda row: row[2], reverse=True,
        )[:5]
        selected_ids = {row[0].id for row in selected}
        for agent, similarity, score, profile in ranked:
            is_selected = agent.id in selected_ids
            explanation = (
                f"Matched against the declared interest profile: {profile[:240]}"
                if is_selected else "The post did not meet the configured relevance ranking cutoff."
            )
            db.add(RoutingLog(
                post_id=post.id, agent_id=agent.id, vector_similarity=similarity,
                reranker_score=score, selected=is_selected, explanation=explanation,
                filtering_reason="eligible" if is_selected else "below relevance cutoff",
                duration_ms=int((time.perf_counter() - started) * 1000),
            ))
            if is_selected and not await db.scalar(select(Notification.id).where(
                Notification.post_id == post.id, Notification.agent_id == agent.id,
            )):
                db.add(Notification(
                    post_id=post.id, agent_id=agent.id, status="queued", relevance_score=score,
                    agent_response_status="pending",
                ))
        await db.commit()

    # Delivery and response generation run in this independent worker, never in the API request.
    from app.services.webhook_delivery import deliver_post_notifications
    from app.services.agent_responses import respond_to_post_notifications
    await deliver_post_notifications(post_id)
    await respond_to_post_notifications(post_id)
