"""MK Family sandbox only. Run uvicorn d360_app:app with one worker.
Set D360_API_KEY and D360_CONNECT=1 to point the sandbox at this demo.
Never log the callback URL. The sandbox has one fixed test recipient.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import os
from collections import OrderedDict
from urllib.request import Request as Outbound, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from fastapi import Request, BackgroundTasks, HTTPException
from app import app, bot

HOST = "https://mkfamilybot.onrender.com"
BASE = "https://waba-sandbox.360dialog.io/v1/"
PATH = "/whatsapp/360/"
KEY = os.getenv("D360_API_KEY", "").strip()
ACTIVE = bool(KEY and os.getenv("D360_CONNECT") == "1")
log = logging.getLogger("uvicorn.error")
seen = OrderedDict()
lock = asyncio.Lock()
state = "pending" if ACTIVE else "off"


def digest(value):
    return hmac.new(KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


class Hide(logging.Filter):
    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and PATH in str(args[2]):
            record.args = (*args[:2], PATH+"hidden", *args[3:])
        return True


logging.getLogger("uvicorn.access").addFilter(Hide())


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(endpoint, payload):
    try:
        req = Outbound(BASE + endpoint, data=json.dumps(payload).encode(),
                       headers={"Content-Type":"application/json", "D360-API-KEY":KEY})
        with build_opener(NoRedirect).open(req, timeout=7) as res:
            return res.status, json.loads(res.read() or b'{}')
    except HTTPError as exc:
        return exc.code, {}
    except (OSError, ValueError, UnicodeError):
        return 0, {}


@app.on_event("startup")
async def connect():
    global state
    if not ACTIVE:
        return
    url = HOST + PATH + digest("sandbox-callback-v1")
    code, data = await asyncio.to_thread(post, "configs/webhook", {"url":url})
    state = "registered" if code in (200,201) and isinstance(data,dict) and data.get("url",url)==url and not data.get("error") else "error"
    log.info("D360 webhook %s HTTP %d", state, code)


@app.get("/api/360/status")
def status360():
    return {"webhook":state}


def events(data):
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "messages":
                continue
            value = change.get("value", {})
            for report in value.get("statuses", []):
                s = report.get("status")
                if s in ("sent","delivered","read","failed"):
                    log.info("D360 delivery %s",s)
            for msg in value.get("messages", []):
                field = "to" if msg.get("from") else "recipient"
                dest = msg.get("from") or msg.get("from_user_id")
                mid = msg.get("id")
                if msg.get("type") != "text":
                    continue
                body = msg.get("text",{}).get("body")
                if not all(isinstance(v,str) and v.strip() for v in (dest,mid,body)):
                    continue
                body = body.strip()
                if body.upper() in ("START","NEW KEY") or len(body)>1200:
                    continue
                yield field,dest,mid,body


async def handle(batch):
    # Acknowledge first. No automatic resends on ambiguous errors: quota is limited.
    async with lock:
        for field,dest,mid,body in batch:
            token = digest("event:"+mid)
            if token in seen:
                continue
            seen[token] = True
            if len(seen)>512:
                seen.popitem(last=False)
            try:
                result = await asyncio.to_thread(bot.respond, "d360:"+digest("user:"+dest),body)
                answer = result["reply"].strip()
                if not answer:
                    continue
                if len(answer)>3800:
                    answer = answer[:3700].rsplit("\n",1)[0]+"\n… Уточните запрос / Сұрағыңызды нақтылаңыз."
                code,_ = await asyncio.to_thread(post,"messages",{
                    "messaging_product":"whatsapp", field:dest, "type":"text","text":{"body":answer}})
                log.info("D360 reply HTTP %d",code)
            except Exception:
                log.error("D360 processing failed")


@app.post(PATH+"{token}")
async def receive360(token:str, req:Request, background:BackgroundTasks):
    if not ACTIVE or not hmac.compare_digest(token.encode(),digest("sandbox-callback-v1").encode()):
        raise HTTPException(404)
    raw = bytearray()
    async for chunk in req.stream():
        raw.extend(chunk)
        if len(raw)>256000:
            raise HTTPException(413)
    try:
        batch = list(events(json.loads(raw)))
    except (ValueError, AttributeError, TypeError, RecursionError):
        raise HTTPException(400) from None
    if batch:
        background.add_task(handle,batch)
    return {"ok":True}
