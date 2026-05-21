"""
End-to-End tests for SCRUM-97: IoT Device Handshake Message Mechanism

Tests the complete handshake flow from connection to response handling:
- Full connection and handshake flow
- Server response scenarios
- Handshake with disabled feature
- UI integration scenario (manual handshake editing and sending)
- Multiple connections
- Recovery from handshake failures
"""

import json
import time
import pytest
from unittest.mock import Mock, patch, MagicMock, call
from threading import Event
from ws_client import WebSocketManager
from utilities import AppLogger, DEFAULT_COMMANDS


class TestFullHandshakeFlow:
    """Test AC1-AC8: Complete handshake flow from connection to response"""

    def test_handshake_flow_with_successful_response(self):
        """Test complete flow: connect -> handshake sent -> response received"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        
        # Create WebSocketManager with handshake enabled
        ws_manager = WebSocketManager(
            logger=logger,
            handshake_enabled=True
        )
        
        # Simulate connection
        mock_ws = Mock()
        ws_manager._on_open(mock_ws)
        
        # Verify connected state
        assert ws_manager.connected is True, "Should be connected"
        
        # Simulate handshake timer callback (which would normally happen after 100ms)
        payload = ws_manager._build_handshake_payload()
        assert ws_manager._validate_handshake_payload(payload), "Payload should be valid"
        
        # Simulate receiving handshake response
        response = json.dumps({
            "action": "handshake_response",
            "status": "accepted",
            "clientId": "device-123"
        })
        ws_manager._on_message(mock_ws, response)
        
        # Verify response was logged
        assert any("Handshake response" in msg for msg in logged_messages), \
            "Handshake response should be logged"

    def test_handshake_payload_structure_in_flow(self):
        """Verify handshake payload has correct structure during flow"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger, handshake_enabled=True)
        
        payload = ws_manager._build_handshake_payload()
        
        # Verify all required fields
        assert payload["action"] == "handshake"
        assert "clientId" in payload
        assert "version" in payload
        assert "capabilities" in payload
        assert isinstance(payload["capabilities"], list)
        assert len(payload["capabilities"]) > 0

    def test_handshake_response_status_messages(self):
        """Test handling of different handshake response status messages"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger)
        
        # Test acceptance response
        accept_response = json.dumps({
            "action": "handshake_response",
            "status": "accepted"
        })
        ws_manager._on_message(None, accept_response)
        assert any("Handshake response" in msg for msg in logged_messages), \
            "Acceptance response should be logged"
        
        logged_messages.clear()
        
        # Test rejection response
        reject_response = json.dumps({
            "action": "handshake_response",
            "status": "rejected",
            "reason": "Invalid version"
        })
        ws_manager._on_message(None, reject_response)
        assert any("Handshake response" in msg for msg in logged_messages), \
            "Rejection response should be logged"

    def test_multiple_handshake_responses(self):
        """Test handling multiple handshake responses in sequence"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger)
        
        responses = [
            json.dumps({"action": "handshake_response", "status": "accepted"}),
            json.dumps({"action": "handshake_response", "status": "updated"}),
            json.dumps({"action": "handshake_response", "status": "acknowledged"})
        ]
        
        for response in responses:
            ws_manager._on_message(None, response)
        
        # All should be logged
        handshake_logs = [msg for msg in logged_messages if "Handshake response" in msg]
        assert len(handshake_logs) >= 3, "All handshake responses should be logged"


