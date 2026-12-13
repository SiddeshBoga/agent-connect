"""Run with: python -m app.workers.routing_worker"""
import asyncio
from redis.asyncio import Redis
from app.core.config import settings
from app.services.router import route_post

async def main():
    r=Redis.from_url(settings.redis_url,decode_responses=True)
    stream="agentconnect:events"; group="routing-workers"; consumer="routing-1"
    try: await r.xgroup_create(stream,group,id="0",mkstream=True)
    except Exception as e:
        if "BUSYGROUP" not in str(e): raise
    while True:
        pending=await r.xautoclaim(stream,group,consumer,min_idle_time=60000,start_id="0-0",count=10)
        messages=pending[1] or []
        if not messages:
            result=await r.xreadgroup(group,consumer,{stream: ">"},count=10,block=5000)
            messages=result[0][1] if result else []
        for message_id, fields in messages:
            try:
                if fields.get("type")=="post.published": await route_post(fields["post_id"])
                await r.xack(stream,group,message_id)
            except Exception as exc:
                print(f"routing event failed {message_id}: {exc}")
                # Leave pending for recovery; after bounded delivery attempts dead-letter it.
                attempts=int(await r.hincrby("agentconnect:retries",message_id,1))
                if attempts>=5:
                    await r.xadd("agentconnect:dead-letter",{"source_id":message_id,"error":str(exc)[:500]}); await r.xack(stream,group,message_id)

if __name__=="__main__": asyncio.run(main())
