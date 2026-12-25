"""One disposable macOS Ollama process. No pull, cloud, model choice or ambient daemon."""
from contextlib import contextmanager, suppress
from hashlib import file_digest
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import signal
from socket import socket
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep


MODEL = "phi3:latest"
MANIFEST_SHA = "4f222292793889a9a40a020799cfd28d53f3e01af25d48e06c5e708610fc47e9"
PROFILE = """(version 1)
(allow default)
(deny file-read* file-write* (subpath (param "REAL_HOME")))
(deny network-outbound)
(deny network-inbound)
(allow network-outbound (remote ip "localhost:*"))
(allow network-inbound (local ip "localhost:*"))
"""
HOST = "127.0.0.1"


def _copy(source, dest, digest):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Local model unavailable")
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["/bin/cp", "-c", str(source), str(dest)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    with dest.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Local model checksum mismatch")


def _stage(root):
    source = Path.home()/".ollama"/"models"
    manifest = Path("manifests/registry.ollama.ai/library/phi3/latest")
    _copy(source/manifest, root/manifest, MANIFEST_SHA)
    data = json.loads((root/manifest).read_bytes())
    for layer in [data["config"], *data["layers"]]:
        digest = layer["digest"].removeprefix("sha256:")
        asset = Path("blobs")/("sha256-"+digest)
        _copy(source/asset, root/asset, digest)


def _owner(process, port):
    if process.poll() is not None:
        raise RuntimeError("Local inference stopped")
    out = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", str(process.pid),
                          "-iTCP:"+str(port), "-sTCP:LISTEN", "-Fn"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=4, text=True)
    lines = out.stdout.splitlines()
    return (out.returncode == 0 and len(lines) == 3 and lines[0] == f"p{process.pid}"
            and lines[1].startswith("f") and lines[1][1:].isdigit() and lines[2] == f"n{HOST}:{port}")


@contextmanager
def local_runner():
    """Restrict the model to a disposable home and loopback-only network."""
    with TemporaryDirectory(prefix="qe-model-") as temp:
        home = Path(temp).resolve()
        _stage(home/"models")
        with socket() as sock:
            sock.bind((HOST, 0))
            port = sock.getsockname()[1]
        env = dict(PATH="/usr/bin:/bin", HOME=str(home), TMPDIR=str(home),
                   OLLAMA_MODELS=str(home/"models"), OLLAMA_HOST=f"{HOST}:{port}",
                   OLLAMA_NO_CLOUD="1", OLLAMA_NOPRUNE="1", OLLAMA_NUM_PARALLEL="1")
        args = ["/usr/bin/sandbox-exec", "-D", f"REAL_HOME={Path.home()}",
                "-p", PROFILE, "/usr/local/bin/ollama", "serve"]
        with subprocess.Popen(args, cwd=home, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True) as process:
            try:
                until = monotonic()+15
                while not _owner(process, port):
                    if monotonic() >= until:
                        raise TimeoutError("No verified loopback listener")
                    sleep(.1)

                def generate(prompt, schema):
                    if not _owner(process, port):
                        raise RuntimeError("Unverified listener")
                    body = json.dumps(dict(model=MODEL, prompt=prompt, format=schema, stream=False,
                                           keep_alive=0, options=dict(temperature=0, seed=0,
                                                                      num_ctx=2048, num_predict=60)))
                    connection = HTTPConnection(HOST, port, timeout=90)
                    try:
                        connection.request("POST", "/api/generate", body, {"Content-Type":"application/json"})
                        response = connection.getresponse()
                        raw = response.read(65537)
                        if response.status != 200 or len(raw) > 65536:
                            raise ValueError("Local inference unavailable")
                        result = json.loads(raw)
                        if (result["model"] != MODEL or result["done"] is not True
                                or result.get("done_reason") != "stop" or not _owner(process, port)):
                            raise ValueError("Incomplete local inference")
                        return result["response"]
                    finally:
                        connection.close()
                yield generate
            finally:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