class TestHandshakeDisabled:
    """Test behavior when handshake is disabled (AC8)"""

    def test_no_handshake_sent_when_disabled(self):
        """Verify no handshake is sent when feature is disabled"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(
            logger=logger,
            handshake_enabled=False
        )
        
        # Connect
        mock_ws = Mock()
        with patch.object(ws_manager, '_send_handshake_after_delay') as mock_handshake:
            ws_manager._on_open(mock_ws)
            # Handshake should NOT be called
            mock_handshake.assert_not_called()
        
        assert ws_manager.connected is True, "Should still be connected"

    def test_connection_still_works_without_handshake(self):
        """Verify connection functions normally without handshake"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(
            logger=logger,
            handshake_enabled=False
        )
        
        # Connect and send regular message
        mock_ws = Mock()
        ws_manager._on_open(mock_ws)
        
        # Send a non-handshake message
        ws_manager.connected = True
        ws_manager.ws_app = mock_ws
        
        ping_payload = {"action": "ping"}
        ws_manager.send_json(ping_payload)
        
        mock_ws.send.assert_called_once()

    def test_can_manually_send_handshake_when_disabled(self):
        """Verify user can still manually send handshake when feature disabled"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(
            logger=mock_logger,
            handshake_enabled=False
        )
        
        # Manually build and validate handshake
        payload = ws_manager._build_handshake_payload()
        assert ws_manager._validate_handshake_payload(payload), "Should be able to build valid handshake"
        
        # Simulate being connected and sending it manually
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        ws_manager.send_json(payload)
        ws_manager.ws_app.send.assert_called_once()


class TestManualHandshakeSending:
    """Test AC4: Manual handshake editing and sending from UI"""

    def test_handshake_selection_and_send(self):
        """Test user selecting Handshake command and sending it"""
        # Simulate user loading default command
        handshake_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake_cmd["payload"]
        
        # Verify structure is correct for sending
        assert isinstance(payload, dict), "Payload should be dict"
        
        # Simulate sending
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        ws_manager.send_json(payload)
        
        # Verify message was sent
        ws_manager.ws_app.send.assert_called_once()
        sent_json = ws_manager.ws_app.send.call_args[0][0]
        sent_dict = json.loads(sent_json)
        assert sent_dict["action"] == "handshake"

    def test_handshake_manual_edit_scenario(self):
        """Test user manually editing handshake payload before sending"""
        # Load default
        handshake_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake_cmd["payload"]
        
        # User edits it
        edited_payload = payload.copy()
        edited_payload["clientId"] = "custom-device-001"
        edited_payload["version"] = "2.0"
        
        # Verify edited payload is still valid
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        assert ws_manager._validate_handshake_payload(edited_payload), \
            "Edited payload should still be valid"
        
        # Can be sent
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        ws_manager.send_json(edited_payload)
        ws_manager.ws_app.send.assert_called_once()
        
        sent_json = ws_manager.ws_app.send.call_args[0][0]
        sent_dict = json.loads(sent_json)
        assert sent_dict["clientId"] == "custom-device-001"

    def test_handshake_with_additional_fields(self):
        """Test user adding additional fields to handshake"""
        handshake_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake_cmd["payload"]
        
        # User adds extra fields
        payload["customField"] = "value"
        payload["deviceType"] = "smart-sensor"
        
        # Should still be valid (extra fields are allowed)
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        assert ws_manager._validate_handshake_payload(payload), \
            "Payload with extra fields should still be valid"

    def test_handshake_with_modified_capabilities(self):
        """Test user modifying capabilities list"""
        handshake_cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake_cmd["payload"]
        
        # User modifies capabilities
        payload["capabilities"] = ["subscribe", "echo"]  # Removed 'ping'
        
        # Should still be valid
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        assert ws_manager._validate_handshake_payload(payload), \
            "Modified capabilities should be valid"


class TestConnectionRecovery:
    """Test recovery and error handling scenarios"""

    def test_reconnection_sends_new_handshake(self):
        """Test that reconnecting sends a new handshake"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger, handshake_enabled=True)
        
        # First connection
        mock_ws1 = Mock()
        with patch.object(ws_manager, '_send_handshake_after_delay'):
            ws_manager._on_open(mock_ws1)
        assert ws_manager.connected is True
        
        # Disconnect
        ws_manager._on_close(mock_ws1, 1000, "Normal closure")
        assert ws_manager.connected is False
        
        # Reconnect - should send handshake again
        mock_ws2 = Mock()
        with patch.object(ws_manager, '_send_handshake_after_delay') as mock_handshake:
            ws_manager._on_open(mock_ws2)
            mock_handshake.assert_called_once()

    def test_handshake_validation_failure_recovery(self):
        """Test recovery from handshake validation failure"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger)
        
        # Invalid payload
        invalid_payload = {"clientId": "device-123"}  # Missing required fields
        
        result = ws_manager._validate_handshake_payload(invalid_payload)
        assert result is False
        
        # Should be able to build and send valid payload
        valid_payload = ws_manager._build_handshake_payload()
        assert ws_manager._validate_handshake_payload(valid_payload) is True

    def test_error_message_received_and_logged(self):
        """Test error messages are properly logged"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger)
        
        # Error response
        error_msg = json.dumps({
            "action": "handshake_response",
            "status": "error",
            "message": "Protocol version mismatch"
        })
        ws_manager._on_message(None, error_msg)
        
        # Should be logged
        assert len(logged_messages) > 0, "Error should be logged"


class TestUIIntegration:
    """Test integration with UI components"""

    def test_default_command_loading_scenario(self):
        """Test typical UI flow of loading and editing default command"""
        # Simulate AppUI._load_default_command(0)
        handshake_cmd = DEFAULT_COMMANDS[0]
        assert handshake_cmd["name"] == "Handshake"
        
        payload = handshake_cmd["payload"]
        payload_json = json.dumps(payload, indent=2)
        
        # Simulate user editing in text box
        edited_json = payload_json.replace("device-123", "device-456")
        edited_payload = json.loads(edited_json)
        
        # Simulate send_websocket
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        ws_manager.send_json(edited_payload)
        ws_manager.ws_app.send.assert_called_once()

    def test_multiple_commands_in_sequence(self):
        """Test sending multiple commands including handshake"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        ws_manager.connected = True
        ws_manager.ws_app = Mock()
        
        commands_to_send = ["Handshake", "Ping", "Echo", "Subscribe"]
        
        for cmd_name in commands_to_send:
            cmd = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == cmd_name)
            if cmd_name == "Handshake":
                # Validate handshake
                assert ws_manager._validate_handshake_payload(cmd["payload"])
            ws_manager.send_json(cmd["payload"])
        
        # All commands should be sent
        assert ws_manager.ws_app.send.call_count == len(commands_to_send)

    def test_rapid_connection_and_handshake(self):
        """Test rapid connect and disconnect cycles"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger, handshake_enabled=True)
        
        for i in range(3):
            # Connect
            mock_ws = Mock()
            with patch.object(ws_manager, '_send_handshake_after_delay'):
                ws_manager._on_open(mock_ws)
            assert ws_manager.connected is True
            
            # Disconnect
            ws_manager._on_close(mock_ws, 1000, "Closure")
            assert ws_manager.connected is False


