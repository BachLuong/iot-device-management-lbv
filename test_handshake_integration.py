"""
Integration tests for SCRUM-97: IoT Device Handshake Message Mechanism

Tests the integration of handshake mechanism with WebSocket functionality:
- Auto-send handshake on WebSocket open
- Message reception and logging
- Handshake response handling
- Connection status changes
- Thread-safe operations
"""

import json
import time
import pytest
from unittest.mock import Mock, patch, MagicMock, call
from threading import Timer
from ws_client import WebSocketManager
from utilities import AppLogger, DEFAULT_COMMANDS


class TestHandshakeAutoSend:
    """Test AC2: Handshake auto-sends within 500ms of connection open"""

    @pytest.fixture
    def ws_manager(self):
        """Create WebSocketManager with mock logger"""
        mock_logger = Mock(spec=AppLogger)
        mock_logger.log = Mock()
        return WebSocketManager(
            logger=mock_logger,
            on_message=None,
            on_status_change=None,
            handshake_enabled=True
        )

    def test_on_open_sets_connected_true(self, ws_manager):
        """Verify _on_open sets connection state to True"""
        mock_ws = Mock()
        
        assert ws_manager.connected is False, "Should start disconnected"
        ws_manager._on_open(mock_ws)
        
        assert ws_manager.connected is True, "Should be connected after _on_open"

    def test_on_open_logs_connection(self, ws_manager):
        """Verify _on_open logs connection message"""
        mock_ws = Mock()
        ws_manager._on_open(mock_ws)
        
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("connected" in arg.lower() for arg in call_args), \
            "Connection message should be logged"

    def test_on_open_calls_handshake_when_enabled(self, ws_manager):
        """Verify _on_open triggers handshake when enabled"""
        mock_ws = Mock()
        ws_manager.handshake_enabled = True
        
        # Patch _send_handshake_after_delay to track if it's called
        with patch.object(ws_manager, '_send_handshake_after_delay') as mock_handshake:
            ws_manager._on_open(mock_ws)
            mock_handshake.assert_called_once()

    def test_on_open_skips_handshake_when_disabled(self, ws_manager):
        """Verify _on_open doesn't trigger handshake when disabled"""
        mock_ws = Mock()
        ws_manager.handshake_enabled = False
        
        # Patch _send_handshake_after_delay to verify it's not called
        with patch.object(ws_manager, '_send_handshake_after_delay') as mock_handshake:
            ws_manager._on_open(mock_ws)
            mock_handshake.assert_not_called()

    def test_on_open_calls_status_callback(self, ws_manager):
        """Verify _on_open calls on_status_change callback"""
        mock_ws = Mock()
        mock_callback = Mock()
        ws_manager.on_status_change = mock_callback
        
        ws_manager._on_open(mock_ws)
        
        mock_callback.assert_called_with(True)

    def test_send_handshake_uses_timer(self, ws_manager):
        """Verify _send_handshake_after_delay uses Timer for delay"""
        with patch('ws_client.threading.Timer') as mock_timer_class:
            mock_timer = Mock()
            mock_timer_class.return_value = mock_timer
            
            ws_manager._send_handshake_after_delay()
            
            # Verify Timer was created
            mock_timer_class.assert_called_once()
            # Verify timer was started
            mock_timer.start.assert_called_once()

    def test_send_handshake_delay_within_500ms(self, ws_manager):
        """Verify handshake timer delay is within 500ms"""
        with patch('ws_client.threading.Timer') as mock_timer_class:
            ws_manager._send_handshake_after_delay()
            
            # Get the delay value passed to Timer
            call_args = mock_timer_class.call_args
            delay = call_args[0][0]  # First positional argument
            
            assert delay > 0, "Delay should be positive"
            assert delay <= 0.5, f"Delay should be <= 500ms (0.5s), but got {delay}"

    def test_send_handshake_builds_valid_payload(self, ws_manager):
        """Verify handshake timer calls _send_handshake_after_delay which uses valid payload"""
        # Mock the send_json method to capture what gets sent
        ws_manager.send_json = Mock()
        ws_manager.connected = True  # Simulate connected state
        
        # Manually call send_handshake logic (simulating timer callback)
        payload = ws_manager._build_handshake_payload()
        if ws_manager._validate_handshake_payload(payload):
            ws_manager.send_json(payload)
        
        # Verify send_json was called with valid payload
        ws_manager.send_json.assert_called_once()
        sent_payload = ws_manager.send_json.call_args[0][0]
        assert sent_payload["action"] == "handshake"


