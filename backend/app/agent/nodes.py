
import json
import re
from typing import Dict, Any, List

from ..tools import AVAILABLE_TOOLS, TOOL_DEFINITIONS, mock_environment
from ..rag.embedding_rag import embedding_rag
from ..llm import groq_llm
from .state import AgentState


MAX_STEPS = 6

SYSTEM_PROMPT = """You are an AI IT Support Resolution Agent.

Use the retrieved SOP and approved tools to troubleshoot the employee's issue.

Rules:
1. Use only tools relevant to the ticket category and only the tools provided to you.
2. Follow the retrieved SOP and consider the employee ticket and all previous tool results.
3. Choose only the next appropriate action; do not assume a tool has succeeded before seeing its result.
4. For VPN issues:
   - Check the VPN connection status first.
   - If disconnected, investigate the client certificate.
   - If the certificate is valid, attempt VPN recovery.
   - Check the VPN connection status again after recovery.
   - Resolve only after the final status confirms the VPN is connected.
   - Escalate if recovery fails or the certificate is invalid.
5. For password issues, check the password status first. Reset only when the status is expired or locked. After a successful reset, check the status again.
6. For password issues, do not claim the ticket is resolved. The employee must log in with the temporary password; the application verifies that separately.
7. Never claim an issue is resolved without verification.
8. If remediation fails or the issue is outside the approved scope, escalate to the appropriate support team.
9. Do not perform unrelated actions.
10. Select the next tool based on the actual ticket, SOP and previous tool results. Do not assume a fixed tool sequence.
"""


ALLOWED_TOOLS = {
    "vpn": {
        "check_vpn_status",
        "check_certificate",
        "restart_vpn",
    },
    "password": {
        "check_password_status",
        "reset_password",
        "mock_login",
    },
}


def get_allowed_tool_definitions(issue_type: str) -> List[Dict[str, Any]]:
    """Return only the tools permitted for the identified issue type."""

    allowed_names = ALLOWED_TOOLS.get(issue_type, set())

    return [
        definition
        for definition in TOOL_DEFINITIONS
        if definition.get("function", {}).get("name") in allowed_names
    ]


SUPPORTED_ISSUE_TYPES = {
    "vpn",
    "password",
    "mfa",
    "network",
    "outage",
    "unknown",
}


def classify_issue_node(state: AgentState) -> AgentState:
    """Classify the employee ticket with the LLM before SOP retrieval."""

    ticket = state.get("ticket", "").strip()
    events = list(state.get("events", []))

    issue_type = "unknown"
    confidence = 0.0
    classification_reason = ""
    classification_source = "llm"

    classification_prompt = [
        {
            "role": "system",
            "content": (
                "You classify IT support tickets. Choose exactly one category from "
                "vpn, password, mfa, network, outage, unknown. "
                "vpn: corporate VPN connection/tunnel/client/certificate problems. "
                "password: expired/locked password, credentials, login due to password. "
                "mfa: authenticator, OTP, verification code, second-factor problems. "
                "network: firewall, ports, IP access, gateways, general connectivity "
                "that is not specifically VPN. "
                "outage: a service/system-wide outage or multiple users affected. "
                "unknown: insufficient information or unrelated issue. "
                "Use the user's meaning, not just keyword matching. If multiple apply, "
                "choose the primary issue. Return ONLY valid JSON with keys "
                "issue_type, confidence (0 to 1), and reason. Do not invent facts."
            ),
        },
        {"role": "user", "content": f"Ticket: {ticket}"},
    ]

    if not groq_llm.is_configured():
        classification_source = "llm_unavailable"
        classification_reason = "Groq is not configured."
    else:
        try:
            response = groq_llm.chat_completion(
                messages=classification_prompt
            )

            content = response["choices"][0]["message"].get("content", "")
            match = re.search(r"\{.*\}", content, re.DOTALL)
            parsed = json.loads(match.group(0) if match else content)

            candidate = str(
                parsed.get("issue_type", "unknown")
            ).strip().lower()

            candidate_confidence = float(
                parsed.get("confidence", 0.0)
            )

            if (
                candidate in SUPPORTED_ISSUE_TYPES
                and 0.0 <= candidate_confidence <= 1.0
            ):
                issue_type = candidate
                confidence = candidate_confidence
                classification_reason = str(
                    parsed.get("reason", "")
                )[:500]
            else:
                raise ValueError(
                    "LLM returned an unsupported category or confidence value."
                )

        except Exception as error:
            classification_source = "llm_error"
            classification_reason = (
                f"LLM classification failed: {str(error)}"
            )

    events.append({
        "step": len(events) + 1,
        "event_type": "ticket_received",
        "description": f'Ticket received: "{ticket}"',
        "details": {"ticket": ticket},
    })

    events.append({
        "step": len(events) + 1,
        "event_type": "issue_classified",
        "description": (
            f"Issue classified as {issue_type.upper()} using "
            f"{classification_source.replace('_', ' ')} "
            f"(confidence: {confidence:.2f})."
        ),
        "details": {
            "issue_type": issue_type,
            "confidence": round(confidence, 4),
            "reason": classification_reason,
            "source": classification_source,
        },
    })

    return {
        **state,
        "issue_type": issue_type,
        "classification_confidence": confidence,
        "classification_reason": classification_reason,
        "classification_source": classification_source,
        "events": events,
    }


