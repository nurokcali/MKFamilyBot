"""Authenticated Twilio audio retrieval and test-only WhatsApp reply."""
import base64, os, re, urllib.request, urllib.parse
from ai import AUDIO_TYPES,transcribe

class SafeMediaRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parsed=urllib.parse.urlsplit(newurl)
        host=parsed.hostname or ""
        if parsed.scheme!="https" or not (host=="api.twilio.com" or host.endswith((".twiliocdn.com",".amazonaws.com",".cloudfront.net"))):
            raise ValueError("Untrusted media redirect")
        # Never send the Twilio credential to the media CDN.
        return urllib.request.Request(newurl,headers={"Accept":"audio/*"})
def download_twilio_media(url,ctype):
    account=os.getenv("TWILIO_ACCOUNT_SID","").strip()
    token=os.getenv("TWILIO_AUTH_TOKEN","").strip()
    parsed=urllib.parse.urlsplit(url)
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}",account) or not token:raise ValueError("Twilio credentials missing")
    if parsed.scheme!="https" or parsed.netloc!="api.twilio.com" or not re.fullmatch(r"/2010-04-01/Accounts/"+account+r"/Messages/(?:SM|MM)[0-9a-fA-F]{32}/Media/ME[0-9a-fA-F]{32}",parsed.path) or parsed.query or parsed.fragment:
        raise ValueError("Untrusted Twilio media URL")
    if ctype.split(";")[0] not in AUDIO_TYPES:raise ValueError("Unsupported audio")
    auth=base64.b64encode(f"{account}:{token}".encode()).decode()
    req=urllib.request.Request(url,headers={"Authorization":"Basic "+auth,"Accept":"audio/*"})
    with urllib.request.build_opener(SafeMediaRedirect()).open(req,timeout=10) as response:
        audio=response.read(5_000_001)
    if len(audio)>5_000_000:raise ValueError("Audio above demo limit")
    return transcribe(audio,ctype)

def send_whatsapp(to,from_,body):
    """Only used to answer a signed inbound sandbox message, never broadcasts."""
    account=os.getenv("TWILIO_ACCOUNT_SID","").strip();token=os.getenv("TWILIO_AUTH_TOKEN","").strip()
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}",account) or not token or not all(re.fullmatch(r"whatsapp:\+\d{7,15}",x) for x in (to,from_)):raise ValueError("Invalid sandbox settings")
    auth=base64.b64encode(f"{account}:{token}".encode()).decode()
    url=f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages.json"
    data=urllib.parse.urlencode({"To":to,"From":from_,"Body":body[:1550]}).encode()
    with urllib.request.urlopen(urllib.request.Request(url,data=data,headers={"Authorization":"Basic "+auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=8) as response:
        response.read(100_000)
