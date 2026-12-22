"""Offline synthetic Sans-I/O WebSocket handshake probe. No network or credentials."""

from websockets.frames import Opcode
from websockets.server import ServerProtocol

from quantedge.market_data.providers.network import _Stream


class MemoryPeer:
    def __init__(self):
        self.server = ServerProtocol()
        self.events = []

    def settimeout(self, seconds):
        assert 0 < seconds <= 1

    def recv(self, size):
        return b"".join(self.server.data_to_send())

    def sendall(self, data):
        self.server.receive_data(data)
        for event in self.server.events_received():
            if self.server.state.name == "CONNECTING":
                self.server.send_response(self.server.accept(event))
            else:
                self.events.append(event)


def main():
    uri = "wss://fixture.upstox.com/fixture"
    peer = MemoryPeer()
    stream = _Stream(peer, uri, lambda: 1, 10)
    stream.send_binary(b"test")
    assert peer.events[0].opcode == Opcode.BINARY and peer.events[0].data == b"test"
    peer.server.send_ping(b"ping")
    peer.server.send_binary(b"data")
    events = iter(stream)
    assert next(events) == ("heartbeat", None)
    assert peer.events[-1].opcode == Opcode.PONG and peer.events[-1].data == b"ping"
    assert next(events) == ("binary", b"data")
    for case in ("text", "oversize", "fragment", "closed"):
        peer = MemoryPeer()
        stream = _Stream(peer, uri, lambda: 1, 10)
        if case == "text":
            peer.server.send_text(b"text")
        elif case == "oversize":
            peer.server.send_binary(b"x" * 11)
        elif case == "fragment":
            peer.server.send_binary(b"x", fin=False)
        else:
            peer.server.send_close(1000)
        try:
            next(iter(stream))
        except ConnectionError:
            continue
        raise AssertionError(case)
    print("Synthetic WebSocket handshake, ping/pong, binary and four negative cases passed.")


if __name__ == "__main__":
    main()
