"""
Unit tests for SCRUM-97: IoT Device Handshake Message Mechanism

Tests the individual components of the handshake system:
- Handshake payload structure in DEFAULT_COMMANDS
- Payload building via _build_handshake_payload()
- Payload validation via _validate_handshake_payload()
- Configuration options (handshake_enabled)
"""

import json
import pytest
from unittest.mock import Mock, MagicMock
from utilities import DEFAULT_COMMANDS, AppLogger
from ws_client import WebSocketManager


class TestHandshakeCommandStructure:
    """Test AC1: Handshake command exists in DEFAULT_COMMANDS with correct structure"""

    def test_handshake_command_exists(self):
        """Verify Handshake command is in DEFAULT_COMMANDS"""
        command_names = [cmd["name"] for cmd in DEFAULT_COMMANDS]
        assert "Handshake" in command_names, "Handshake command missing from DEFAULT_COMMANDS"

    def test_handshake_is_first_command(self):
        """Verify Handshake is the first command in DEFAULT_COMMANDS"""
        assert DEFAULT_COMMANDS[0]["name"] == "Handshake", "Handshake should be first command"

    def test_handshake_payload_structure(self):
        """Verify Handshake payload has all required fields"""
        handshake = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake["payload"]

        # Required fields
        assert payload.get("action") == "handshake", "action field must be 'handshake'"
        assert "clientId" in payload, "clientId field required"
        assert "version" in payload, "version field required"
        assert "capabilities" in payload, "capabilities field required"
        assert "sessionToken" in payload, "sessionToken field (optional) included"

    def test_handshake_payload_field_types(self):
        """Verify Handshake payload field types are correct"""
        handshake = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake["payload"]

        assert isinstance(payload["action"], str), "action must be string"
        assert isinstance(payload["clientId"], str), "clientId must be string"
        assert isinstance(payload["version"], str), "version must be string"
        assert isinstance(payload["capabilities"], list), "capabilities must be list"
        assert all(isinstance(cap, str) for cap in payload["capabilities"]), \
            "all capabilities must be strings"
        assert isinstance(payload["sessionToken"], str), "sessionToken must be string"

    def test_handshake_payload_is_json_serializable(self):
        """Verify Handshake payload can be JSON serialized"""
        handshake = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        payload = handshake["payload"]
        
        try:
            json_str = json.dumps(payload)
            assert json_str, "Payload should serialize to non-empty JSON"
            # Verify round-trip
            deserialized = json.loads(json_str)
            assert deserialized == payload, "Payload should survive JSON round-trip"
        except json.JSONDecodeError as e:
            pytest.fail(f"Handshake payload not JSON serializable: {e}")

    def test_handshake_capabilities_content(self):
        """Verify Handshake includes expected capabilities"""
        handshake = next(cmd for cmd in DEFAULT_COMMANDS if cmd["name"] == "Handshake")
        capabilities = handshake["payload"]["capabilities"]
        
        expected_capabilities = ["subscribe", "echo", "ping"]
        for cap in expected_capabilities:
            assert cap in capabilities, f"Capability '{cap}' should be in capabilities list"


