"""Exercise private V2 with disposable synthetic sessions in headless Chrome on macOS."""

import argparse
from base64 import b64decode
from contextlib import contextmanager
import json
from pathlib import Path
import select
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time

from quantedge.api.dashboard import make_server
from quantedge.api.demo import START, Demo, _bar
from quantedge.api.display_v2 import serialize
from quantedge.api.history import History
from quantedge.market_data.parquet_store import write_candles


CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SCREENSHOTS = Path(__file__).resolve().parents[1] / "docs/verification/v2"


class Browser:
    """Exchange NUL-delimited DevTools commands on local pipes, with no debugging port."""

    def __init__(self, proc, base):
        self.proc, self.base = proc, base
        self.counter = 0
        self.buffer = b""
        self.session = None
        self.errors = []
        target = self.command("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.command("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        for domain in ("Runtime", "Network", "Log", "Page", "Accessibility"):
            self.command(domain + ".enable")

    def command(self, method, **params):
        self.counter += 1
        message = dict(id=self.counter, method=method, params=params)
        if self.session:
            message["sessionId"] = self.session
        self.proc.stdin.write(json.dumps(message).encode() + b"\0")
        self.proc.stdin.flush()
        while True:
            while b"\0" not in self.buffer:
                if not select.select([self.proc.stdout], [], [], 10)[0]:
                    raise TimeoutError(method)
                chunk = self.proc.stdout.read1(65536)
                if not chunk:
                    raise RuntimeError("Browser closed during verification")
                self.buffer += chunk
            raw, self.buffer = self.buffer.split(b"\0", 1)
            event = json.loads(raw)
            if event.get("id") == self.counter:
                if "error" in event:
                    raise RuntimeError(method)
                return event["result"]
            kind = event.get("method")
            payload = event.get("params", {})
            # Never echo browser messages or URLs containing a capability.
            if kind == "Runtime.exceptionThrown":
                self.errors.append("uncaught script exception")
            if kind == "Log.entryAdded" and payload["entry"]["level"] == "error":
                self.errors.append("browser error")
            if kind == "Network.requestWillBeSent" and not payload["request"]["url"].startswith(self.base):
                self.errors.append("unexpected request origin")

    def js(self, expression):
        reply = self.command("Runtime.evaluate", expression=expression, returnByValue=True)
        if "exceptionDetails" in reply:
            raise RuntimeError("Browser evaluation failed")
        return reply["result"].get("value")

    def wait(self, condition):
        end = time.monotonic() + 6
        while not self.js(f"Boolean({condition})"):
            if time.monotonic() > end:
                raise TimeoutError(f"Condition failed: {condition}, errors: {self.errors}")
            time.sleep(.05)

    def click(self, selector, drag=0):
        target = f'document.querySelector({json.dumps(selector)})'
        self.wait(f"{target}?.getClientRects().length && !{target}.disabled")
        x, y = self.js(f"""(()=>{{
            const el={target};
            el.scrollIntoView({{block:'center',inline:'center'}});
            const r=el.getBoundingClientRect();
            return [r.x+r.width/2,r.y+r.height/2];
        }})()""")
        self.command("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        self.command("Input.dispatchMouseEvent", type="mousePressed", buttons=1, x=x, y=y, button="left", clickCount=1)
        if drag:
            self.command("Input.dispatchMouseEvent", type="mouseMoved", button="left", x=x+drag, y=y, buttons=1)
        self.command("Input.dispatchMouseEvent", type="mouseReleased", x=x+drag, y=y, button="left", clickCount=1)
        time.sleep(.12)

    def fill(self, selector, value):
        target = f'document.querySelector({json.dumps(selector)})'
        self.wait(f"{target}?.getClientRects().length && !{target}.disabled")
        assert self.js(f"""(()=>{{
            const input={target};
            input.value={json.dumps(value)};
            for(const name of ['input','change']) input.dispatchEvent(new Event(name,{{bubbles:true}}));
            return input.value === {json.dumps(value)};
        }})()"""), selector

    def check(self):
        assert self.js("document.documentElement.scrollWidth <= innerWidth"), "Page overflow"
        assert self.js("document.querySelector('#error').hidden"), "Unexpected error panel"
        nodes = self.command("Accessibility.getFullAXTree")["nodes"]
        buttons = [n for n in nodes if n["role"]["value"] == "button" and not n["ignored"]]
        assert buttons and all(n.get("name", {}).get("value", "").strip() for n in buttons)
        assert not self.errors, self.errors

    def capture(self, name, *, viewport=False):
        self.command("Input.dispatchMouseEvent", type="mouseMoved", x=0, y=0)
        height = self.js("scrollTo(0,0);document.documentElement.scrollHeight")
        if viewport:
            height = self.js("innerHeight")
        time.sleep(.2)
        self.check()
        clip = dict(x=0, y=0, width=self.js("innerWidth"), height=height, scale=1)
        shot = self.command("Page.captureScreenshot", format="png", captureBeyondViewport=True, clip=clip)
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
        (SCREENSHOTS / (name + ".png")).write_bytes(b64decode(shot["data"]))


@contextmanager
def browser(profile, base):
    # Chrome uses descriptors 3 and 4. Redirect before exec with fixed shell syntax.
    args = ["/bin/sh", "-c", 'exec "$@" 3<&0 4>&1 >/dev/null', "verify", CHROME,
            "--headless=new", "--remote-debugging-pipe", "--disable-background-networking",
            "--no-first-run", "--disable-default-apps", "--disable-sync", "--disable-component-update",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            "--user-data-dir=" + str(profile), "about:blank"]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            yield Browser(proc, base)
        finally:
            proc.terminate()
            proc.wait(timeout=10)


def shell(page, server, width, height):
    page.command("Emulation.setDeviceMetricsOverride", width=width, height=height,
                 deviceScaleFactor=1, mobile=width < 600)
    page.command("Page.navigate", url=page.base + "#" + server.capability)
    page.wait("document.querySelector('#content:not([hidden])') && !location.hash")
    assert page.js("document.querySelector('#mode').textContent.includes('SYNTHETIC')")
    assert page.js("!document.body.innerText.includes(" + json.dumps(server.capability) + ")")
    page.check()
    page.click("#collapse")
    assert page.js("document.querySelector('#collapse').getAttribute('aria-expanded') === 'false'")
    page.click("#collapse")
    if width > 1050:
        panel = "document.querySelector('#secondary').clientWidth"
        initial = page.js(panel)
        page.click("#divider", drag=-50)
        assert page.js(panel) > initial, (initial,page.js(panel),page.js("document.activeElement.id"))
    for key in ("flow", "markets", "lab", "edge", "journal", "copilot", "terminal"):
        page.click(f"#nav button[data-page={key}]")
        page.wait(f"!document.querySelector('#{key}').hidden")
        page.check()


def flow(page, demo, suffix):
    """The relationship view may filter its fixture but must never advance replay."""
    before = demo.read()
    page.click("#nav button[data-page=flow]")
    chart = "document.querySelector('#flow-chart svg')"
    rows = "document.querySelectorAll('#flow-rows tr').length"
    details = "document.querySelector('#flow-details').innerText"
    ready = f"{chart}?.querySelector('animateMotion') && {rows} === 9"
    page.wait(f"{ready} && {details}.includes('5 sessions')")
    assert page.js("/synthetic/i.test(document.querySelector('#flow').innerText)")
    assert page.js("document.querySelectorAll('#flow-chart [data-key^=\"sector:\"]').length === 4")
    page.wait(f"!{chart}.animationsPaused()")
    assert page.js("document.querySelector('#flow-chart [data-key=\"member:BNK 01\"]').textContent.includes('+2.78%')")
    page.capture("flow" + suffix)
    page.click("#flow-details button:last-child")
    page.wait(f"{rows} === 2 && {details}.includes('Down')")
    assert page.js("document.querySelectorAll('#flow-rows .flow-Down').length===2")
    page.click("#flow-reset")
    table = "document.querySelector('#flow-rows').innerText"
    initial = page.js(table)
    page.fill("#flow-window", "10")
    page.wait(f"{ready} && {details}.includes('10 sessions')")
    assert page.js(table) != initial, "Changing the horizon must change the relationship metrics"
    page.fill("#flow-window", "5")
    page.wait(f"{ready} && {details}.includes('5 sessions')")
    assert page.js(table) == initial
    page.click("#flow-motion")
    page.wait(f"{chart}.animationsPaused()")
    page.click("#flow-chart [data-key='sector:Banking']")
    page.wait(f"{rows} === 3 && {details}.includes('Banking')")
    assert page.js(f"{chart}.animationsPaused()")

    member = """document.querySelector("#flow-chart [data-key='member:BNK 01']")"""
    assert page.js(f"{member}.tabIndex === 0 && {member}.getAttribute('role') === 'button'")
    page.js(f"{member}.focus()")
    page.wait(f"{chart}.querySelector('[role=tooltip]')?.textContent.includes('BNK 01')")
    for event in ("keyDown", "keyUp"):
        page.command("Input.dispatchKeyEvent", type=event, key="Enter", code="Enter")
    page.wait(f"{rows} === 1 && {details}.includes('BNK 01')")
    assert page.js(f"{member}.getAttribute('aria-pressed') === 'true'")
    page.click("#flow-reset")
    page.wait(f"{rows} === 9")
    page.click("#flow-motion")
    page.wait(f"!{chart}.animationsPaused()")
    page.command("Emulation.setEmulatedMedia",
                 features=[dict(name="prefers-reduced-motion", value="reduce")])
    page.wait(f"{chart}.animationsPaused()")
    page.check()
    page.click("#nav button[data-page=terminal]")
    page.command("Emulation.setEmulatedMedia", features=[])
    assert demo.read() == before, "Flow must leave the replay clock and journal unchanged"


def analysis_views(page, suffix):
    for name, value in (("buy", "200"), ("sell", "200"), ("slippage", "1")):
        page.fill("#lab-" + name, value)
    page.click("#lab-run")
    page.wait("document.querySelector('#lab-result')?.innerText.includes('400')")
    page.click("#lab-drawdown")
    drawdown = page.js("document.querySelector('#lab-result svg').outerHTML")
    page.click("#lab-equity")
    assert drawdown != page.js("document.querySelector('#lab-result svg').outerHTML")
    assert page.js("document.querySelector('#lab-change').textContent.includes('Net INR -395')")
    page.click("#lab-result .confirmation summary")
    factors = page.js("document.querySelector('#lab-result .confirmation').textContent")
    assert "16 minutes" in factors and "UNCALIBRATED" in factors and "ALIGNED" in factors
    assert page.js("document.querySelector('#lab-result .confirmation').open")
    page.capture("study" + suffix)
    page.click("#lab-result .review-open")
    page.wait("document.querySelector('#review[open] #review-chart svg rect')")
    page.click("#review-close")
    page.wait("!document.querySelector('#review').open")

    page.click("#nav button[data-page=edge]")
    page.wait("document.querySelectorAll('#forwards tr:has(td)').length === 4")
    assert page.js("document.querySelector('#excursions').innerText.includes('MFE')")
    page.click("#analytics .confirmation summary")
    assert page.js("document.querySelector('#analytics .confirmation').open")
    assert page.js("document.querySelector('#analytics .confirmation').textContent") == factors
    page.capture("edge" + suffix)

    page.click("#nav button[data-page=markets]")
    page.wait("/UPWARD|DOWNWARD|MIXED/i.test(document.querySelector('#regime')?.innerText)")
    page.check()
    page.click("#nav button[data-page=copilot]")
    page.fill("#ask-question", "What is my net P&L?")
    page.click("#ask-send")
    page.wait("document.querySelector('#answers article')?.innerText.includes('340')")
    assert page.js("!!document.querySelector('#answers article :is(a,button)')")
    page.fill("#ask-question", "Predict tomorrow's price.")
    page.click("#ask-send")
    page.wait("document.querySelectorAll('#answers article').length === 2 && "
              "document.querySelector('#answers').innerText.includes('No supported evidence')")
    page.capture("copilot" + suffix)


def verify_decision(page, demo, origin, suffix, *, expired=False):
    before = demo.read()
    page.click(origin+" .review-open")
    page.wait("document.querySelector('#review[open] #review-chart svg rect')")
    assert page.js("document.querySelector('#review-summary').innerText.includes('16 completed minutes')")
    assert page.js("document.querySelector('#review').scrollWidth <= document.querySelector('#review').clientWidth")
    assert page.js("!document.querySelector('#review').innerText.match(/EXPIRED|FILLED|Net |REJECTED/)")
    page.click("#review-chart [aria-label='Zoom in']")
    page.click("#review-chart [aria-label='Reset view']")
    if expired:
        assert page.js("document.querySelector('#review-title').innerText==='At proposal'")
        page.click("#review-edge")
        page.wait("!document.querySelector('#edge').hidden && !document.querySelector('#review').open")
    else:
        page.js("document.querySelector('#review').scrollTop=0")
        page.capture("decision-review"+suffix, viewport=True)
        page.click("#review-journal")
        page.wait("!document.querySelector('#journal').hidden && !document.querySelector('#review').open")
    assert demo.read() == before


def terminal(page, demo, suffix):
    page.wait("document.querySelector('#chart svg rect')")
    page.capture("pending" + suffix)
    status = "document.querySelector('#chart .chart-status').textContent"
    assert "ORB" in page.js(status) and "Planned levels" in page.js(status)
    page.click("#chart [aria-label='Toggle opening range']")
    assert "ORB" not in page.js(status)
    page.click("#chart [aria-label='Toggle opening range']")
    bars = "document.querySelectorAll('#chart svg rect').length"
    count = page.js(bars)
    for label in ("5 minutes", "15 minutes", "1 minute"):
        selector = f"#chart [aria-label='{label}']"
        page.click(selector)
        assert page.js(f'document.querySelector({json.dumps(selector)}).getAttribute("aria-pressed")') == "true"
    page.click("#chart [aria-label='Zoom in']")
    assert page.js(bars) < count
    page.click("#chart [aria-label='Reset view']")
    page.js("document.querySelector('#chart svg').focus()")
    page.command("Input.dispatchKeyEvent", type="keyDown", key="ArrowLeft", code="ArrowLeft")
    page.command("Input.dispatchKeyEvent", type="keyUp", key="ArrowLeft", code="ArrowLeft")
    assert page.js("document.querySelectorAll('#chart svg g line').length >= 2")
    page.click("#accept")
    page.wait("document.querySelector('#depth tbody tr') && document.querySelector('#risk .qe-mark')")
    assert demo.read()["position"]
    assert page.js("document.querySelectorAll('#depth tbody tr').length") == 1
    assert "Position levels" in page.js(status)
    assert page.js("document.querySelector('#reset').disabled")
    page.capture("position" + suffix)
    # Exercise all depth slots with an isolated visual fixture, never replay inputs.
    assert page.js("""(original => {
        const fixture = structuredClone(original);
        fixture.depth = Array.from({length:5}, (_,i) => ({
            bid: 25000-i, ask: 25001+i, bid_qty: 10+i, ask_qty: 20+i
        }));
        try {
            renderPanels(fixture);
            const bids = Array.from(document.querySelectorAll('#depth tbody tr'),
                                    row => row.cells[1].textContent);
            fixture.health.fresh = false;
            renderPanels(fixture);
            return bids.join(',') === '25000,24999,24998,24997,24996' &&
                   !document.querySelector('#depth tbody tr');
        } finally {
            renderPanels(original);
        }
    })(""" + serialize(demo.read()).decode() + ")")
    for _ in range(5):
        page.click("#tick")
    page.wait("!document.querySelector('#depth tbody tr') && document.querySelector('#risk .qe-mark').textContent==='—'")
    assert demo.read()["valuation"]["unrealized"] is None
    page.click("#finish")
    page.wait("document.querySelector('#study').textContent.includes('Research trades')")
    page.wait("document.querySelector('#trades details')")
    assert len(demo.read()["trades"]) == 1
    page.click("#nav button[data-page=lab]")
    assert page.js("document.querySelector('#study').textContent.includes('Maximum drawdown')")
    closed = demo.read()
    analysis_views(page, suffix)
    assert closed == demo.read(), "Analysis must not mutate the synthetic replay"
    page.click("#nav button[data-page=journal]")
    page.fill("#filter-side", "SHORT")
    page.wait("!document.querySelector('#trades details')?.getClientRects().length")
    page.click("#clear-filters")
    page.click("#trades details summary")
    assert page.js("document.querySelector('#trades details').open")
    page.capture("journal" + suffix)
    verify_decision(page, demo, "#journal-report", suffix)
    page.click("#nav button[data-page=terminal]")
    page.click("#reset")
    page.click("#reset")
    before = page.js("document.querySelector('#clock').textContent")
    page.click("#play")
    page.wait("document.querySelector('#clock').textContent !== " + json.dumps(before))
    page.click("#play")
    assert 0 < demo.read()["remaining"] < 60
    page.click("#reject")
    page.wait("document.querySelector('#signals').textContent.includes('REJECTED')")
    assert demo.read()["signals"][0]["status"] == "REJECTED"
    page.click("#signals .review-open")
    page.wait("document.querySelector('#review[open] #review-chart svg rect')")
    page.click("#review-close")
    page.click("#reset")
    page.click("#reset")
    page.click("#step")
    page.wait("document.querySelector('#signals').textContent.includes('EXPIRED')")
    assert not page.js("document.querySelector('#accept').getClientRects().length")
    page.click("#nav button[data-page=edge]")
    verify_decision(page, demo, "#analytics", suffix, expired=True)
    page.click("#nav button[data-page=copilot]")
    page.click("#suggestions button:first-child")
    page.wait("document.querySelector('#answers').innerText.includes('No simulated fill occurred')")
    verify_decision(page, demo, "#answers", suffix, expired=True)
    page.check()


def historical(page, history):
    assert not page.js("document.querySelector('#accept')?.getClientRects().length")
    page.click("#nav button[data-page=flow]")
    page.wait("!document.querySelector('#flow').hidden")
    assert not page.js("document.querySelector('#flow-chart svg, #flow-rows tr')")
    page.check()
    page.click("#nav button[data-page=terminal]")
    assert len(history.read()["candles"]) == 1
    page.click("#chart [aria-label='5 minutes']")
    assert page.js("document.querySelector('#chart').textContent.includes('No completed 5m')")
    for _ in range(4):
        page.click("#tick")
    page.wait("document.querySelector('#chart svg rect')")
    assert len(history.read()["candles"]) == 5
    assert not page.js("document.querySelector('#chart .chart-status').textContent.includes('ORB')")
    page.command("Page.reload")
    page.wait("document.querySelector('#content:not([hidden])')")
    assert len(history.read()["candles"]) == 5
    page.check()


@contextmanager
def workspace(controller, root):
    with make_server(controller.read, 0, demo=controller, v2=True) as server:
        thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            with browser(root / "profile", f"http://127.0.0.1:{server.server_port}/") as page:
                yield page, server
        finally:
            server.shutdown()
            thread.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell-only", action="store_true")
    args = parser.parse_args()
    for width, height, suffix in ((1440, 1000, ""), (390, 844, "-mobile")):
        with TemporaryDirectory() as folder:
            demo = Demo(Path(folder))
            with workspace(demo, Path(folder)) as (page, server):
                page.command("Emulation.setEmulatedMedia",
                             features=[dict(name="prefers-reduced-motion", value="no-preference")])
                shell(page, server, width, height)
                if not args.shell_only:
                    flow(page, demo, suffix)
                    terminal(page, demo, suffix)
                print(f"{width}×{height} synthetic workspace checks passed", flush=True)
    if not args.shell_only:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "synthetic.parquet"
            write_candles([_bar(i) for i in range(60)], path)
            history = History(path, START.date(), root)
            with workspace(history, root) as (page, server):
                page.command("Page.navigate", url=page.base + "#" + server.capability)
                page.wait("document.querySelector('#content:not([hidden])')")
                historical(page, history)
                print("Synthetic historical prefix checks passed")


if __name__ == "__main__":
    main()
