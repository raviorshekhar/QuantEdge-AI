"""Static offline workspace assets. Never resolve a request path on disk."""

from importlib.resources import files


def assets():
    root = files(__package__)
    manifest = {
        "/": ("text/html", "index.html"),
        "/shell.css": ("text/css", "shell.css"),
        "/shell.js": ("text/javascript", "shell.js"),
    }
    return {url: (mime, root.joinpath(name).read_text(encoding="utf-8"))
            for url, (mime, name) in manifest.items()}