class TestBuildHandshakePayload:
    """Test AC2/AC5: _build_handshake_payload() creates correct structure"""

    @pytest.fixture
    def ws_manager(self):
        """Create WebSocketManager with mock logger"""
        mock_logger = Mock(spec=AppLogger)
        mock_logger.log = Mock()
        return WebSocketManager(logger=mock_logger)

    def test_build_payload_returns_dict(self, ws_manager):
        """Verify _build_handshake_payload returns a dictionary"""
        payload = ws_manager._build_handshake_payload()
        assert isinstance(payload, dict), "Payload should be a dictionary"

    def test_build_payload_has_required_fields(self, ws_manager):
        """Verify built payload has all required fields"""
        payload = ws_manager._build_handshake_payload()
        
        required_fields = ["action", "clientId", "version", "capabilities", "sessionToken"]
        for field in required_fields:
            assert field in payload, f"Built payload missing required field: {field}"

    def test_build_payload_action_value(self, ws_manager):
        """Verify built payload has correct action value"""
        payload = ws_manager._build_handshake_payload()
        assert payload["action"] == "handshake", "action must be 'handshake'"

    def test_build_payload_client_id_value(self, ws_manager):
        """Verify built payload has default clientId"""
        payload = ws_manager._build_handshake_payload()
        assert payload["clientId"] == "device-123", "clientId should have default value"
        assert isinstance(payload["clientId"], str), "clientId should be string"

    def test_build_payload_version_value(self, ws_manager):
        """Verify built payload has version"""
        payload = ws_manager._build_handshake_payload()
        assert payload["version"] == "1.0", "version should be set"
        assert isinstance(payload["version"], str), "version should be string"

    def test_build_payload_capabilities_value(self, ws_manager):
        """Verify built payload has capabilities list"""
        payload = ws_manager._build_handshake_payload()
        capabilities = payload["capabilities"]
        
        assert isinstance(capabilities, list), "capabilities should be list"
        assert len(capabilities) > 0, "capabilities list should not be empty"
        assert "subscribe" in capabilities, "capabilities should include 'subscribe'"
        assert "echo" in capabilities, "capabilities should include 'echo'"
        assert "ping" in capabilities, "capabilities should include 'ping'"

    def test_build_payload_session_token_value(self, ws_manager):
        """Verify built payload has sessionToken"""
        payload = ws_manager._build_handshake_payload()
        assert "sessionToken" in payload, "sessionToken should be present"
        assert isinstance(payload["sessionToken"], str), "sessionToken should be string"

    def test_build_payload_is_json_serializable(self, ws_manager):
        """Verify built payload is JSON serializable"""
        payload = ws_manager._build_handshake_payload()
        try:
            json_str = json.dumps(payload)
            assert json_str, "Built payload should serialize to JSON"
        except json.JSONDecodeError as e:
            pytest.fail(f"Built payload not JSON serializable: {e}")

    def test_build_payload_consistent(self, ws_manager):
        """Verify _build_handshake_payload produces consistent results"""
        payload1 = ws_manager._build_handshake_payload()
        payload2 = ws_manager._build_handshake_payload()
        
        assert payload1 == payload2, "Multiple calls should produce identical payloads"


