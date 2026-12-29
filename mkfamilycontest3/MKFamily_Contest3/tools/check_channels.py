"""Local loopback smoke test for the website, queue and two WhatsApp adapters.
Run this as a standalone script. No accounts, real numbers, network provider or
.env credentials required. All outbound WhatsApp sends are simulated.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
from xml.etree import ElementTree as ET
from unittest.mock import patch
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
local=build_opener(ProxyHandler({}))
MOCK_SENDER="00000000000"
ASIAN="Сәлем! Хочу что-нибудь азиатское, нас двое, до 7 000 ₸"
LOW="Нас 6 человек, хотим бешбармак до 15 000 ₸"


@contextmanager
def sandbox():
    with TemporaryDirectory() as td, patch.dict(os.environ,{
        "ORDER_DB":str(Path(td)/"test.sqlite3"), "OPERATOR_PIN":secrets.token_hex(12),
        "TWILIO_AUTH_TOKEN":secrets.token_hex(16), "TWILIO_WEBHOOK_URL":"",
        "TWILIO_ACCOUNT_SID":"", "OPENAI_API_KEY":"", "ENABLE_WHATSAPP_VOICE":"false",
        "DELIVERY_HOURS_MODE":"common","META_VERIFY_TOKEN":secrets.token_hex(12),
        "META_PHONE_NUMBER_ID":"123456789", "META_GRAPH_VERSION":"v0.0",
        "META_APP_SECRET":secrets.token_hex(16), "META_ACCESS_TOKEN":"mock-only"}):
        import app
        # The test clock also drives the public schedule and restaurant badges.
        app.bot.clock=lambda:datetime(2026,12,27,17,0,tzinfo=timezone(timedelta(hours=5)))
        app.aktobe_now=app.bot.clock
        server=uvicorn.Server(uvicorn.Config(app.app,host="127.0.0.1",port=0,log_level="error",access_log=False))
        thread=Thread(target=server.run,daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:break
                time.sleep(.05)
            if not server.started:raise RuntimeError("Test server failed to start")
            port=server.servers[0].sockets[0].getsockname()[1]
            root=f"http://127.0.0.1:{port}"
            os.environ["TWILIO_WEBHOOK_URL"]=root+"/whatsapp"
            with patch.object(app.meta_whatsapp,"post_text",return_value=True) as mock_send:
                yield root,mock_send
        finally:
            server.should_exit=True
            thread.join(5)


def run(root,send):
    env=os.environ
    def req(path,body=None,headers=None,expected=200,method=None):
        request=Request(root+path,data=body,headers=headers or {},method=method)
        try:
            with local.open(request,timeout=12) as resp:
                status,data=resp.status,resp.read().decode()
        except HTTPError as exc:
            status,data=exc.code,exc.read().decode()
        assert status==expected,(path.split("?")[0],status,expected,data[:150])
        return data

    def web(text):
        data=json.dumps(dict(session_id="demo_local_channel_65",message=text)).encode()
        return json.loads(req("/api/chat",data,{"Content-Type":"application/json"}))

    def twilio(text,mid):
        form={"MessageSid":mid,"From":"whatsapp:+"+MOCK_SENDER,"Body":text}
        payload=env["TWILIO_WEBHOOK_URL"]+"".join(k+form[k] for k in sorted(form))
        sig=hmac.new(env["TWILIO_AUTH_TOKEN"].encode(),payload.encode(),hashlib.sha1).digest()
        headers={"X-Twilio-Signature":base64.b64encode(sig).decode()}
        data=urlencode(form).encode()
        xml=req("/whatsapp",data,headers)
        assert xml==req("/whatsapp",data,headers)
        return "\n".join(x.text for x in ET.fromstring(xml))

    def meta(text,mid,*,sign=True,expected=200,status=False,other=False):
        num="3" if other else env["META_PHONE_NUMBER_ID"]
        value={"metadata":{"phone_number_id":num}}
        if status:value["statuses"]=[{"status":"read","id":mid}]
        else:value["messages"]=[{"id":mid,"from":MOCK_SENDER,"type":"text","text":{"body":text}}]
        payload={"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":value}]}]}
        data=json.dumps(payload,ensure_ascii=False).encode()
        headers={"Content-Type":"application/json"}
        if sign:headers["X-Hub-Signature-256"]="sha256="+hmac.new(env["META_APP_SECRET"].encode(),data,hashlib.sha256).hexdigest()
        req("/whatsapp/meta",data,headers,expected)

    health=json.loads(req("/api/health"))
    assert health["version"]=="6.5" and health["menu_items"]==763 and health["restaurants"]==8
    assert health["meta_configured"] and health["twilio_configured"] and not health["ai_configured"]
    assert "Smart Order 6.5" in req("/") and "awaiting_budget" in req("/static/chat.js?v=65")
    assert len(json.loads(req("/api/restaurants")))==8
    assert "6.5" in req("/operator")
    pin={"x-operator-pin":env["OPERATOR_PIN"]}
    req("/api/orders",expected=403)
    req("/whatsapp",b"",expected=403)
    q="/whatsapp/meta?hub.mode=subscribe&hub.challenge=12345&hub.verify_token="
    req(q+"wrong",expected=403)
    assert req(q+env["META_VERIFY_TOKEN"])=="12345"
    meta("invalid","z",sign=False,expected=403)
    meta("","s",status=True)
    meta("wrong phone","t",other=True)
    assert not send.called
    print("Health, static files, access checks, challenge and delivery notifications OK")

    for j,(text,want) in enumerate([
        ("какие заведегния у вас есть?","8 заведений"),("какой адрес у ваших заведений","67, 1 этаж"),
        ("новйй заказ","Начнём новый заказ"),("сусындар тізімін берші","Сусындар"),
        ("коктейль","Единорог"),("милкшейк","Карамелька"),("жаңа тапсырыс","Жаңа тапсырыс"),
        ("таксимнен цезарь берші , сосын сусынға милкшейк бар ма?","милкшейк жоқ"),
        ("басқа вариант бар ма","Taksim Fast Food"),("русский","русском"),("новый заказ","новый заказ"),
        (LOW,"29 940"),("увеличить","До какой суммы"),("увеличить бюджет","цифрами"),
        ("+15000","30 000"),("1","29 940"),("самовывоз","60 минут"),("19:00","картой"),
        ("наличными","Подтвердить")]):
        tid="tw"+str(j)
        answer=twilio(text,tid)
        r=web(text)
        assert want in answer and want in r["reply"],(text,answer,r["reply"])
    assert not json.loads(req("/api/orders",headers=pin))
    assert "очередь" in twilio("да","twConfirm")
    assert web("да")["stage"]=="done"
    assert len(json.loads(req("/api/orders",headers=pin)))==2
    print("Web chat and signed Twilio XML responses, two separate pickup orders and duplicate callbacks OK")

    for j,(text,want) in enumerate([(ASIAN,"5 980"),("А без острого?","неострые"),
            ("Ок, доставка к 19:00","по городу"),("город","7 170"),("Добавить за 7 170 ₸","бесплатная"),
            ("DEMO-1","19:00"),("картой","Подтвердить"),("да","очередь")]):
        mid="wa"+str(j)
        if text=="да":
            send.return_value=False
            meta(text,mid,expected=502)
            last=send.call_args
            send.return_value=True
        prev=send.call_count
        meta(text,mid)
        assert send.call_count==prev+1
        number,body=send.call_args.args
        assert number==MOCK_SENDER and want in body,body
        if text=="да":assert last==send.call_args
        meta(text,mid)
        assert send.call_count==prev+1
    orders=json.loads(req("/api/orders",headers=pin))
    assert len(orders)==3 and MOCK_SENDER not in str(orders)
    order=next(o for o in orders if o["method"]=="delivery")
    assert order["subtotal"]==7170 and order["delivery_from"]==0 and order["address"]=="DEMO-1"
    assert order["budget"]==7170 and order["people"]==2 and "mild" in order["review_codes"]
    assert json.loads(req("/api/analytics",headers=pin))["orders"]==3
    req("/api/orders/"+order["id"],b'{"status":"accepted"}',{**pin,"Content-Type":"application/json"},method="PATCH")
    assert json.loads(req("/api/analytics",headers=pin))["status"]["accepted"]==1
    meta("Статус заказа","meta-track")
    assert order['id'] in send.call_args.args[1] and "оператор принял" in send.call_args.args[1]
    mobile=twilio("Статус заказа","tw-track")
    browser=web("Статус заказа")
    assert browser["order_id"] not in mobile and order["id"] not in mobile
    assert "в очереди оператора" in mobile and "в очереди оператора" in browser["reply"]
    assert len(json.loads(req("/api/orders",headers=pin)))==3
    print("Signed Meta requests, mock send, retry without reordering, protected queue and tracking across three separate conversations OK")


if __name__=="__main__":
    if not __debug__:raise SystemExit("Run without -O")
    with sandbox() as args:
        run(*args)