def retrieve_knowledge_node(state: AgentState) -> AgentState:
    """Retrieve relevant SOP knowledge using the embedding-based RAG system."""

    ticket = state.get("ticket", "")
    issue_type = state.get("issue_type", "unknown")

    scored = embedding_rag.retrieve_scored(
        ticket,
        issue_type=issue_type,
    )

    knowledge = []

    if scored:
        knowledge.append(scored[0]["content"])

    events = list(state.get("events", []))

    retrieval_matches = [
        {
            "score": round(result["score"], 4),
            "content": result["content"][:200],
        }
        for result in scored
    ]

    if knowledge:
        events.append({
            "step": len(events) + 1,
            "event_type": "rag_retrieved",
            "description": (
                f"RAG retrieved {len(knowledge)} SOP article(s). "
                f"Top score: {retrieval_matches[0]['score']}. "
                f"Issue type: {issue_type.upper()}"
            ),
            "details": {
                "knowledge": knowledge,
                "issue_type": issue_type,
                "retrieval_matches": retrieval_matches,
            },
        })
    else:
        events.append({
            "step": len(events) + 1,
            "event_type": "rag_retrieved",
            "description": "No relevant SOP knowledge was retrieved.",
            "details": {
                "knowledge": [],
                "retrieval_matches": [],
            },
        })

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                f"Employee Ticket: {ticket}\n\n"
                f"Retrieved SOP Knowledge:\n"
                f"{chr(10).join(knowledge) if knowledge else 'No matching SOP found.'}"
            ),
        },
    ]

    return {
        **state,
        "knowledge": knowledge,
        "issue_type": issue_type,
        "messages": messages,
        "events": events,
        "attempt_count": 0,
        "actions_taken": state.get("actions_taken", []),
        "tool_results": state.get("tool_results", []),
        "status": "IN_PROGRESS",
    }


