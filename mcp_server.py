"""
MCP server — expose Frontline Copilot as tools any MCP client can invoke.

Ships three tools:
- triage_review: classify a single review inline
- list_open_tasks: read current open tasks from Airtable
- get_store_health: aggregate health snapshot for one store

Run locally with:
    python mcp_server.py

Add to Claude Desktop's config (~/Library/Application Support/Claude/
claude_desktop_config.json) to use it conversationally:

    {
      "mcpServers": {
        "frontline-copilot": {
          "command": "python",
          "args": ["/absolute/path/to/frontline-copilot/mcp_server.py"]
        }
      }
    }
"""

import os
from collections import Counter

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from frontline_copilot.airtable_client import AirtableClient
from frontline_copilot.classifier import Classifier
from frontline_copilot.models import Review


load_dotenv()

mcp = FastMCP("frontline-copilot")


# Clients are lazy-initialised so importing this module never fails, even if
# .env is missing. Failures surface at tool-invocation time with clear messages.
_classifier: Classifier | None = None
_airtable: AirtableClient | None = None


def _get_classifier() -> Classifier:
    global _classifier
    if _classifier is None:
        _classifier = Classifier(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _classifier


def _get_airtable() -> AirtableClient:
    global _airtable
    if _airtable is None:
        _airtable = AirtableClient(
            api_key=os.environ["AIRTABLE_API_KEY"],
            base_id=os.environ["AIRTABLE_BASE_ID"],
            table_name=os.environ.get("AIRTABLE_TABLE_NAME", "Tasks"),
        )
    return _airtable


@mcp.tool()
def triage_review(review_text: str, store_name: str = "Unknown Store") -> dict:
    """
    Classify a single customer review on the fly.

    Use this when a store manager wants an instant read on a review before it
    flows through the automated pipeline. Paste the text; get back the
    category, severity (1-5), and a recommended action.
    """
    review = Review(
        id="adhoc",
        store_id="adhoc",
        store_name=store_name,
        author="adhoc",
        date="",
        rating=0,
        text=review_text,
    )
    classification = _get_classifier().classify(review)
    return {
        "category": classification.category.value,
        "severity": classification.severity,
        "summary": classification.summary,
        "action_required": classification.action_required,
        "alert_required": classification.alert_required,
    }


@mcp.tool()
def list_open_tasks(store_id: str | None = None) -> list[dict]:
    """
    List currently open tasks, sorted by severity (critical first).

    Use this when a store manager asks "what's on my plate?" or wants
    outstanding issues for a specific location. Pass a partial store name
    (e.g. "brooklyn", "times_square") to filter; omit to see everything.
    """
    try:
        records = _get_airtable().list_open_tasks(store_id=store_id)
    except Exception as exc:
        return [{"error": f"Airtable unreachable: {exc}"}]

    return [
        {
            "task_id": r["id"],
            "store": r["fields"].get("Store"),
            "category": r["fields"].get("Category"),
            "severity": r["fields"].get("Severity"),
            "summary": r["fields"].get("Summary"),
        }
        for r in records
    ]


@mcp.tool()
def get_store_health(store_id: str) -> dict:
    """
    Aggregate health snapshot for a single store.

    Returns counts of open tasks by severity and the top open category, so the
    store manager can see at a glance whether the store is healthy or has a
    pattern of critical issues.
    """
    try:
        records = _get_airtable().list_open_tasks(store_id=store_id)
    except Exception as exc:
        return {"error": f"Airtable unreachable: {exc}"}

    if not records:
        return {
            "store_id": store_id,
            "open_tasks": 0,
            "status": "healthy",
            "message": "No open tasks. All quiet on this front.",
        }

    severities = [r["fields"].get("Severity", 0) for r in records]
    categories = [r["fields"].get("Category", "Unknown") for r in records]

    critical_count = sum(1 for s in severities if s >= 4)
    if critical_count > 0:
        status = "critical"
    elif len(records) > 3:
        status = "attention"
    else:
        status = "watch"

    return {
        "store_id": store_id,
        "open_tasks": len(records),
        "critical_tasks": critical_count,
        "top_category": Counter(categories).most_common(1)[0][0],
        "severity_breakdown": dict(Counter(severities)),
        "status": status,
    }


if __name__ == "__main__":
    mcp.run()
