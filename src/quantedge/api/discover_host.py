"""One interactive grant GET. Discard the grant. Never follow its URL."""

from getpass import GetPassWarning, getpass
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import warnings

from pydantic import SecretStr

from quantedge.market_data.providers.network import _get
from quantedge.market_data.providers.transport import _FEED_PATH, _QUERY
from quantedge.market_data.providers.upstox_stream import AUTHORIZE


_PATH = "/v3/feed/market-data-feed/authorize"
_URI = re.compile(
    r"wss://([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.upstox\.com)"
    + re.escape(_FEED_PATH) + r"\?" + _QUERY
)


class DiscoveryError(PermissionError):
    """Only a locally defined diagnostic label may cross the CLI boundary."""


def discover(token: SecretStr) -> str:
    if AUTHORIZE != "https://api.upstox.com" + _PATH:
        raise DiscoveryError("ENDPOINT_MISMATCH")
    if not re.fullmatch(r"[A-Za-z0-9._~-]+", token.get_secret_value()):
        raise DiscoveryError("LOCAL_INPUT_FORMAT")
    def check_status(status):
        if type(status) is int and 100 <= status <= 599 and status != 200:
            raise DiscoveryError(f"HTTP_{status}")

    try:
        payload = _get(_PATH, token, lambda: 10, 1048576, check_status=check_status)
    except DiscoveryError as error:
        failure = str(error)
    except ssl.SSLError:
        failure = "TLS"
    except socket.gaierror:
        failure = "DNS"
    except PermissionError:
        failure = "ACCESS_DENIED"
    except TimeoutError:
        failure = "TIMEOUT"
    except ConnectionError:
        failure = "CONNECTION_OR_HTTP_RESPONSE"
    except Exception:
        failure = "INVALID_RESPONSE"
    else:
        try:
            uri = payload["data"]["authorized_redirect_uri"]
            if payload["status"] != "success" or type(uri) is not str:
                raise ValueError
        except Exception:
            failure = "RESPONSE_SCHEMA"
        else:
            match = _URI.fullmatch(uri)
            if match and match[1] not in {"xyz.upstox.com", "fixture.upstox.com"}:
                return match[1]
            if not re.match(r"wss://[a-z0-9][a-z0-9-]{0,62}\.upstox\.com/", uri):
                failure = "UNAPPROVED_AUTHORITY"
            elif not uri.partition("?")[0].endswith(_FEED_PATH):
                failure = "UNAPPROVED_PATH"
            else:
                failure = "UNAPPROVED_URI_FORMAT"
    # Outside the handler to discard any exception containing provider data.
    raise DiscoveryError(failure)


def main():
    if len(sys.argv) != 1 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Use a private interactive terminal without arguments.")
    folder = Path.home() / ".quantedge"
    receipt = folder / "discovered-host.txt"
    if (folder.is_symlink() or folder.stat().st_uid != os.getuid()
            or folder.stat().st_mode & 0o022 or os.path.lexists(receipt)):
        raise SystemExit("Check the private directory or existing hostname receipt.")
    print("QuantEdge | One HTTPS market-data grant request only. No WebSocket.")
    print("Use only a read-only Analytics Token. Press Ctrl+C to cancel.")
    stage = "LOCAL_PROMPT"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            value = SecretStr(getpass("Analytics Token (hidden): "))
        stage = "GRANT"
        host = discover(value)
        del value
        stage = "LOCAL_RECEIPT"
        with os.fdopen(os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(host + "\n")
        print("Discovered host:", host)
    except DiscoveryError as error:
        stage = str(error)
    except KeyboardInterrupt:
        stage = "CANCELLED"
    except Exception:
        pass
    else:
        return
    raise SystemExit(f"Discovery stopped [{stage}]. No WebSocket opened.")


if __name__ == "__main__":
    main()
