"""Offline Chromium test. All requests served in memory or from public/."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import csv

public = Path(__file__).resolve().parents[1] / "public"
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.add_init_script("window.WebSocket=class {constructor(){window.socket=this} send(){throw Error('unexpected send')}}")
    def local(route):
        file = public / route.request.url.split("/")[-1]
        if file.is_file():
            route.fulfill(path=file)
        else:
            route.fulfill(json={})
    page.route("**/*",local)
    page.goto("http://localhost/index.html")
    page.click("#menuBtn",timeout=4000)
    page.click("button[data-tab=temp]",timeout=4000)
    page.fill("#logAmbient","24.5")
    page.fill("#logAir",'=unsafe,"test"')
    page.click("#logStart")
    page.evaluate("""() => {
      const s={model:'13K',operate:true,tx:false,power:0,level:'M',tempUpper:50};
      const m={online:true,status:s,tempUnit:'C'};
      thermalLog.receive(m);
      thermalLog.receive(m);
      s.tx=true;
      s.power=900;
      thermalLog.receive(m);
      thermalLog.receive({online:false,status:s});
    }""")
    page.click("#logStart")
    with page.expect_download() as event:
        page.click("#logSave")
    with event.value.path().open(newline="") as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==3 and rows[1]["forward_W"]=="900" and rows[1]["tx"]=="true"
    assert rows[2]["online"]=="false" and not rows[2]["forward_W"]
    assert rows[0]["ambient_C"]=="24.5" and rows[0]["airflow_notes"].startswith(chr(39)+"=")
    assert not rows[0]["combiner"]
    browser.close()
    print("PASS thermal CSV, TX edges, deduplication, missing data and disconnect")
