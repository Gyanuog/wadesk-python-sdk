import hashlib
import hmac
import json
import time
import unittest
from wadesk import WaDeskClient


class TestWaDeskClient(unittest.TestCase):
    def test_verify_webhook_signature(self):
        secret = "whsec_test_123"
        body = json.dumps({"event": "message.received"})
        ts = int(time.time())
        sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()

        self.assertTrue(WaDeskClient.verify_webhook_signature(body, f"t={ts},v1={sig}", secret))
        self.assertFalse(WaDeskClient.verify_webhook_signature(body, f"t={ts},v1=bad", secret))
        self.assertFalse(WaDeskClient.verify_webhook_signature(body, f"t=1000,v1={sig}", secret, 300))


if __name__ == "__main__":
    unittest.main()
