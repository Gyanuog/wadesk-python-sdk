# WaDesk Python SDK

Zero-dependency Python 3.9+ SDK for the WaDesk WhatsApp Business Platform (`/v1` API & Webhooks). Works with Django, FastAPI, Flask, or plain scripts.

## Install

```bash
pip install "git+https://github.com/Gyanuog/wadesk-python-sdk.git"
```

## Usage

```python
from wadesk import WaDeskClient

client = WaDeskClient(api_key="wak_live_your_key")

client.send_template(
    to="919876543210",
    name="order_update",
    language="en_US",
    body_params=["Ravi", "#1042"],
    idempotency_key="order-1042-shipped",
)

# Verify X-WaDesk-Signature webhook
is_valid = WaDeskClient.verify_webhook_signature(
    raw_body=request_body,
    signature_header=headers.get("X-WaDesk-Signature"),
    secret="whsec_your_secret",
)
```
