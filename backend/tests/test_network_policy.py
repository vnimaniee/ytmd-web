import socket

import pytest
from pytest_socket import SocketConnectBlockedError


@pytest.mark.parametrize(
    "family,host",
    [
        (socket.AF_INET, "198.51.100.1"),
        (socket.AF_INET6, "2001:db8::1"),
        (socket.AF_INET, "music.youtube.com"),
    ],
)
def test_external_connections_are_blocked(family, host):
    # Documentation-only IPs and a hostname exercise both paths through the
    # guard. No DNS resolution or real connection should occur in this test.
    with socket.socket(family, socket.SOCK_STREAM) as connection:
        connection.settimeout(0.2)
        with pytest.warns(UserWarning, match="A test tried to use socket.socket.connect"):
            with pytest.raises(SocketConnectBlockedError):
                connection.connect((host, 443))


@pytest.mark.parametrize("family,host", [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")])
def test_loopback_connections_remain_available(family, host):
    # Windows event loops need loopback TCP for their internal wake-up socket.
    with socket.socket(family, socket.SOCK_STREAM) as server:
        server.settimeout(1)
        server.bind((host, 0))
        server.listen(1)
        with socket.socket(family, socket.SOCK_STREAM) as client:
            client.settimeout(1)
            client.connect(server.getsockname())
            peer, _ = server.accept()
            with peer:
                peer.settimeout(1)
                client.sendall(b"ok")
                assert peer.recv(2) == b"ok"
