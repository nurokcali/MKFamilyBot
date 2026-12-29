"""Interactive local rehearsal. Testing clock, disposable SQLite, no outgoing APIs.

Run as its own Python process. Never use as a public server.
"""
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
import time
from unittest.mock import patch
import sys
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


@contextmanager
def rehearsal():
    """Runs only on loopback. No host secrets or external provider hooks."""
    with TemporaryDirectory() as folder, patch.dict(os.environ, {
        "ORDER_DB":str(Path(folder)/"local.sqlite3"),"OPERATOR_PIN":secrets.token_hex(10),
        "META_ACCESS_TOKEN":"","META_APP_SECRET":"","META_VERIFY_TOKEN":"",
        "META_GRAPH_VERSION":"","META_PHONE_NUMBER_ID":"",
        "OPENAI_API_KEY":"","TWILIO_AUTH_TOKEN":"","TWILIO_WEBHOOK_URL":"",
        "TWILIO_ACCOUNT_SID":"","ENABLE_WHATSAPP_VOICE":"false","DELIVERY_HOURS_MODE":"common"
    }):
        if 'app' in sys.modules:
            raise RuntimeError("Start tools/jury_demo.py in a separate Python process.")
        import app
        test_time=app.aktobe_now().replace(hour=17,minute=0,second=0,microsecond=0)
        app.bot.clock=app.aktobe_now=lambda:test_time
        app.app.state.local_rehearsal=True
        cfg=uvicorn.Config(app.app,host="127.0.0.1",port=0,access_log=False,log_level="error")
        server=uvicorn.Server(cfg)
        from threading import Thread
        t=Thread(target=server.run,daemon=True)
        t.start()
        try:
            for _ in range(300):
                if server.started:break
                time.sleep(.05)
            if not server.started:
                raise RuntimeError("Local server failed to start")
            port=server.servers[0].sockets[0].getsockname()[1]
            yield f"http://127.0.0.1:{port}",os.environ['OPERATOR_PIN']
        finally:
            server.should_exit=True
            t.join(6)


if __name__=='__main__':
    with rehearsal() as (url,pin):
        print("Локальная репетиция, тестовое время в Актобе — 17:00.")
        print("Внешние каналы и оплаты выключены. Используйте DEMO-1 или DEMO-2.")
        print("Чат",url)
        print("Панель оператора",url+"/operator")
        print("Временный PIN для этой панели (не показывайте в видео)",pin)
        print("После остановки по Ctrl+C временная очередь удаляется.",flush=True)
        try:
            while True:time.sleep(.5)
        except KeyboardInterrupt:pass
