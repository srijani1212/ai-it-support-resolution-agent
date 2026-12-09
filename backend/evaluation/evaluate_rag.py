import sys
from pathlib import Path
import re

# Add the backend folder to Python's import path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag.embedding_rag import embedding_rag


# Test questions and their expected relevant SOP IDs
test_cases = [
    # VPN
    {
        "query": "My VPN keeps disconnecting. How can I reconnect?",
        "expected": ["vpn-troubleshooting-sop"]
    },
    {
        "query": "I am getting VPN error 809.",
        "expected": ["vpn-troubleshooting-sop"]
    },
    {
        "query": "My VPN client is stuck and the tunnel is not connecting.",
        "expected": ["vpn-troubleshooting-sop"]
    },
    {
        "query": "My VPN certificate has expired.",
        "expected": ["vpn-troubleshooting-sop"]
    },

    # Password
    {
        "query": "My corporate password has expired.",
        "expected": ["password-reset-process"]
    },
    {
        "query": "My account is locked and I cannot log in.",
        "expected": ["password-reset-process"]
    },
    {
        "query": "How do I change my corporate login password?",
        "expected": ["password-reset-process"]
    },

    # MFA
    {
        "query": "My authenticator code is not working.",
        "expected": ["mfa-troubleshooting"]
    },
    {
        "query": "I lost my phone and cannot complete MFA verification.",
        "expected": ["mfa-troubleshooting"]
    },
    {
        "query": "My authentication token is out of sync.",
        "expected": ["mfa-troubleshooting"]
    },

    # Network
    {
        "query": "I cannot access the ERP server because a port is blocked.",
        "expected": ["network-firewall-issues"]
    },
    {
        "query": "My home IP address is not allowed to access the company network.",
        "expected": ["network-firewall-issues"]
    },
    {
        "query": "The firewall is blocking access to SQL on port 5432.",
        "expected": ["network-firewall-issues"]
    },

    # Outage
    {
        "query": "The internal portal is down for multiple employees.",
        "expected": ["known-outages"]
    },
    {
        "query": "The company email service is unavailable.",
        "expected": ["known-outages"]
    },
    {
        "query": "There is a major ERP outage affecting the entire region.",
        "expected": ["known-outages"]
    },

    # Escalation
    {
        "query": "Who should handle an unresolved technical issue?",
        "expected": ["escalation-matrix"]
    },
    {
        "query": "When should an IT issue be escalated to Tier 2?",
        "expected": ["escalation-matrix"]
    },
    {
        "query": "Who handles critical incidents affecting business continuity?",
        "expected": ["escalation-matrix"]
    }
]


TOP_K = 2

total_precision = 0
total_recall = 0
total_hits = 0

print("\n========== RAG EVALUATION ==========\n")

for test in test_cases:

    query = test["query"]
    expected_ids = set(test["expected"])

    # Retrieve the top 2 SOP documents
    results = embedding_rag.retrieve_scored(query, top_k=TOP_K)

    retrieved_ids = []

    print(f"\nQuery: {query}")
    print(f"Expected SOPs: {sorted(expected_ids)}")

    for result in results:

        match = re.search(
            r"\*\*ID:\*\*\s*([^\n]+)",
            result["content"]
        )

        if match:
            sop_id = match.group(1).strip()
            retrieved_ids.append(sop_id)

            print(f"  Retrieved SOP: {sop_id}")
            print(f"  Retrieval Score: {result['score']:.4f}")

    retrieved_set = set(retrieved_ids)

    # Count correctly retrieved SOPs
    relevant_count = len(expected_ids & retrieved_set)

    # Calculate evaluation metrics
    precision = relevant_count / TOP_K
    recall = relevant_count / len(expected_ids)
    hit = 1 if relevant_count > 0 else 0

    total_precision += precision
    total_recall += recall
    total_hits += hit

    print(f"Precision@{TOP_K}: {precision:.2f}")
    print(f"Recall@{TOP_K}: {recall:.2f}")
    print(f"Hit@{TOP_K}: {hit}")
    print("-" * 60)


# Calculate average evaluation results
count = len(test_cases)

print("\n========== OVERALL RESULTS ==========")
print(f"Total Test Queries: {count}")
print(f"Average Precision@{TOP_K}: {total_precision / count:.2f}")
print(f"Average Recall@{TOP_K}:    {total_recall / count:.2f}")
print(f"Hit Rate@{TOP_K}:          {total_hits / count:.2f}")
