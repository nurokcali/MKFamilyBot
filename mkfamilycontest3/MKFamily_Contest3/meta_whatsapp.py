"""Optional WhatsApp Cloud API text adapter for the single-worker demo.

Only signed notifications addressed to the configured phone ID reach the bot.
No customer numbers or message bodies in application logs. For a production
rollout replace the per-process retry cache with a transactional durable outbox.
"""
from collections import OrderedDict
import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request as Outbound, build_opener

from fastapi import HTTPException, Request
from fastapi.responses import PlainTextResponse


log = logging.getLogger("uvicorn.error")
PATH = "/whatsapp/meta"


def env(key):
    return os.getenv("META_"+key, "").strip()


def configured():
    return bool(env("VERIFY_TOKEN") and env("APP_SECRET") and env("ACCESS_TOKEN")
                and re.fullmatch(r"[0-9]+",env("PHONE_NUMBER_ID"))
                and re.fullmatch(r"v[0-9]{1,3}\.[0-9]+",env("GRAPH_VERSION")))


class HideChallenge(logging.Filter):
    """Uvicorn's access logger normally includes the token in the GET query."""
    def filter(self, record):
        args = record.args
        if isinstance(args,tuple) and len(args)==5 and str(args[2]).startswith(PATH+"?"):
            record.args = (*args[:2],PATH,*args[3:])
        return True


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def post_text(recipient, text):
    url = f"https://graph.facebook.com/{env('GRAPH_VERSION')}/{env('PHONE_NUMBER_ID')}/messages"
    body = dict(messaging_product="whatsapp",to=recipient,type="text",text={"body":text})
    request = Outbound(url,data=json.dumps(body).encode(),headers={
        "Content-Type":"application/json", "Authorization":"Bearer "+env("ACCESS_TOKEN")})
    try:
        with build_opener(NoRedirect).open(request,timeout=6) as response:
            result=json.load(response)
            return bool(result.get("messages",[{}])[0].get("id"))
    except HTTPError as exc:
        log.warning("Meta refused outgoing reply (HTTP %d)",exc.code)
    except (OSError, ValueError, AttributeError, IndexError, KeyError, TypeError):
        log.warning("Meta reply could not be verified")
    return False


def chunks(text):
    while len(text)>3500:
        n=text.rfind("\n",0,3500)
        if n<=0:n=3500
        yield text[:n]
        text=text[n:].lstrip("\n")
    if text:yield text


def notifications(payload):
    if payload.get("object")!="whatsapp_business_account":
        return
    for entry in payload.get("entry",[]):
        for change in entry.get("changes",[]):
            value=change.get("value",{})
            if change.get("field")!="messages" or value.get("metadata",{}).get("phone_number_id")!=env("PHONE_NUMBER_ID"):
                continue
            for report in value.get("statuses",[]):
                if report.get("status")=="failed":
                    log.warning("Meta reported delivery failure")
            for msg in value.get("messages",[]):
                sender,mid=msg.get("from"),msg.get("id")
                if not (isinstance(mid,str) and mid and isinstance(sender,str) and re.fullmatch("[0-9]{5,16}",sender)):
                    continue
                text=msg.get("text",{}).get("body","") if msg.get("type")=="text" else ""
                yield sender,mid,text if isinstance(text,str) else ""


def install(app, bot):
    logging.getLogger("uvicorn.access").addFilter(HideChallenge())
    # Lock per conversation, including delivery. Retry a failed POST using the
    # cached unsent reply, without applying the message to the cart twice.
    mutexes=[asyncio.Lock() for _ in range(128)]
    cache=OrderedDict()

    @app.get(PATH)
    async def challenge(req: Request):
        data=req.query_params
        token=env("VERIFY_TOKEN")
        if not token:
            raise HTTPException(503,"Meta verification is not configured")
        if (data.get("hub.mode")!="subscribe" or not data.get("hub.challenge")
                or not hmac.compare_digest(data.get("hub.verify_token","").encode(),token.encode())):
            raise HTTPException(403,"Verification failed")
        return PlainTextResponse(data["hub.challenge"])

    @app.post(PATH)
    async def receive(req: Request):
        if not configured():
            raise HTTPException(503,"Meta is not configured")
        raw=bytearray()
        async for block in req.stream():
            raw.extend(block)
            if len(raw)>1_000_000:raise HTTPException(413)
        secret=env("APP_SECRET").encode()
        expected="sha256="+hmac.new(secret,raw,hashlib.sha256).hexdigest()
        signature=req.headers.get("x-hub-signature-256","")
        if not hmac.compare_digest(signature.encode(),expected.encode()):
            raise HTTPException(403,"Invalid signature")
        try:
            events=list(notifications(json.loads(raw)))
        except (TypeError, ValueError, AttributeError, RecursionError):
            raise HTTPException(400,"Invalid payload") from None
        for sender,mid,body in events:
            sid="meta:"+hmac.new(secret,sender.encode(),hashlib.sha256).hexdigest()
            key=(sid,hashlib.sha256(mid.encode()).digest())
            async with mutexes[hash(sid)%len(mutexes)]:
                if key not in cache:
                    if not body.strip() or len(body)>1200:
                        answer="Напишите текстом до 1200 символов. Мәтінді 1200 таңбаға дейін жазыңыз."
                    else:
                        result=await asyncio.to_thread(bot.respond,sid,body)
                        answer=result["reply"]
                        buttons=result.get("quick_replies",[])
                        if buttons:
                            answer+="\n\n"+" · ".join(buttons)
                    cache[key]=list(chunks(answer))
                    while len(cache)>2048:cache.popitem(last=False)
                unsent=cache[key]
                while unsent:
                    if not await asyncio.to_thread(post_text,sender,unsent[0]):
                        raise HTTPException(502,"Reply not accepted by Meta")
                    unsent.pop(0)
        return {"ok":True}