def llm_reasoning_node(state: AgentState) -> AgentState:
    """Ask Groq to select the next tool or determine the final outcome."""

    events = list(state.get("events", []))
    knowledge = state.get("knowledge", [])
    issue_type = state.get("issue_type", "unknown")
    actions_taken = list(state.get("actions_taken", []))
    tool_results = list(state.get("tool_results", []))
    messages = list(state.get("messages", []))

    attempt_count = state.get("attempt_count", 0) + 1

    def escalate(
        reason: str,
        team: str = "Tier 2 IT Support",
    ) -> AgentState:
        events.append({
            "step": len(events) + 1,
            "event_type": "escalation",
            "description": f"{reason} Escalating to {team}.",
            "details": {
                "reason": reason,
                "team": team,
            },
        })

        return {
            **state,
            "status": "ESCALATE",
            "reason": reason,
            "resolution": None,
            "events": events,
            "attempt_count": attempt_count,
        }

    # Check whether relevant SOP knowledge is available.
    if not knowledge or issue_type == "unknown":
        return escalate(
            "No relevant SOP or approved automation is available."
        )

    # These categories require human support.
    escalation_teams = {
        "network": "Tier 2 Network Operations & Firewall Team",
        "mfa": "Tier 2 Information Security & IAM Team",
        "outage": "Tier 2/3 Incident Management Team",
    }

    if issue_type in escalation_teams:
        return escalate(
            f"Automated remediation is not enabled for {issue_type.upper()} issues.",
            escalation_teams[issue_type],
        )

    if issue_type not in ALLOWED_TOOLS:
        return escalate("Unsupported issue category.")

    # Enforce the maximum number of tool executions.
    if len(actions_taken) >= MAX_STEPS:
        return escalate(
            f"Maximum troubleshooting actions ({MAX_STEPS}) reached."
        )

    # No deterministic tool-selection fallback.
    # Groq must make the next tool-selection decision.
    if not groq_llm.is_configured():
        return escalate(
            "Groq is not configured. AI tool selection is unavailable."
        )

    tool_name_to_call = None
    llm_decision_text = None

    try:
        allowed_definitions = get_allowed_tool_definitions(issue_type)

        response = groq_llm.chat_completion(
            messages=messages,
            tools=allowed_definitions,
            tool_choice="auto",
        )

        choice = response["choices"][0]["message"]

        if choice.get("tool_calls"):
            # Process one tool call at a time.
            tool_call = choice["tool_calls"][0]
            choice["tool_calls"] = [tool_call]

            requested_tool = tool_call["function"]["name"]

            if requested_tool not in ALLOWED_TOOLS[issue_type]:
                return escalate(
                    f"Groq requested an unapproved tool: {requested_tool}."
                )

            tool_name_to_call = requested_tool

        else:
            llm_decision_text = choice.get("content", "")

        messages.append(choice)

    except Exception as error:
        events.append({
            "step": len(events) + 1,
            "event_type": "llm_notice",
            "description": f"Groq decision failed: {str(error)}",
        })

        return escalate(
            "The AI agent could not obtain a valid decision from Groq."
        )

    # Enforce password safety rules in Python.
    if issue_type == "password" and tool_name_to_call:

        latest_password_status = next(
            (
                result
                for result in reversed(tool_results)
                if result.get("tool") == "check_password_status"
            ),
            None,
        )

        previous_reset = next(
            (
                result
                for result in reversed(tool_results)
                if result.get("tool") == "reset_password"
            ),
            None,
        )

        if tool_name_to_call == "reset_password":

            if latest_password_status is None:
                tool_name_to_call = "check_password_status"

            elif previous_reset and previous_reset.get("success"):
                tool_name_to_call = "check_password_status"

            elif latest_password_status.get(
                "password_status"
            ) not in {"expired", "locked"}:
                return escalate(
                    "Password reset was blocked because the account "
                    "is not expired or locked."
                )

    # Determine whether password reset and subsequent verification succeeded.
    if issue_type == "password":

        reset_index = next(
            (
                index
                for index in range(len(tool_results) - 1, -1, -1)
                if tool_results[index].get("tool") == "reset_password"
            ),
            None,
        )

        reset_result = (
            tool_results[reset_index]
            if reset_index is not None
            else None
        )

        reset_succeeded = bool(
            reset_result and reset_result.get("success") is True
        )

        verified_after_reset = (
            reset_succeeded
            and any(
                result.get("tool") == "check_password_status"
                and result.get("password_status") == "active"
                for result in tool_results[reset_index + 1:]
            )
        )

        if verified_after_reset:
            events.append({
                "step": len(events) + 1,
                "event_type": "verification",
                "description": (
                    "Password reset succeeded and account status is active. "
                    "Waiting for employee login."
                ),
                "details": {"verified": False},
            })

            return {
                **state,
                "status": "PENDING_LOGIN",
                "resolution": (
                    "Temporary password generated successfully. "
                    "Please log in using the displayed temporary password."
                ),
                "reason": None,
                "new_password": reset_result.get("new_password"),
                "events": events,
                "actions_taken": actions_taken,
                "tool_results": tool_results,
                "attempt_count": attempt_count,
                "verified": False,
            }

    # Execute the LLM-selected tool in the next graph node.
    if tool_name_to_call:

        if tool_name_to_call not in ALLOWED_TOOLS[issue_type]:
            return escalate(
                f"Tool {tool_name_to_call} is not allowed for {issue_type}."
            )

        if len(actions_taken) >= MAX_STEPS:
            return escalate(
                f"Maximum troubleshooting actions ({MAX_STEPS}) reached."
            )

        events.append({
            "step": len(events) + 1,
            "event_type": "tool_selected",
            "description": f"Agent selected tool: {tool_name_to_call}()",
            "details": {"tool": tool_name_to_call},
        })

        return {
            **state,
            "last_tool_name": tool_name_to_call,
            "attempt_count": attempt_count,
            "events": events,
            "messages": messages,
        }

    # Handle a request to wait for employee login.
    if llm_decision_text and "PENDING_LOGIN" in llm_decision_text.upper():

        reset_index = next(
            (
                index
                for index in range(len(tool_results) - 1, -1, -1)
                if tool_results[index].get("tool") == "reset_password"
            ),
            None,
        )

        reset_result = (
            tool_results[reset_index]
            if reset_index is not None
            else None
        )

        verified_after_reset = (
            reset_index is not None
            and reset_result is not None
            and reset_result.get("success", False)
            and any(
                result.get("tool") == "check_password_status"
                and result.get("password_status") == "active"
                for result in tool_results[reset_index + 1:]
            )
        )

        if not verified_after_reset:

            if reset_result and reset_result.get("success"):

                if len(actions_taken) >= MAX_STEPS:
                    return escalate(
                        "Password reset succeeded, but the account "
                        "status could not be verified."
                    )

                events.append({
                    "step": len(events) + 1,
                    "event_type": "tool_selected",
                    "description": (
                        "Verifying password status after the successful reset."
                    ),
                    "details": {
                        "tool": "check_password_status"
                    },
                })

                return {
                    **state,
                    "last_tool_name": "check_password_status",
                    "attempt_count": attempt_count,
                    "events": events,
                    "messages": messages,
                }

            return escalate(
                "The agent cannot request employee login because "
                "a successful password reset has not been verified."
            )

        events.append({
            "step": len(events) + 1,
            "event_type": "verification",
            "description": (
                "Temporary password generated. Waiting for employee login."
            ),
            "details": {"verified": False},
        })

        return {
            **state,
            "status": "PENDING_LOGIN",
            "resolution": (
                "Temporary password generated successfully. "
                "Please log in using the displayed temporary password."
            ),
            "reason": None,
            "new_password": (
                reset_result.get("new_password")
                if reset_result
                else getattr(mock_environment, "temp_password", None)
            ),
            "events": events,
            "actions_taken": actions_taken,
            "tool_results": tool_results,
            "attempt_count": attempt_count,
            "verified": False,
        }

    # Handle an LLM escalation decision.
    if llm_decision_text and "ESCALATE" in llm_decision_text.upper():
        return escalate(
            llm_decision_text.replace("STATUS: ESCALATE", "").strip()
        )

    # Resolve VPN only after the final status check confirms connection.
    if issue_type == "vpn":

        final_vpn_status = next(
            (
                result
                for result in reversed(tool_results)
                if result.get("tool") == "check_vpn_status"
            ),
            None,
        )

        restart_result = next(
            (
                result
                for result in reversed(tool_results)
                if result.get("tool") == "restart_vpn"
            ),
            None,
        )

        verified = (
            final_vpn_status is not None
            and final_vpn_status.get("status") == "connected"
            and (
                restart_result is None
                or restart_result.get("success", False)
            )
        )

        if verified:
            resolution_msg = (
                "VPN connection is active and has been successfully verified."
            )

            events.append({
                "step": len(events) + 1,
                "event_type": "verification",
                "description": "VPN connection verified as active.",
                "details": {"verified": True},
            })

            events.append({
                "step": len(events) + 1,
                "event_type": "resolved",
                "description": f"Ticket resolved: {resolution_msg}",
                "details": {"resolution": resolution_msg},
            })

            return {
                **state,
                "status": "RESOLVED",
                "resolution": resolution_msg,
                "reason": None,
                "events": events,
                "actions_taken": actions_taken,
                "tool_results": tool_results,
                "attempt_count": attempt_count,
                "verified": True,
            }

    # If Groq returned no tool call and no valid final decision, escalate.
    return escalate(
        "The AI agent did not select an approved tool or provide "
        "a valid final decision."
    )


