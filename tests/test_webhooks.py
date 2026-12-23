import json
import socket
import threading
import time
import unittest
from http.client import HTTPConnection
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from reelskit.integrations.webhooks import (
    LOOPBACK,
    SIGNATURE_HEADER,
    TOLERANCE_S,
    SignatureError,
    WebhookError,
    make_server,
    parse_event,
    sign,
    verify,
)

SECRET = b"test-secret-0123456789"
BODY = b'{"type": "render.finished", "data": {"project": "demo"}}'
NOW = 1_800_000_000
POLL_S = 0.01


def has_ipv6() -> bool:
    try:
        socket.create_server(("::1", 0), family=socket.AF_INET6).close()
    except OSError:
        return False
    return True


class SignatureTests(unittest.TestCase):
    def test_signed_body_is_accepted(self) -> None:
        verify(SECRET, BODY, sign(SECRET, BODY, NOW), now=NOW)

    def test_wrong_secret_is_rejected(self) -> None:
        with self.assertRaisesRegex(WebhookError, "does not match"):
            verify(b"other-secret-0123456789", BODY, sign(SECRET, BODY, NOW), now=NOW)

    def test_malformed_signatures_are_rejected(self) -> None:
        headers = ("", "x", "t=,v1=", f"t={NOW}", "v1=ab", f"t={NOW},v1=", f"t={NOW},v1=é", f"t={NOW},v1=\udcff")
        for header in (*headers, "t=now,v1=ab", f"t={'9' * 5000},v1=ab"):
            with self.subTest(header=header[:30]), self.assertRaises(SignatureError):
                verify(SECRET, BODY, header, now=NOW)

    def test_unreadable_bodies_are_rejected(self) -> None:
        for body in (b"", b"\xff", b"[]", b'{"type": ["render.finished"], "data": 1}', b"[" * 60_000):
            with self.subTest(body=body[:30]), self.assertRaises(WebhookError):
                parse_event(body)

    def test_stale_timestamp_is_rejected(self) -> None:
        with self.assertRaisesRegex(WebhookError, "possible replay"):
            verify(SECRET, BODY, sign(SECRET, BODY, NOW), now=NOW + TOLERANCE_S + 1)

    def test_unknown_event_type_is_rejected(self) -> None:
        with self.assertRaises(WebhookError):
            parse_event(b'{"type": "evil", "data": {}}')


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.received: list[dict[str, Any]] = []
        server = self.enterContext(make_server("127.0.0.1", 0, SECRET, self.received.append))
        threading.Thread(target=server.serve_forever, args=[POLL_S], daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def post(self, body: bytes, signature: str) -> int:
        try:
            with urlopen(Request(self.url, data=body, headers={SIGNATURE_HEADER: signature})) as response:
                return int(response.status)
        except HTTPError as error:
            error.close()
            return error.code

    def test_valid_event_reaches_the_callback(self) -> None:
        self.assertEqual(self.post(BODY, sign(SECRET, BODY, int(time.time()))), 202)
        self.assertEqual(self.received, [json.loads(BODY)])

    def test_errors_use_the_right_http_status(self) -> None:
        self.assertEqual(self.post(BODY, ""), 401)
        self.assertEqual(self.post(b"{", sign(SECRET, b"{", int(time.time()))), 400)
        self.assertEqual(self.received, [])

    def test_non_ascii_signature_gets_a_reply(self) -> None:
        self.assertEqual(self.post(BODY, f"t={int(time.time())},v1=é"), 401)

    def test_public_bind_is_refused(self) -> None:
        for host in ("0.0.0.0", "::", "192.168.0.10", "example.com", ""):
            with self.subTest(host=host), self.assertRaisesRegex(ValueError, "only binds to"):
                make_server(host, 0, SECRET, self.received.append)

    def test_every_allowed_host_answers(self) -> None:
        for host in LOOPBACK:
            if host == "::1" and not has_ipv6():
                continue
            with self.subTest(host=host), make_server(host, 0, SECRET, self.received.append) as server:
                threading.Thread(target=server.serve_forever, args=[POLL_S], daemon=True).start()
                connection = HTTPConnection(str(server.server_address[0]), server.server_address[1], timeout=10)
                connection.request("POST", "/", BODY, {SIGNATURE_HEADER: sign(SECRET, BODY, int(time.time()))})
                self.assertEqual(connection.getresponse().status, 202)
                connection.close()
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