class TestValidateHandshakePayload:
    """Test AC5: _validate_handshake_payload() validation logic"""

    @pytest.fixture
    def ws_manager(self):
        """Create WebSocketManager with mock logger"""
        mock_logger = Mock(spec=AppLogger)
        mock_logger.log = Mock()
        return WebSocketManager(logger=mock_logger)

    def test_validate_valid_payload(self, ws_manager):
        """Verify validation passes for valid payload"""
        payload = {
            "action": "handshake",
            "clientId": "device-123",
            "version": "1.0",
            "capabilities": ["subscribe", "echo", "ping"],
            "sessionToken": "token-123"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is True, "Valid payload should pass validation"

    def test_validate_minimal_valid_payload(self, ws_manager):
        """Verify validation passes for minimal valid payload with only required fields"""
        payload = {
            "action": "handshake",
            "clientId": "device-123",
            "version": "1.0"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is True, "Payload with required fields only should pass"

    def test_validate_missing_action_field(self, ws_manager):
        """Verify validation fails when action field is missing"""
        payload = {
            "clientId": "device-123",
            "version": "1.0"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is False, "Validation should fail when action is missing"
        ws_manager.logger.log.assert_called()
        assert any("action" in str(call) for call in ws_manager.logger.log.call_args_list), \
            "Error should mention missing action field"

    def test_validate_missing_client_id_field(self, ws_manager):
        """Verify validation fails when clientId field is missing"""
        payload = {
            "action": "handshake",
            "version": "1.0"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is False, "Validation should fail when clientId is missing"

    def test_validate_missing_version_field(self, ws_manager):
        """Verify validation fails when version field is missing"""
        payload = {
            "action": "handshake",
            "clientId": "device-123"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is False, "Validation should fail when version is missing"

    def test_validate_action_not_string(self, ws_manager):
        """Verify validation fails when action is not a string"""
        payload = {
            "action": 123,  # Not a string
            "clientId": "device-123",
            "version": "1.0"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is False, "Validation should fail when action is not string"

    def test_validate_client_id_not_string(self, ws_manager):
        """Verify validation fails when clientId is not a string"""
        payload = {
            "action": "handshake",
            "clientId": 123,  # Not a string
            "version": "1.0"
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is False, "Validation should fail when clientId is not string"

    def test_validate_version_not_string(self, ws_manager):
        """Verify validation fails when version is not a string"""
        payload = {
            "action": "handshake",
            "clientId": "device-123",
            "version": 1.0  # Not a string
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is False, "Validation should fail when version is not string"

    def test_validate_logs_error_on_failure(self, ws_manager):
        """Verify validation error is logged"""
        payload = {
            "clientId": "device-123",
            "version": "1.0"
        }
        
        ws_manager._validate_handshake_payload(payload)
        ws_manager.logger.log.assert_called()
        call_args = [str(call) for call in ws_manager.logger.log.call_args_list]
        assert any("validation" in arg.lower() for arg in call_args), \
            "Validation failure should be logged"

    def test_validate_extra_fields_allowed(self, ws_manager):
        """Verify validation passes with extra fields present"""
        payload = {
            "action": "handshake",
            "clientId": "device-123",
            "version": "1.0",
            "extra_field": "value",
            "another_field": 123
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is True, "Extra fields should not cause validation to fail"

    def test_validate_capabilities_not_required(self, ws_manager):
        """Verify validation doesn't require capabilities field"""
        payload = {
            "action": "handshake",
            "clientId": "device-123",
            "version": "1.0"
            # Note: no capabilities field
        }
        
        result = ws_manager._validate_handshake_payload(payload)
        assert result is True, "Validation should pass without capabilities field"


class TestHandshakeConfiguration:
    """Test AC8: handshake_enabled configuration option"""

    def test_handshake_enabled_default_true(self):
        """Verify handshake_enabled defaults to True"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        assert ws_manager.handshake_enabled is True, "handshake_enabled should default to True"

    def test_handshake_enabled_can_be_true(self):
        """Verify handshake_enabled can be set to True"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger, handshake_enabled=True)
        
        assert ws_manager.handshake_enabled is True, "handshake_enabled should be True"

    def test_handshake_enabled_can_be_false(self):
        """Verify handshake_enabled can be set to False"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger, handshake_enabled=False)
        
        assert ws_manager.handshake_enabled is False, "handshake_enabled should be False"

    def test_handshake_enabled_affects_behavior(self):
        """Verify handshake_enabled setting is stored and accessible"""
        mock_logger = Mock()
        
        ws_enabled = WebSocketManager(logger=mock_logger, handshake_enabled=True)
        ws_disabled = WebSocketManager(logger=mock_logger, handshake_enabled=False)
        
        assert ws_enabled.handshake_enabled != ws_disabled.handshake_enabled, \
            "handshake_enabled should have different values based on configuration"

    def test_logger_called_during_validation(self):
        """Verify logger is called when validation fails"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        invalid_payload = {
            "clientId": "device-123",
            "version": "1.0"
            # Missing action
        }
        
        ws_manager._validate_handshake_payload(invalid_payload)
        mock_logger.log.assert_called()


class TestBackwardCompatibility:
    """Test AC9/AC10: Backward compatibility with existing code"""

    def test_websocket_manager_old_constructor_signature(self):
        """Verify WebSocketManager works with old constructor signature"""
        mock_logger = Mock()
        mock_on_message = Mock()
        mock_on_status_change = Mock()
        
        # Old signature without handshake_enabled parameter
        ws_manager = WebSocketManager(
            logger=mock_logger,
            on_message=mock_on_message,
            on_status_change=mock_on_status_change
        )
        
        assert ws_manager is not None, "Should be able to create with old signature"
        assert ws_manager.logger == mock_logger
        assert ws_manager.on_message == mock_on_message
        assert ws_manager.on_status_change == mock_on_status_change

    def test_websocket_manager_has_required_methods(self):
        """Verify WebSocketManager still has all required methods"""
        mock_logger = Mock()
        ws_manager = WebSocketManager(logger=mock_logger)
        
        required_methods = [
            "connect",
            "disconnect",
            "send_json",
            "_build_handshake_payload",
            "_validate_handshake_payload",
            "_send_handshake_after_delay",
            "_on_open",
            "_on_message",
            "_on_error",
            "_on_close"
        ]
        
        for method_name in required_methods:
            assert hasattr(ws_manager, method_name), \
                f"WebSocketManager should have {method_name} method"

    def test_existing_commands_unchanged(self):
        """Verify existing commands in DEFAULT_COMMANDS are unchanged"""
        expected_commands = {
            "Ping": {"action": "ping"},
            "Login": {"action": "login"},
            "Subscribe": {"action": "subscribe"},
            "Echo": {"action": "echo"},
        }
        
        for cmd in DEFAULT_COMMANDS:
            if cmd["name"] in expected_commands:
                payload = cmd["payload"]
                expected_action = expected_commands[cmd["name"]]["action"]
                assert payload.get("action") == expected_action, \
                    f"Command {cmd['name']} should have action '{expected_action}'"

    def test_app_logger_still_works(self):
        """Verify AppLogger continues to work"""
        logged_messages = []
        
        def capture_log(msg):
            logged_messages.append(msg)
        
        logger = AppLogger(capture_log)
        logger.log("Test message")
        
        assert len(logged_messages) > 0, "Logger should capture messages"
        assert "Test message" in logged_messages[0], "Logger should preserve message content"
        assert "[" in logged_messages[0] and "]" in logged_messages[0], \
            "Logger should add timestamp"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