def tool_execution_node(state: AgentState) -> AgentState:
    """Execute the selected approved tool."""

    tool_name = state.get("last_tool_name")

    actions_taken = list(state.get("actions_taken", []))
    tool_results = list(state.get("tool_results", []))
    events = list(state.get("events", []))
    messages = list(state.get("messages", []))

    issue_type = state.get("issue_type", "unknown")

    # Validate tool name and category before execution.
    if (
        not tool_name
        or tool_name not in AVAILABLE_TOOLS
        or tool_name not in ALLOWED_TOOLS.get(issue_type, set())
    ):
        events.append({
            "step": len(events) + 1,
            "event_type": "escalation",
            "description": (
                f"Tool {tool_name} is not approved for {issue_type}."
            ),
        })

        return {
            **state,
            "status": "ESCALATE",
            "reason": "An unapproved tool was requested.",
            "events": events,
        }

    # Execute the mock tool.
    tool_func = AVAILABLE_TOOLS[tool_name]
    result = tool_func()

    actions_taken.append(tool_name)
    tool_results.append(result)

    result_summary = (
        result.get("status")
        or result.get("password_status")
        or ("success" if result.get("success") else "failed")
    )

    events.append({
        "step": len(events) + 1,
        "event_type": "tool_result",
        "description": (
            f"Tool result for {tool_name}: {result_summary}"
        ),
        "details": result,
    })

    # Do not send generated temporary passwords to the LLM provider.
    llm_safe_result = dict(result)

    if tool_name == "reset_password":
        llm_safe_result.pop("new_password", None)
        llm_safe_result["temporary_password_generated"] = bool(
            result.get("success")
        )

    # Match the tool result to the corresponding Groq tool call.
    tool_call_id = None

    for message in reversed(messages):
        if message.get("role") == "assistant":
            for tool_call in message.get("tool_calls", []):
                if (
                    tool_call.get("function", {}).get("name")
                    == tool_name
                ):
                    tool_call_id = tool_call.get("id")
                    break

            if tool_call_id:
                break

    if tool_call_id:
        messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "name": tool_name,
            "content": json.dumps(llm_safe_result),
        })
    else:
        messages.append({
            "role": "user",
            "content": (
                f"Tool {tool_name} executed. "
                f"Result: {json.dumps(llm_safe_result)}"
            ),
        })

    return {
        **state,
        "actions_taken": actions_taken,
        "tool_results": tool_results,
        "events": events,
        "messages": messages,
        "last_tool_name": None,
    }
