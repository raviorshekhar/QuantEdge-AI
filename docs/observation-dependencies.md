# Observation runtime and dependency review

22 December 2026 IST · CPython 3.12.16 · macOS arm64

## Scope and findings

The [observation runtime lock](../requirements-observation-macos-arm64.lock)
includes all 14 pins from requirements-runtime.txt, [websockets 17.3](https://pypi.org/project/websockets/17.3/)
for the Sans-I/O WebSocket parser and [protobuf 7.37.1](https://pypi.org/project/protobuf/7.37.1/)
for V3 decoding. Both supplemental wheels declare BSD-3-Clause. Using the
parser directly keeps socket and redirect policy under local control.
The [schema build lock](../requirements-schema-macos-arm64.lock) isolates
grpcio and grpcio-tools 1.86.1 from the runtime. It shares protobuf and
typing_extensions pins. The schema and generated code stay outside Git.

For each of 18 unique releases, queried the [release-specific PyPI JSON API](https://docs.pypi.org/api/json/)
at https://pypi.org/pypi/{name}/{version}/json and checked the matching
wheel's yanked flag and SHA-256. No selected wheel was yanked. No active
advisories were reported in those release responses. Repeat this check before
the supervised test and after any change. Stop on an unavailable check,
unexplained advisory, changed hash or different platform. Never disable hash
checking to work around an install failure.

The pinned protobuf universal2 wheel SHA-256 is
`e68478a816f168492354ee05fea56fd114ecf3d19014a9e8bd2afb15ecb82713`.
These hashes came from PyPI, the same distribution channel as the wheels.
They protect repeat installs from changed artifacts. They do not independently
attest upstream provenance or cover interpreter, operating system, system TLS,
pip, bundled native code or vulnerabilities missing from PyPI. A separate
development environment has reported filelock advisories. Keep it outside
the runtime import path.

## Prepare the environments

Run from the Git root in a trusted shell. Requires a local reviewed
MarketDataFeed.proto at the path below. If absent, obtain the exact file
from the [official public schema](https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto)
under the applicable policy and set PROTO to its private local path. The
commands only access the Python package index. No broker login is involved.
Use new paths. If paths exist already, review their ownership and contents
before reuse. Do not overwrite an existing installation.

```sh
(
set -eu
umask 077
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1
BASE="$HOME/.quantedge"
RUN="$BASE/observer-v1"
BUILD="$BASE/schema-build-v1"
BIND="$BASE/schema-v1"
PROTO=/private/tmp/qe-proto/MarketDataFeed.proto
python3.12 -c 'import platform,sys; assert sys.version_info[:2]==(3,12) and platform.system()=="Darwin" and platform.machine()=="arm64"'
mkdir -p "$BASE"
mkdir "$RUN" "$BUILD" "$BIND"
cp "$PROTO" "$BIND/MarketDataFeed.proto"
test "$(shasum -a 256 "$BIND/MarketDataFeed.proto" | cut -d' ' -f1)" = f6c32e37320edb95ed1fe1f67ebeeb6f6a96d4edf5cabe9dd1cecb6a4f0e1e53
python3.12 -m venv "$RUN"
python3.12 -m venv "$BUILD"
"$RUN/bin/python" -m pip --isolated --disable-pip-version-check install --only-binary=:all: --require-hashes -r requirements-observation-macos-arm64.lock
"$BUILD/bin/python" -m pip --isolated --disable-pip-version-check install --only-binary=:all: --require-hashes -r requirements-schema-macos-arm64.lock
"$RUN/bin/python" -m pip check
"$BUILD/bin/python" -m pip check
"$BUILD/bin/python" -m grpc_tools.protoc -I"$BIND" --python_out="$BIND" "$BIND/MarketDataFeed.proto"
)
```

These [pip secure installation controls](https://pip.pypa.io/en/stable/topics/secure-installs/)
require wheels and fail on unpinned dependencies. Do not add the compiler
environment or an unrelated site-packages directory to PYTHONPATH.

## Verify without any broker connection

```sh
(
set -eu
unset PYTHONHOME
export PYTHONNOUSERSITE=1
export PYTHONPATH="src:$HOME/.quantedge/schema-v1"
PY="$HOME/.quantedge/observer-v1/bin/python"
"$PY" -B scripts/verify_depth_schema.py
"$PY" -B scripts/verify_observation.py
"$PY" -B scripts/verify_network.py
)
```

Both locked environments installed and passed pip check in fresh temporary
directories. The schema regenerated from the hash-checked local file.
All three probes passed with synthetic messages, including the in-memory
WebSocket handshake. No real TLS session, signed grant, feed entitlement,
broker clock behavior or genuine quote freshness was validated.
