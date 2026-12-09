
from typing import Dict, Any
from .mock_env import mock_environment


def check_vpn_status() -> Dict[str, Any]:
    """Check current VPN adapter connection status."""
    connected = mock_environment.vpn_connected

    mock_environment.last_action = (
        f"Checked VPN status: {'connected' if connected else 'disconnected'}"
    )

    return {
        "tool": "check_vpn_status",
        "status": "connected" if connected else "disconnected",
        "details": (
            "VPN client interface is UP (10.200.4.15)."
            if connected
            else "VPN client interface is DOWN. No active tunnel detected."
        ),
    }


def check_certificate() -> Dict[str, Any]:
    """Verify the client machine certificate used for VPN authentication."""
    valid = mock_environment.certificate_valid

    mock_environment.last_action = (
        f"Checked client certificate: {'valid' if valid else 'invalid/expired'}"
    )

    return {
        "tool": "check_certificate",
        "certificate_valid": valid,
        "status": "valid" if valid else "expired_or_invalid",
        "details": (
            "Corporate device certificate is valid and trusted."
            if valid
            else "Device certificate has expired or its trust chain is invalid."
        ),
    }


def restart_vpn() -> Dict[str, Any]:
    """Attempt VPN service recovery and re-establish the tunnel."""

    mock_environment.last_action = "Starting VPN recovery procedure"

    # Stage 1: Validate the client certificate
    if not mock_environment.certificate_valid:
        mock_environment.last_action = (
            "VPN recovery failed: invalid machine certificate"
        )
        return {
            "tool": "restart_vpn",
            "success": False,
            "status": "disconnected",
            "stage": "certificate_validation",
            "error": (
                "Authentication failed. The device certificate is expired "
                "or invalid. Certificate renewal is required."
            ),
        }

    # Stage 2: Check VPN service health
    if not mock_environment.vpn_service_healthy:
        mock_environment.last_action = (
            "VPN recovery failed: tunnel service unavailable"
        )
        return {
            "tool": "restart_vpn",
            "success": False,
            "status": "disconnected",
            "stage": "service_restart",
            "error": (
                "VPN tunnel service is unavailable. "
                "The service could not be restarted."
            ),
        }

    # Stage 3: Simulate service restart
    mock_environment.last_action = "VPN tunnel service restarted successfully"

    # Stage 4: Simulate tunnel negotiation
    mock_environment.vpn_connected = True
    mock_environment.last_action = (
        "VPN recovery successful: tunnel established and connection verified"
    )

    return {
        "tool": "restart_vpn",
        "success": True,
        "status": "connected",
        "stages": [
            "Client certificate validated",
            "VPN tunnel service restarted",
            "Secure tunnel negotiation successful",
            "Corporate IP address assigned: 10.200.4.15",
        ],
        "details": (
            "VPN recovery completed successfully. "
            "The secure tunnel is active and an IP address has been assigned."
        ),
    }
