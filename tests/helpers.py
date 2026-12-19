from contextlib import contextmanager
import socket
from unittest.mock import patch


@contextmanager
def patch_public_dns(public_ip: str = '93.184.216.34'):
    """Patch socket.getaddrinfo so named hosts resolve offline to a public IP."""
    def fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        lowered = (host or '').strip().lower()
        if lowered in ('localhost', '127.0.0.1', '::1'):
            ip = '127.0.0.1'
        elif lowered.startswith(('10.', '192.168.', '172.16.', '169.254.')):
            ip = lowered
        else:
            ip = public_ip
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, port or 80))]

    with patch('crawler_engine.safety.socket.getaddrinfo', side_effect=fake_getaddrinfo):
        yield