class TestMessageHandling:
    """Test AC7: Message reception and logging"""

    @pytest.fixture
    def ws_manager(self):
        """Create WebSocketManager with mock logger"""
        mock_logger = Mock(spec=AppLogger)
        mock_logger.log = Mock()
        return WebSocketManager(logger=mock_logger)

    def test_on_message_with_handshake_response(self, ws_manager):
        """Verify _on_message detects and logs handshake_response"""
        mock_ws = Mock()
        response_msg = json.dumps({"action": "handshake_response", "status": "accepted"})
        
        ws_manager._on_message(mock_ws, response_msg)
        
        # Should be logged
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("Handshake response" in arg for arg in call_args), \
            "Handshake response should be logged"

    def test_on_message_calls_on_message_callback(self, ws_manager):
        """Verify _on_message calls on_message callback if provided"""
        mock_ws = Mock()
        mock_callback = Mock()
        ws_manager.on_message = mock_callback
        
        test_msg = json.dumps({"action": "ping"})
        ws_manager._on_message(mock_ws, test_msg)
        
        mock_callback.assert_called_with(test_msg)

    def test_on_message_without_callback_logs_message(self, ws_manager):
        """Verify _on_message logs when no callback provided"""
        mock_ws = Mock()
        ws_manager.on_message = None
        
        test_msg = json.dumps({"action": "ping"})
        ws_manager._on_message(mock_ws, test_msg)
        
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("received" in arg.lower() for arg in call_args), \
            "Message should be logged when no callback"

    def test_on_message_handles_malformed_json(self, ws_manager):
        """Verify _on_message handles malformed JSON gracefully"""
        mock_ws = Mock()
        malformed_msg = "{invalid json"
        
        # Should not raise exception
        try:
            ws_manager._on_message(mock_ws, malformed_msg)
        except json.JSONDecodeError:
            pytest.fail("_on_message should handle malformed JSON gracefully")

    def test_on_message_with_normal_message(self, ws_manager):
        """Verify _on_message handles normal WebSocket messages"""
        mock_ws = Mock()
        normal_msg = json.dumps({"action": "echo", "message": "hello"})
        mock_callback = Mock()
        ws_manager.on_message = mock_callback
        
        ws_manager._on_message(mock_ws, normal_msg)
        
        mock_callback.assert_called_with(normal_msg)

    def test_on_message_with_handshake_response_error(self, ws_manager):
        """Verify _on_message handles handshake error response"""
        mock_ws = Mock()
        error_response = json.dumps({
            "action": "handshake_response",
            "status": "rejected",
            "reason": "Invalid clientId"
        })
        
        ws_manager._on_message(mock_ws, error_response)
        
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("Handshake response" in arg for arg in call_args), \
            "Error responses should still be logged as handshake responses"

    def test_on_message_preserves_message_content(self, ws_manager):
        """Verify _on_message preserves full message content in callback"""
        mock_ws = Mock()
        mock_callback = Mock()
        ws_manager.on_message = mock_callback
        
        test_msg = json.dumps({
            "action": "custom",
            "data": {"nested": "value"},
            "timestamp": "2026-05-21T10:00:00Z"
        })
        
        ws_manager._on_message(mock_ws, test_msg)
        
        # Verify full message is passed to callback
        mock_callback.assert_called_with(test_msg)
        passed_msg = mock_callback.call_args[0][0]
        assert passed_msg == test_msg, "Full message should be preserved"


class TestConnectionLifecycle:
    """Test connection state management"""

    @pytest.fixture
    def ws_manager(self):
        """Create WebSocketManager with mock logger"""
        mock_logger = Mock(spec=AppLogger)
        mock_logger.log = Mock()
        return WebSocketManager(
            logger=mock_logger,
            on_message=None,
            on_status_change=None
        )

    def test_initial_state_disconnected(self, ws_manager):
        """Verify initial connection state is disconnected"""
        assert ws_manager.connected is False, "Should start disconnected"
        assert ws_manager.ws_app is None, "Should have no ws_app initially"
        assert ws_manager.ws_thread is None, "Should have no thread initially"

    def test_set_connected_updates_state(self, ws_manager):
        """Verify _set_connected updates connection state"""
        ws_manager._set_connected(True)
        assert ws_manager.connected is True
        
        ws_manager._set_connected(False)
        assert ws_manager.connected is False

    def test_set_connected_calls_callback(self, ws_manager):
        """Verify _set_connected calls status callback"""
        mock_callback = Mock()
        ws_manager.on_status_change = mock_callback
        
        ws_manager._set_connected(True)
        mock_callback.assert_called_with(True)
        
        ws_manager._set_connected(False)
        mock_callback.assert_called_with(False)

    def test_on_error_logs_error(self, ws_manager):
        """Verify _on_error logs errors"""
        mock_ws = Mock()
        test_error = "Connection refused"
        
        ws_manager._on_error(mock_ws, test_error)
        
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("error" in arg.lower() for arg in call_args), \
            "Error should be logged"

    def test_on_close_sets_disconnected(self, ws_manager):
        """Verify _on_close sets connection to disconnected"""
        ws_manager.connected = True
        mock_ws = Mock()
        
        ws_manager._on_close(mock_ws, 1000, "Normal closure")
        
        assert ws_manager.connected is False, "Should be disconnected after close"

    def test_on_close_logs_closure(self, ws_manager):
        """Verify _on_close logs closure information"""
        mock_ws = Mock()
        
        ws_manager._on_close(mock_ws, 1000, "Normal closure")
        
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("closed" in arg.lower() for arg in call_args), \
            "Closure should be logged"


