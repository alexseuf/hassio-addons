import asyncio, json, os, re, secrets, html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
from pathlib import Path
import websockets

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
CSRF = secrets.token_urlsafe(32)
TEMPLATE = Path("/dashboard.json").read_text()
async def operate(prefix=None):
    async with websockets.connect("ws://supervisor/core/websocket", max_size=16*1024*1024) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type":"auth","access_token":TOKEN}))
        if json.loads(await ws.recv()).get("type") != "auth_ok":
            raise RuntimeError("Home Assistant authentication failed")
        n=0
        async def call(kind, **kw):
            nonlocal n
            n+=1
            await ws.send(json.dumps(dict(id=n,type=kind,**kw)))
            while True:
                result=json.loads(await ws.recv())
                if result.get("id")==n:
                    if not result.get("success"):
                        raise RuntimeError(str(result.get("error")))
                    return result.get("result")
        ids={s["entity_id"] for s in await call("get_states")}
        prefixes=sorted(p for p in (e[7:-4] for e in ids if e.startswith("sensor.") and e.endswith("_soc")) if "sensor."+p+"_solar_power" in ids and "sensor."+p+"_number_of_batteries" in ids)
        dashboards=await call("lovelace/dashboards/list")
        existing={d.get("url_path") for d in dashboards}
        resources=await call("lovelace/resources")
        urls=" ".join(str(x.get("url","")).lower() for x in resources)
        missing=[name for name,needle in [("Mushroom","mushroom"),("ApexCharts Card","apexcharts-card"),("Power Flow Card Plus","power-flow-card-plus"),("Stack In Card","stack-in-card")] if needle not in urls]
        if prefix is None:
            return prefixes,existing,missing
        if prefix not in prefixes or not re.fullmatch(r"[a-z0-9_]+",prefix):
            raise RuntimeError("Invalid NEXA device")
        if missing:
            raise RuntimeError("Install frontend dependencies first: "+", ".join(missing))
        slug="nexa-2000"
        if slug in existing:
            raise RuntimeError("Dashboard already exists; no changes made")
        config=json.loads(TEMPLATE.replace("__NEXA_PREFIX__",prefix))
        await call("lovelace/dashboards/create",url_path=slug,title="NEXA 2000",icon="mdi:battery",show_in_sidebar=True,require_admin=False,mode="storage")
        await call("lovelace/config/save",url_path=slug,config=config)
        return "Dashboard installed. Open NEXA 2000 in the Home Assistant sidebar."

class Handler(BaseHTTPRequestHandler):
    def page(self,body,status=200):
        data=("<!doctype html><html lang='de'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>NEXA Dashboard</title><style>body{font:16px system-ui;max-width:640px;margin:40px auto;padding:20px}button,select{font:inherit;padding:12px;margin:8px 0}button{background:#087f8c;color:white;border:0;border-radius:8px}a{color:inherit}</style><h1>NEXA 2000 Dashboard</h1>"+body+"</html>").encode()
        self.send_response(status);self.send_header("Content-Type","text/html; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        try:
            prefixes,existing,missing=asyncio.run(asyncio.wait_for(operate(),30))
            if "nexa-2000" in existing:
                self.page("<p>Dashboard bereits vorhanden. Es wird nicht überschrieben.</p>");return
            if missing:
                self.page("<p>Bitte zuerst über HACS installieren: "+html.escape(", ".join(missing))+"</p>");return
            if not prefixes:
                self.page("<p>Kein NEXA-Gerät gefunden. MQTT Discovery abwarten.</p>");return
            options="".join("<option>"+html.escape(p)+"</option>" for p in prefixes)
            self.page("<p>Installiert alle zehn Ansichten. Bestehende Dashboards bleiben unverändert.</p><form method='post'><input type='hidden' name='csrf' value='"+CSRF+"'><label>Gerät <select name='prefix'>"+options+"</select></label><br><button>Dashboard installieren</button></form>")
        except Exception as e:
            self.page("<p>"+html.escape(str(e))+"</p>",500)
    def do_POST(self):
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<4096: raise RuntimeError("Invalid request")
            form=parse_qs(self.rfile.read(length).decode())
            if not secrets.compare_digest(form.get("csrf",[""])[0],CSRF): raise RuntimeError("Invalid request token")
            result=asyncio.run(asyncio.wait_for(operate(form.get("prefix",[""])[0]),30))
            self.page("<p>"+html.escape(result)+"</p>")
        except Exception as e:
            self.page("<p>"+html.escape(str(e))+"</p><p>Bei einem Speicherfehler kann ein leeres Dashboard zurückbleiben.</p>",400)
ThreadingHTTPServer(("0.0.0.0",8099),Handler).serve_forever()
