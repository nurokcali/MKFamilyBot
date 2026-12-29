"""Local interactive configuration. Never sends secrets to chat, logs, or source control."""
from pathlib import Path
import getpass, os, sys
from dotenv import load_dotenv, set_key
from ai import extract, MODEL
path=Path(__file__).resolve().parent/".env"
if not path.exists():path.write_text((path.parent/".env.example").read_text(encoding="utf8"),encoding="utf8")
load_dotenv(path)
print("MK FAMILY 6.5 — AI SETUP")
print("Get your own authorized OpenAI API key at https://platform.openai.com/api-keys")
print("ChatGPT Plus does not include API usage. The API may require separate billing.")
print("Paste a key below. It is hidden, stored only in your local .env, never sent to this chat.")
key=getpass.getpass("OpenAI API key (Enter = keep existing / exit): ").strip()
if not key:key=os.getenv("OPENAI_API_KEY","").strip()
if not key:
    print("No key, AI remains disabled. The deterministic bot still works.");sys.exit(0)
if any(c.isspace() for c in key):print("Invalid key format.");sys.exit(1)
os.environ["OPENAI_API_KEY"]=key
print("Checking with a short test request...")
result=extract("Хочу десерт на двоих до 5000 тенге")
if not result:
    print("AI did not respond. Check key, API billing, network and configured model. No new key saved.");sys.exit(1)
set_key(str(path),"OPENAI_API_KEY",key,quote_mode="always")
print("AI CONNECTED successfully. Restart the bot server to use the saved key.")