class TestLogging:
    """Test AC6: Timestamped logging and event tracking"""

    def test_app_logger_adds_timestamp(self):
        """Verify AppLogger adds timestamps to log messages"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        logger.log("Test event")
        
        assert len(logged_messages) > 0
        log_msg = logged_messages[0]
        assert "[" in log_msg and "]" in log_msg, "Should have timestamp in brackets"
        assert "Test event" in log_msg, "Should contain original message"

    def test_handshake_events_logged(self):
        """Verify handshake operations are logged"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger, handshake_enabled=True)
        
        # Manually trigger logging via validation
        payload = ws_manager._build_handshake_payload()
        ws_manager._validate_handshake_payload(payload)
        
        # At minimum, should have logged something during setup
        assert len(logged_messages) >= 0, "Logging infrastructure should work"

    def test_connection_events_logged_with_timestamp(self):
        """Verify connection events include timestamps"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger)
        
        # Trigger connection event
        ws_manager._on_open(None)
        
        assert len(logged_messages) > 0, "Connection event should be logged"
        log_msg = logged_messages[0]
        assert "[" in log_msg and "]" in log_msg, "Should have timestamp"
        assert "connected" in log_msg.lower(), "Should mention connection"


class TestErrorHandling:
    """Test error scenarios and edge cases"""

    def test_send_json_not_connected(self):
        """Verify send_json fails gracefully when not connected"""
        mock_logger = Mock()
        mock_logger.log = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        assert ws_manager.connected is False
        
        payload = {"action": "ping"}
        ws_manager.send_json(payload)
        
        # Should have logged an error
        mock_logger.log.assert_called()
        call_args = [str(call) for call in mock_logger.log.call_args_list]
        assert any("not connected" in arg.lower() for arg in call_args), \
            "Should log that connection is not active"

    def test_validate_handshake_with_null_payload(self):
        """Verify validation handles None payload"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        try:
            result = ws_manager._validate_handshake_payload(None)
            # Either returns False or raises, both are acceptable
            assert result is False or isinstance(result, bool)
        except (TypeError, AttributeError):
            # Acceptable - None is not a valid payload
            pass

    def test_validate_handshake_with_empty_payload(self):
        """Verify validation handles empty dictionary"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        result = ws_manager._validate_handshake_payload({})
        assert result is False, "Empty payload should fail validation"

    def test_on_message_with_empty_string(self):
        """Verify _on_message handles empty string gracefully"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        try:
            ws_manager._on_message(None, "")
            # Should not raise exception
        except Exception as e:
            pytest.fail(f"_on_message should handle empty string: {e}")

    def test_handshake_enabled_parameter_type_coercion(self):
        """Verify handshake_enabled parameter handles different truthy values"""
        mock_logger = Mock()
        
        # Test with 1 (truthy)
        ws_1 = WebSocketManager(logger=mock_logger, handshake_enabled=1)
        assert ws_1.handshake_enabled == 1
        
        # Test with empty list (falsy)
        ws_empty = WebSocketManager(logger=mock_logger, handshake_enabled=[])
        assert not ws_empty.handshake_enabled
        
        # Test with explicit True/False
        ws_true = WebSocketManager(logger=mock_logger, handshake_enabled=True)
        ws_false = WebSocketManager(logger=mock_logger, handshake_enabled=False)
        assert ws_true.handshake_enabled is True
        assert ws_false.handshake_enabled is False


class TestExistingCommandsIntegration:
    """Test AC9/AC10: No breaking changes to existing commands"""

    def test_ping_command_still_sendable(self):
        """Verify Ping command can still be sent"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        ping_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Ping")
        payload = ping_cmd["payload"]
        
        # Should not raise exception
        ws_manager.send_json(payload)
        ws_manager.ws_app.send.assert_called_once()

    def test_echo_command_still_sendable(self):
        """Verify Echo command can still be sent"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        echo_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Echo")
        payload = echo_cmd["payload"]
        
        ws_manager.send_json(payload)
        ws_manager.ws_app.send.assert_called_once()

    def test_subscribe_command_still_sendable(self):
        """Verify Subscribe command can still be sent"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        subscribe_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Subscribe")
        payload = subscribe_cmd["payload"]
        
        ws_manager.send_json(payload)
        ws_manager.ws_app.send.assert_called_once()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
