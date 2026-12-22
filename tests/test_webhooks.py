import json
import threading
import time
import unittest
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from reelskit.integrations.webhooks import (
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
        threading.Thread(target=server.serve_forever, daemon=True).start()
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
        with self.assertRaises(ValueError):
            make_server("0.0.0.0", 0, SECRET, self.received.append)


if __name__ == "__main__":
    unittest.main()
