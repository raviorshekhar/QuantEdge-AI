"""Offline browser assertions for the private observation route and synthetic transitions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from demo_observation_v2 import fixture
from verify_workspace_v2 import browser
from quantedge.api.dashboard import make_server


def verify(width, height, name):
    data = fixture("pending")
    with TemporaryDirectory() as profile, make_server(
            lambda: data, 0, private=True, observation_v2=True) as server:
        worker = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}/"
            with browser(Path(profile), base) as page:
                page.command("Emulation.setDeviceMetricsOverride", width=width, height=height,
                             deviceScaleFactor=1, mobile=width < 600)
                page.command("Page.navigate", url=base+"#"+server.capability)
                page.wait("document.querySelectorAll('#depth tr').length===5 && !location.hash")
                assert page.js("document.querySelector('#mode').textContent.includes('SYNTHETIC')")
                assert page.js("document.querySelector('#verified').textContent.startsWith('59 minutes')")
                assert page.js("document.querySelector('#coverage').textContent.includes('Pending')")
                assert page.js("!document.querySelector('#accept,#play,#ask-form,#lab-run')")
                page.capture(name)
                page.click('[aria-label="5 minutes"]')
                page.wait("document.querySelector('.chart-status').textContent.includes('5m')")
                page.click('[aria-label="Zoom in"]')
                previous = page.js("document.querySelector('#price').textContent")
                data = fixture("verified", 1)
                page.wait("document.querySelector('#coverage').textContent==='VERIFIED'")
                assert page.js("document.querySelector('#verified').textContent.startsWith('61 minutes')")
                assert page.js("document.querySelector('#price').textContent") != previous
                for stage, expected in [("stale", "STALE"), ("overdue", "HALTED")]:
                    data = fixture(stage)
                    page.wait(f"document.querySelector('#status').textContent==='{expected}'")
                    assert page.js("!document.querySelector('#depth tr') && document.querySelector('#price').textContent==='—'")
                assert page.js("document.querySelector('#coverage').textContent==='HISTORY OVERDUE'")
                page.check()
                print(f"{width}×{height} synthetic observation checks passed")
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    verify(1440, 1000, "observation")
    verify(390, 844, "observation-mobile")
