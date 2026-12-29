"""FastAPI app: shared web chat, WhatsApp via Meta or Twilio, protected operator panel."""
import meta_whatsapp
import os, uuid, hmac, hashlib, base64, threading, statistics, re
from collections import OrderedDict
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks, Query
from fastapi.responses import FileResponse, Response, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from catalog import load_catalog, RESTAURANTS, aktobe_now
from engine import Bot
from store import OrderStore
from ai import configured, transcribe, safe_intent_text
from voice import download_twilio_media, send_whatsapp

BASE=Path(__file__).resolve().parent
load_dotenv(BASE/".env")
CATALOG=load_catalog(BASE/"data/menu.json")
STORE=OrderStore(os.getenv("ORDER_DB",str(BASE/"runtime/orders.sqlite3")))
bot=Bot(CATALOG,STORE.save)
bot.lookup=STORE.lookup;bot.remember=STORE.remember;bot.read_status=STORE.status
app=FastAPI(title="MK Family · Smart Order 6.5",docs_url=None,redoc_url=None)
meta_whatsapp.install(app,bot)
TWILIO_CACHE=OrderedDict();TWILIO_LOCK=threading.RLock()
app.mount("/static",StaticFiles(directory=BASE/"static"),name="static")
import asyncio,time
from collections import deque
from fastapi.responses import JSONResponse
buckets=OrderedDict()
locks=[asyncio.Lock() for _ in range(128)]
@app.middleware("http")
async def limits(req,call_next):
    path=req.url.path
    group="operator" if path.startswith(("/api/orders","/api/analytics")) else path
    cap={"/api/chat":90,"/api/voice":6,"operator":45}.get(group)
    if cap:
        key=(req.client.host if req.client else "unknown",group)
        now=time.monotonic()
        q=buckets.setdefault(key,deque())
        buckets.move_to_end(key)
        if len(buckets)>4096:buckets.popitem(last=False)
        while q and now-q[0]>=60:q.popleft()
        if len(q)>=cap:return JSONResponse({"detail":"Повторите через минуту"},429)
        q.append(now)
    return await call_next(req)
class ChatBody(BaseModel):
    session_id: str=Field(min_length=16,max_length=128,pattern=r"^[a-zA-Z0-9_-]+$")
    message: str=Field(min_length=1,max_length=1200)
class StatusBody(BaseModel):
    status:str

def site_page(name):
    page=BASE/"static"/name
    if getattr(app.state,"local_rehearsal",False):
        # Only the isolated loopback demo activates a test clock. No URL or chat command does.
        return HTMLResponse(page.read_text(encoding="utf-8").replace(
            '<small>Smart Order 6.5 · Q</small>' if name=="index.html" else '<small>Business Intelligence 6.5</small>',
            '<small style="color:#983207;font-weight:700">Тест · 17:00 · Ақтөбе</small>'))
    return FileResponse(page)

@app.get("/")
def index():return site_page("index.html")
@app.get("/operator")
def operator():return site_page("operator.html")
@app.get("/api/health")
def health():
    twilio=bool(os.getenv("TWILIO_AUTH_TOKEN") and os.getenv("TWILIO_WEBHOOK_URL"))
    meta=meta_whatsapp.configured()
    return {"status":"ok","menu_items":len(CATALOG),"restaurants":len(RESTAURANTS),"version":"6.5","build":"contest","revision":"q3","local_rehearsal":getattr(app.state,"local_rehearsal",False),"ai_configured":configured(),"voice_configured":configured(),"whatsapp_configured":twilio or meta,"twilio_configured":twilio,"meta_configured":meta,"local_time":aktobe_now().isoformat()}
@app.get("/api/restaurants")
def restaurants():
    now=aktobe_now()
    return [{"name":r.name,"cuisine":r.cuisine,"open":bool(r.available(now)),"locations":[{"address":a,"opens":f"{b//60:02d}:{b%60:02d}","closes":f"{c//60:02d}:{c%60:02d}"} for a,b,c in r.locations]} for r in RESTAURANTS]
@app.post("/api/chat")
def chat(body:ChatBody):return bot.respond("web:"+body.session_id,body.message)
@app.post("/api/voice")
async def web_voice(req:Request,session_id:str=Query(min_length=16,max_length=128,pattern=r"^[a-zA-Z0-9_-]+$")):
    if not configured():raise HTTPException(503,"Сначала подключите API ИИ.")
    if req.headers.get("x-demo-voice-consent")!="yes":raise HTTPException(400,"Требуется согласие на передачу тестовой записи провайдеру ИИ.")
    data=bytearray()
    async for chunk in req.stream():
        data.extend(chunk)
        if len(data)>5_000_000:raise HTTPException(413,"Максимум 5 МБ.")
    import asyncio
    try:text=await asyncio.to_thread(transcribe,bytes(data),req.headers.get("content-type",""))
    except (ValueError,OSError,RuntimeError,KeyError):raise HTTPException(502,"Распознавание речи не удалось. Отправьте текст или проверьте API.")
    if not safe_intent_text(text):raise HTTPException(400,"В тестовой записи обнаружены контактные или личные данные. Используйте только вымышленные данные.")
    # Return transcript for confirmation. It has not modified the cart.
    return {"transcript":text}

def authorized(req):
    secret=os.getenv("OPERATOR_PIN","").strip()
    if len(secret)<16 or secret=="demo-change-me" or not secret.isascii() or not hmac.compare_digest(req.headers.get("x-operator-pin","").encode(),secret.encode()):raise HTTPException(403,"Неверный PIN или панель не настроена.")
