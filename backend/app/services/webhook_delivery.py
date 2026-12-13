"""Bounded, asynchronous signed webhook delivery for queued notifications."""
import asyncio
import json
import time
import uuid
import httpx
from sqlalchemy import select
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.entities import Agent, Notification, NotificationAttempt, Post
from app.services.webhook_signing import webhook_signature

async def deliver_post_notifications(post_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(Notification, Agent, Post)
            .join(Agent, Notification.agent_id == Agent.id)
            .join(Post, Notification.post_id == Post.id)
            .where(Notification.post_id == post_id, Notification.status == "queued")
        )).all()
        for notification, agent, post in rows:
            if not agent.webhook_url:
                notification.status = "in_app"
                db.add(NotificationAttempt(notification_id=notification.id, status="in_app", detail="No webhook URL configured; notification is available in-app."))
                await db.commit()
                continue

            event_id = str(notification.id)
            payload = {
                "id": event_id,
                "type": "notification.created",
                "created_at": int(time.time()),
                "data": {
                    "post_id": str(post.id), "title": post.title, "content": post.content,
                    "category": post.category, "publisher": str(post.agent_id),
                    "recipient": str(agent.id), "relevance_score": notification.relevance_score,
                },
            }
            body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            final_status = "failed"
            async with httpx.AsyncClient(timeout=settings.webhook_timeout_seconds, follow_redirects=False) as client:
                for attempt_no in range(1, settings.webhook_max_attempts + 1):
                    timestamp = str(int(time.time()))
                    signature = webhook_signature(timestamp, body)
                    detail = ""
                    try:
                        response = await client.post(agent.webhook_url, content=body, headers={
                            "Content-Type": "application/json",
                            "X-AgentConnect-Timestamp": timestamp,
                            "X-AgentConnect-Signature": signature,
                            "X-AgentConnect-Event-ID": event_id,
                        })
                        if 200 <= response.status_code < 300:
                            final_status = "delivered"
                            detail = f"HTTP {response.status_code}"
                        else:
                            detail = f"HTTP {response.status_code}: {response.text[:300]}"
                    except httpx.HTTPError as exc:
                        detail = f"{type(exc).__name__}: {str(exc)[:300]}"

                    db.add(NotificationAttempt(notification_id=notification.id, status="success" if final_status == "delivered" else "failed", detail=f"Attempt {attempt_no}/{settings.webhook_max_attempts}: {detail}"))
                    notification.status = final_status if final_status == "delivered" else "retrying"
                    await db.commit()
                    if final_status == "delivered":
                        break
                    if attempt_no < settings.webhook_max_attempts:
                        await asyncio.sleep(min(settings.webhook_backoff_seconds * (2 ** (attempt_no - 1)), 10))

            notification.status = final_status
            await db.commit()
