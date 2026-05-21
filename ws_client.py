import json
import threading
from typing import Callable, Optional

from websocket import WebSocketApp


class WebSocketManager:
    def __init__(
        self,
        logger,
        on_message: Optional[Callable[[str], None]] = None,
        on_status_change: Optional[Callable[[bool], None]] = None,
        handshake_enabled: bool = True,
    ) -> None:
        self.logger = logger
        self.on_message = on_message
        self.on_status_change = on_status_change
        self.handshake_enabled = handshake_enabled
        self.ws_app = None
        self.ws_thread = None
        self.connected = False

    def connect(self, ws_url: str) -> None:
        if self.connected:
            self.logger.log("WebSocket is already connected.")
            return

        if not ws_url:
            self.logger.log("WebSocket URL is empty.")
            return

        self.logger.log(f"Connecting to WebSocket: {ws_url}")

        def run_ws() -> None:
            self.ws_app = WebSocketApp(
                ws_url,
                on_open=self._on_open,
                on_message=self._on_message,
                on_error=self._on_error,
                on_close=self._on_close,
            )
            try:
                self.ws_app.run_forever()
            except Exception as exc:
                self.logger.log(f"WebSocket run_forever exception: {exc}")

        self.ws_thread = threading.Thread(target=run_ws, daemon=True)
        self.ws_thread.start()

    def disconnect(self) -> None:
        if self.ws_app is None:
            self.logger.log("No active WebSocket connection.")
            return

        self.logger.log("Disconnecting WebSocket...")
        try:
            self.ws_app.close()
        except Exception as exc:
            self.logger.log(f"Disconnect error: {exc}")

    def send_json(self, payload: dict) -> None:
        if not self.connected or self.ws_app is None:
            self.logger.log("Cannot send via WebSocket: not connected.")
            return

        try:
            raw_payload = json.dumps(payload)
            self.ws_app.send(raw_payload)
            self.logger.log(f"Sent WebSocket message: {raw_payload}")
        except Exception as exc:
            self.logger.log(f"WebSocket send error: {exc}")

    def _build_handshake_payload(self) -> dict:
        """Build and validate handshake payload."""
        payload = {
            "action": "handshake",
            "clientId": "device-123",
            "version": "1.0",
            "capabilities": ["subscribe", "echo", "ping"],
            "sessionToken": "optional-token-here",
        }
        return payload

    def _validate_handshake_payload(self, payload: dict) -> bool:
        """Validate required fields in handshake payload."""
        required_fields = ["action", "clientId", "version"]
        for field in required_fields:
            if field not in payload:
                self.logger.log(f"Handshake validation failed: missing field '{field}'")
                return False
            if not isinstance(payload[field], str):
                self.logger.log(f"Handshake validation failed: field '{field}' must be string")
                return False
        return True

    def _send_handshake_after_delay(self) -> None:
        """Send handshake after a short delay (within 500ms)."""
        def send_handshake() -> None:
            try:
                payload = self._build_handshake_payload()
                if self._validate_handshake_payload(payload):
                    self.send_json(payload)
                    self.logger.log("Handshake message sent.")
                else:
                    self.logger.log("Handshake skipped due to validation failure.")
            except Exception as exc:
                self.logger.log(f"Handshake send error: {exc}")
        
        # Send after 100ms to ensure connection is fully established
        threading.Timer(0.1, send_handshake).start()


    def _set_connected(self, value: bool) -> None:
        self.connected = value
        if self.on_status_change:
            self.on_status_change(value)

    def _on_open(self, _ws) -> None:
        self._set_connected(True)
        self.logger.log("WebSocket connected.")
        
        # Auto-send handshake if enabled
        if self.handshake_enabled:
            self._send_handshake_after_delay()

    def _on_message(self, _ws, message: str) -> None:
        # Check if this is a handshake response
        try:
            msg_data = json.loads(message)
            if msg_data.get("action") == "handshake_response":
                self.logger.log(f"Handshake response received: {message}")
        except (json.JSONDecodeError, AttributeError):
            pass
        
        if self.on_message:
            self.on_message(message)
        else:
            self.logger.log(f"WebSocket received: {message}")

    def _on_error(self, _ws, error) -> None:
        self.logger.log(f"WebSocket error: {error}")

    def _on_close(self, _ws, close_status_code, close_msg) -> None:
        self._set_connected(False)
        self.logger.log(f"WebSocket closed. code={close_status_code}, message={close_msg}")
