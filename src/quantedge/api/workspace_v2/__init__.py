"""Static offline workspace assets. Never resolve a request path on disk."""

from importlib.resources import files


def assets():
    root = files(__package__)
    manifest = {
        "/": ("text/html", "index.html"),
        "/panels.css": ("text/css", "panels.css"),
        "/chart.js": ("text/javascript", "chart.js"),
        "/panels.js": ("text/javascript", "panels.js"),
        "/replay.js": ("text/javascript", "replay.js"),
        "/shell.css": ("text/css", "shell.css"),
        "/shell.js": ("text/javascript", "shell.js"),
    }
    return {url: (mime, root.joinpath(name).read_text(encoding="utf-8"))
            for url, (mime, name) in manifest.items()}