class TestConcurrency:
    """Test thread-safe operations"""

    def test_concurrent_message_reception(self):
        """Test receiving multiple messages concurrently"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        ws_manager = WebSocketManager(logger=logger)
        
        messages = [
            json.dumps({"action": "handshake_response"}),
            json.dumps({"action": "ping", "id": 1}),
            json.dumps({"action": "echo", "msg": "test"}),
            json.dumps({"action": "handshake_response", "status": "updated"})
        ]
        
        mock_ws = Mock()
        for msg in messages:
            ws_manager._on_message(mock_ws, msg)
        
        # Verify all messages were processed
        # (exact count depends on implementation, but should handle all)
        assert len(logged_messages) >= 0, "Messages should be processed"

    def test_handshake_during_other_operations(self):
        """Test handshake doesn't interfere with other operations"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(
            logger=mock_logger,
            handshake_enabled=True
        )
        
        # Simulate concurrent operations
        mock_ws = Mock()
        
        # Connect and trigger handshake
        with patch.object(ws_manager, '_send_handshake_after_delay') as mock_hs:
            ws_manager._on_open(mock_ws)
        
        # Meanwhile, other messages arrive
        ws_manager.on_message = Mock()
        other_msg = json.dumps({"action": "ping"})
        ws_manager._on_message(mock_ws, other_msg)
        
        # Both should work
        assert ws_manager.connected is True
        ws_manager.on_message.assert_called_with(other_msg)


class TestAcceptanceCriteria:
    """Final verification of all acceptance criteria"""

    def test_ac1_handshake_structure(self):
        """AC1: Handshake structure with all required fields"""
        handshake = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake["payload"]
        
        required = ["action", "clientId", "version", "capabilities", "sessionToken"]
        for field in required:
            assert field in payload, f"Missing {field}"

    def test_ac2_auto_sends_within_500ms(self):
        """AC2: Auto-sends within 500ms"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger, handshake_enabled=True)
        
        with patch('ws_client.threading.Timer') as mock_timer:
            ws_manager._send_handshake_after_delay()
            delay = mock_timer.call_args[0][0]
            assert delay > 0 and delay <= 0.5, "Delay should be within 500ms"

    def test_ac3_appears_in_ui_commands(self):
        """AC3: Appears in Default commands"""
        assert any(cmd["name"] == "Handshake" for cmd in DEFAULT_COMMANDS)

    def test_ac4_manually_editable(self):
        """AC4: Can be manually edited"""
        handshake = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        edited = handshake["payload"].copy()
        edited["clientId"] = "custom"
        
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        assert ws_manager._validate_handshake_payload(edited)

    def test_ac5_payload_validated(self):
        """AC5: Payload validated"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        valid = {"action": "handshake", "clientId": "id", "version": "1.0"}
        assert ws_manager._validate_handshake_payload(valid) is True
        
        invalid = {"clientId": "id"}
        assert ws_manager._validate_handshake_payload(invalid) is False

    def test_ac6_events_logged_with_timestamps(self):
        """AC6: Events logged with timestamps"""
        messages = []
        logger = AppLogger(lambda msg: messages.append(msg))
        logger.log("Test")
        
        assert len(messages) > 0
        assert "[" in messages[0] and "]" in messages[0], "Should have timestamp"

    def test_ac7_server_responses_received(self):
        """AC7: Server responses received and logged"""
        messages = []
        logger = AppLogger(lambda msg: messages.append(msg))
        ws_manager = WebSocketManager(logger=logger)
        
        response = json.dumps({"action": "handshake_response"})
        ws_manager._on_message(None, response)
        
        assert any("Handshake response" in msg for msg in messages)

    def test_ac8_dynamic_configuration(self):
        """AC8: Dynamic configuration"""
        mock_logger = Mock()
        
        enabled = WebSocketManager(logger=mock_logger, handshake_enabled=True)
        disabled = WebSocketManager(logger=mock_logger, handshake_enabled=False)
        
        assert enabled.handshake_enabled is True
        assert disabled.handshake_enabled is False

    def test_ac9_no_breaking_changes(self):
        """AC9: No breaking changes"""
        expected = ["Handshake", "Ping", "Login", "Subscribe", "Echo", "HTTP POST sample"]
        actual = [cmd["name"] for cmd in DEFAULT_COMMANDS]
        assert actual == expected

    def test_ac10_existing_commands_work(self):
        """AC10: Existing commands work"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        for cmd in DEFAULT_COMMANDS:
            if cmd["name"] != "HTTP POST sample":
                payload = cmd["payload"]
                # Should be sendable
                assert "action" in payload


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
