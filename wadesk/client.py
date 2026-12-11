import hashlib
import hmac
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Dict, List, Optional, Union


class WaDeskError(Exception):
    def __init__(self, message: str, status: int = 0, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class WaDeskClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://wa-api.gyanu.online",
        default_from: Optional[str] = None,
        timeout: int = 15,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_from = default_from
        self.timeout = timeout

    def send_text(
        self,
        to: str,
        body: str,
        preview_url: bool = False,
        from_number: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "to": to,
            "type": "text",
            "text": {"body": body, "previewUrl": preview_url},
        }
        sender = from_number or self.default_from
        if sender:
            payload["from"] = sender
        return self.send_message(payload, idempotency_key=idempotency_key)

    def send_template(
        self,
        to: str,
        name: str,
        language: str = "en_US",
        body_params: Optional[List[str]] = None,
        header_params: Optional[List[str]] = None,
        header_media: Optional[Dict[str, Any]] = None,
        from_number: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        tpl: Dict[str, Any] = {"name": name, "language": language}
        if body_params:
            tpl["bodyParams"] = body_params
        if header_params:
            tpl["headerParams"] = header_params
        if header_media:
            tpl["headerMedia"] = header_media
        payload: Dict[str, Any] = {"to": to, "type": "template", "template": tpl}
        sender = from_number or self.default_from
        if sender:
            payload["from"] = sender
        return self.send_message(payload, idempotency_key=idempotency_key)

    def send_media(
        self,
        to: str,
        media_type: str,
        upload_id: str,
        caption: Optional[str] = None,
        from_number: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        media: Dict[str, Any] = {"id": upload_id}
        if caption:
            media["caption"] = caption
        payload: Dict[str, Any] = {"to": to, "type": media_type, "media": media}
        sender = from_number or self.default_from
        if sender:
            payload["from"] = sender
        return self.send_message(payload, idempotency_key=idempotency_key)

    def send_message(self, payload: Dict[str, Any], idempotency_key: Optional[str] = None) -> Dict[str, Any]:
        return self._request("POST", "/v1/messages", body=payload, idempotency_key=idempotency_key)

    def send_bulk(
        self,
        template_name: str,
        language: str,
        recipients: List[Dict[str, Any]],
        header_media: Optional[Dict[str, Any]] = None,
        from_number: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        tpl: Dict[str, Any] = {"name": template_name, "language": language}
        if header_media:
            tpl["headerMedia"] = header_media
        payload: Dict[str, Any] = {"template": tpl, "recipients": recipients}
        sender = from_number or self.default_from
        if sender:
            payload["from"] = sender
        return self._request("POST", "/v1/messages/bulk", body=payload, idempotency_key=idempotency_key)

    def upload_media(self, file_path: str) -> Dict[str, Any]:
        boundary = uuid.uuid4().hex
        filename = os.path.basename(file_path)
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        with open(file_path, "rb") as f:
            content = f.read()
        parts = [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
            f"Content-Type: {mime}\r\n\r\n".encode(),
            content,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        data = b"".join(parts)
        req = urllib.request.Request(
            f"{self.base_url}/v1/media",
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
            },
        )
        return self._send(req)

    def list_messages(self, query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self._request("GET", self._with_query("/v1/messages", query))

    def get_message(self, message_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/v1/messages/{urllib.parse.quote(message_id)}")

    def list_contacts(self, query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self._request("GET", self._with_query("/v1/contacts", query))

    def get_contact(self, wa_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/v1/contacts/{urllib.parse.quote(wa_id)}")

    def list_templates(self, query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self._request("GET", self._with_query("/v1/templates", query))

    @staticmethod
    def verify_webhook_signature(
        raw_body: Union[str, bytes],
        signature_header: Optional[str],
        secret: str,
        tolerance_seconds: int = 300,
    ) -> bool:
        if not signature_header or not secret:
            return False
        parts: Dict[str, str] = {}
        for seg in signature_header.split(","):
            if "=" in seg:
                k, v = seg.strip().split("=", 1)
                parts[k] = v
        ts_str = parts.get("t", "")
        sig = parts.get("v1", "")
        if not ts_str.isdigit() or not sig:
            return False
        ts = int(ts_str)
        if tolerance_seconds > 0 and abs(int(time.time()) - ts) > tolerance_seconds:
            return False
        body_str = raw_body.decode("utf-8") if isinstance(raw_body, bytes) else raw_body
        expected = hmac.new(secret.encode("utf-8"), f"{ts}.{body_str}".encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)

    def _with_query(self, path: str, query: Optional[Dict[str, Any]]) -> str:
        if not query:
            return path
        clean = {k: str(v) for k, v in query.items() if v is not None}
        return f"{path}?{urllib.parse.urlencode(clean)}" if clean else path

    def _request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, method=method, headers=headers)
        return self._send(req)

    def _send(self, req: urllib.request.Request) -> Dict[str, Any]:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                parsed = None
            msg = f"WaDesk API error ({err.code})"
            if isinstance(parsed, dict) and "message" in parsed:
                m = parsed["message"]
                msg = "; ".join(m) if isinstance(m, list) else str(m)
            raise WaDeskError(msg, status=err.code, body=parsed) from err
