"""Run the optional JavaScript control test with a temporary loopback server."""
import os
import subprocess
from check_channels import ROOT, sandbox

if __name__ == "__main__":
    with sandbox() as (root, send):
        env = {k: os.environ[k] for k in ("PATH","SYSTEMROOT","TEMP","TMP","HOME") if k in os.environ}
        env["LOCAL_DEMO"] = root
        subprocess.run(["node", "tools/chat_buttons.cjs"], env=env, cwd=ROOT, check=True, timeout=60)
        assert not send.called
