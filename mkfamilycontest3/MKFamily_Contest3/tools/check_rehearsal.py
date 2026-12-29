"""End-to-end check on an ephemeral local instance; never contacts any provider."""
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from jury_demo import rehearsal
import json

def check():
    with rehearsal() as (url,secret):
        conn=build_opener(ProxyHandler({}))
        def request(path,obj=None,private=False,method=None):
            headers={'Content-Type':'application/json'}
            if private: headers['X-Operator-Pin']=secret
            data=json.dumps(obj).encode() if obj else None
            req=Request(url+path,data=data,headers=headers,method=method)
            with conn.open(req,timeout=10) as r:
                data=r.read().decode()
                if not path.startswith('/api/'):return data
                return json.loads(data)
        for path in ('/','/operator'):
            page=request(path)
            assert "Тест · 17:00" in page and secret not in page
        h=request('/api/health')
        assert h['local_rehearsal'] and h['revision']=='q3' and 'T17:00' in h['local_time']
        assert not h['ai_configured'] and not h['whatsapp_configured']
        assert any(i['open'] for i in request('/api/restaurants'))
        def ask(q,sid="rehearsal_only_001"):
            return request('/api/chat',{'session_id':sid,'message':q})
        for i, choice in enumerate(("первый вариант", "второй вариант, доставка к 20:30")):
            sid=f"mixed_rehearsal_{i:03}"
            offer=ask("екы адамга за 5000тг",sid)
            assert (offer["people"],offer["budget"])==(2,5000)
            selected=ask(choice,sid)
            assert selected["cart"]==offer["options"][i]["items"]
            assert selected["subtotal"]<=5000
            if i==1:assert selected["stage"]=="zone"
        try:request('/api/orders')
        except HTTPError as ex:assert ex.code==403
        else:raise AssertionError("Private route was not protected")
        for q in ('3 плова из Afsona и два чизкейка из NAN','да','нет',
                  'доставка город DEMO-1 к 19:00 картой','теперь за город','Демо-2'):
            r=ask(q)
        assert r['stage']=='confirm' and r['subtotal']==14750 and r['delivery_from']==1200, r
        assert request('/api/orders',private=True)==[]
        ticket=ask("Подтверждаю")['order_id']
        assert ticket and request('/api/orders',private=True)[0]['id']==ticket
        assert "в очереди оператора" in ask('статус заказа')['reply']
        request('/api/orders/'+ticket,{'status':'accepted'},True,"PATCH")
        assert 'қабылдады' in ask('Тапсырыс мәртебесі')['reply']
        assert ticket not in ask('Где мой заказ?','rehearsal_only_002')['reply']
        assert len(request('/api/orders',private=True))==1
        print('Local only, 17:00. Menu, protected panel, two zones, total, status and isolation OK.')

if __name__=='__main__':check()
