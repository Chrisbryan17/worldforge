"""Render recorded evidence and exercise the real trace/world controls."""
import json,time,subprocess,tempfile,os,threading,base64,urllib.request,sys,functools
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import websocket
def main(chrome,folder):
    root=Path(__file__).resolve().parents[1]; http=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(SimpleHTTPRequestHandler,directory=root/"web"))
    threading.Thread(target=http.serve_forever,daemon=True).start();url=f"http://127.0.0.1:{http.server_port}";folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
      proc=subprocess.Popen([chrome,"--headless","--disable-dev-shm-usage","--no-first-run","--disable-background-networking","--no-sandbox",f"--user-data-dir={profile}","--remote-debugging-port=0","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
      try:
        active=Path(profile)/"DevToolsActivePort"
        for _ in range(100):
         if active.exists():break
         if proc.poll() is not None:raise RuntimeError("chromium exited")
         time.sleep(.1)
        port=int(active.read_text().splitlines()[0]);pages=json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
        ws=websocket.create_connection(pages[0]["webSocketDebuggerUrl"],timeout=10,suppress_origin=True);seq=0
        def call(method,params={}):
          nonlocal seq;seq+=1;n=seq;ws.send(json.dumps({"id":n,"method":method,"params":params}))
          while True:
            v=json.loads(ws.recv())
            if v.get("id")==n:
              if "error" in v:raise RuntimeError(v["error"])
              return v.get("result",{})
        def ev(e):
          r=call("Runtime.evaluate",{"expression":e,"returnByValue":True})
          if "exceptionDetails" in r:raise RuntimeError(r["exceptionDetails"])
          return r.get("result",{}).get("value")
        def wait(e):
          for _ in range(100):
            if ev(e):return
            time.sleep(.08)
          raise AssertionError("timeout: "+e)
        def shot(name):
          d=call("Page.captureScreenshot",{"format":"png","captureBeyondViewport":True,"fromSurface":True});(folder/name).write_bytes(base64.b64decode(d["data"]))
        call("Page.enable");call("Emulation.setDeviceMetricsOverride",{"width":1440,"height":1000,"deviceScaleFactor":1,"mobile":False});call("Page.navigate",{"url":url})
        wait("document.getElementById('worldCount')?.textContent==='12'")
        checks={"desktop_no_overflow":ev("document.documentElement.scrollWidth<=innerWidth"),"measured_report":ev("document.getElementById('tasks').textContent==='192'"),"initial_failure_visible":ev("document.getElementById('reward').textContent.includes('reward 0')"),"prev_disabled_initial":ev("document.getElementById('prev').disabled")}
        ev("document.getElementById('vertical').value='11';document.getElementById('vertical').dispatchEvent(new Event('change'))")
        checks["world_switch_real"]=ev("document.getElementById('selectedOrders').textContent==='900'")
        for _ in range(7):ev("document.getElementById('next').click()")
        checks["final_success_visible"]=ev("document.getElementById('reward').textContent.includes('reward 1')");checks["final_next_disabled"]=ev("document.getElementById('next').disabled");shot("worldforge-desktop.png")
        call("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True});ev("document.getElementById('prev').click()")
        checks["mobile_no_overflow"]=ev("document.documentElement.scrollWidth<=innerWidth");checks["step_back_recovers_failure"]=ev("document.getElementById('reward').textContent.includes('reward 0')")
        ev("document.getElementById('prev').focus()");call("Input.dispatchKeyEvent",{"type":"keyDown","key":"Tab","code":"Tab","windowsVirtualKeyCode":9});call("Input.dispatchKeyEvent",{"type":"keyUp","key":"Tab","code":"Tab","windowsVirtualKeyCode":9})
        checks["keyboard_focus_next"]=ev("document.activeElement.id==='next'");ev("document.getElementById('next').click()");shot("worldforge-mobile.png")
        ws.close();assert all(checks.values()),checks
        r={"passed":sum(checks.values()),"total":len(checks),"checks":checks,"browser":"Chromium","viewports":[[1440,1000],[390,844]]};(folder/"ui-audit.json").write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
      finally:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        http.shutdown();http.server_close()
if __name__=="__main__":main(sys.argv[1],sys.argv[2])
