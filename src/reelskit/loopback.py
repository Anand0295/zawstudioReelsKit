from __future__ import annotations

from http.server import ThreadingHTTPServer
from socketserver import TCPServer
from typing import override


class LoopbackServer(ThreadingHTTPServer):
    """HTTP server that starts at once. The standard one first asks DNS for the name of its own address."""

    @override
    def server_bind(self) -> None:
        TCPServer.server_bind(self)
        self.server_name, self.server_port = str(self.server_address[0]), int(self.server_address[1])
