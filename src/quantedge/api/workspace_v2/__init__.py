"""Static offline workspace assets. Never resolve a request path on disk."""

from importlib.resources import files


def assets():
    root = files(__package__)
    manifest = {
        "/": ("text/html", "index.html"),
        "/panels.css": ("text/css", "panels.css"),
        "/flow_chart.js": ("text/javascript", "flow_chart.js"),
        "/flow.js": ("text/javascript", "flow.js"),
        "/flow.css": ("text/css", "flow.css"),
        "/chart.js": ("text/javascript", "chart.js"),
        "/panels.js": ("text/javascript", "panels.js"),
        "/replay.js": ("text/javascript", "replay.js"),
        "/lab.js": ("text/javascript", "lab.js"),
        "/lab.css": ("text/css", "lab.css"),
        "/reports.js": ("text/javascript", "reports.js"),
        "/reports.css": ("text/css", "reports.css"),
        "/shell.css": ("text/css", "shell.css"),
        "/shell.js": ("text/javascript", "shell.js"),
    }
    return {url: (mime, root.joinpath(name).read_text(encoding="utf-8"))
            for url, (mime, name) in manifest.items()}