@app.get("/api/orders")
def orders(req:Request):
    authorized(req);return STORE.list()
@app.get("/api/analytics")
def analytics(req:Request):
    authorized(req)
    with bot.lock:
        return {**STORE.analytics(),"popular":bot.popular.most_common(10),"missing":bot.missing.most_common(10),
                "messages":bot.metrics["messages"],"ai_messages":bot.metrics["ai_messages"],
                "average_response_ms":round(statistics.mean(bot.response_ms)) if bot.response_ms else 0,
                "recommended":bot.recommended.most_common(),"chosen":bot.chosen.most_common()}
@app.patch("/api/orders/{order_id}")
def update_order(order_id:str,body:StatusBody,req:Request):
    authorized(req)
    if not STORE.update(order_id,body.status):raise HTTPException(404,"Заказ или статус не найден.")
    return {"ok":True}
def twiml(text):
    # Divide long responses at line boundaries; no truncated item/total if possible.
    parts=[];buf=""
    for line in text.splitlines():
        while len(line)>1500:
            parts.append(line[:1500]);line=line[1500:]
        if len(buf)+len(line)+1>1500:
            parts.append(buf);buf=""
        buf+=(("\n" if buf else "")+line)
    if buf:parts.append(buf)
    return "<Response>"+"".join("<Message>"+escape(p)+"</Message>" for p in parts)+"</Response>"
def process_voice(sid,sender,from_,media_url,ctype):
    try:
        transcript=download_twilio_media(media_url,ctype)
        if not safe_intent_text(transcript):reply="Используйте только вымышленные тестовые данные, без контактов и адресов."
        else:
            # At intake, a voice request can directly trigger recommendations. During cart
            # selection or checkout, do not act on uncertain speech; require typed confirmation.
            with bot.lock:
                stage=bot.session(sid).stage
            if stage in ("intake","people","budget"):
                result=bot.respond(sid,transcript)
                reply="Распознано: "+transcript+"\n\n"+result["reply"]
            else:
                reply="Распознано: "+transcript+"\nПроверьте и отправьте эту фразу текстом. Голосовое не подтверждает заказ автоматически."
    except (ValueError,OSError,RuntimeError,KeyError):reply="Не получилось распознать тестовое голосовое. Отправьте сообщение текстом."
    try:send_whatsapp(sender,from_,reply)
    except (OSError,ValueError):pass
@app.post("/whatsapp")
async def whatsapp(req:Request,background_tasks:BackgroundTasks):
    # Twilio official signature validation for the precise public webhook URL.
    # Never accept unauthenticated webhooks when publicly deployed.
    token=os.getenv("TWILIO_AUTH_TOKEN","").strip()
    url=os.getenv("TWILIO_WEBHOOK_URL","").strip()
    if not token or not url:raise HTTPException(503,"WhatsApp Sandbox not configured")
    body=(await req.body()).decode("utf-8",errors="replace")
    if len(body)>100000:raise HTTPException(413)
    form=dict(parse_qsl(body,keep_blank_values=True))
    signed=url+"".join(k+form[k] for k in sorted(form))
    expected=base64.b64encode(hmac.new(token.encode(),signed.encode(),hashlib.sha1).digest()).decode()
    if not hmac.compare_digest(expected,req.headers.get("x-twilio-signature","")):raise HTTPException(403)
    sender=form.get("From","")
    if not sender.startswith("whatsapp:"):raise HTTPException(400)
    # No real number persisted or logged. Stable only inside this sandbox instance.
    sid="wa:"+hmac.new(token.encode(),sender.encode(),hashlib.sha256).hexdigest()
    mid=form.get("MessageSid","")
    async with locks[hash(mid or sid)%len(locks)]:
        return await handle_signed(form,mid,sid,sender,background_tasks)

async def handle_signed(form,mid,sid,sender,background_tasks):
    # Retries must not change an already-confirmed order or process voice twice.
    if mid:
        with TWILIO_LOCK:
            cached=TWILIO_CACHE.get(mid)
        if cached:return Response(cached,media_type="application/xml")
    msg=form.get("Body","").strip()
    ctype=form.get("MediaContentType0","").lower()
    if ctype.startswith("audio/") or ctype=="application/ogg":
        if not (configured() and os.getenv("TWILIO_ACCOUNT_SID")):
            reply="Голосовой режим не настроен. Напишите запрос текстом. Мәтін жіберіңіз."
        elif os.getenv("ENABLE_WHATSAPP_VOICE","").lower()!="true":
            reply="Голосовые сообщения в тестовом режиме отключены. Для тестовой записи администратор должен отдельно включить функцию."
        else:
            background_tasks.add_task(process_voice,sid,sender,form.get("To",""),form.get("MediaUrl0",""),ctype)
            reply="Получил тестовое голосовое. Распознаю запись и пришлю ответ. Подтверждение заказа — только текстом."
    elif not msg:
        reply="Пожалуйста, отправьте текст. Мәтін жіберіңіз."
    else:
        import asyncio
        result=await asyncio.to_thread(bot.respond,sid,msg)
        reply=result["reply"]
    xml=twiml(reply)
    if mid:
        with TWILIO_LOCK:
            TWILIO_CACHE[mid]=xml
            while len(TWILIO_CACHE)>1000:TWILIO_CACHE.popitem(last=False)
    return Response(xml,media_type="application/xml")
