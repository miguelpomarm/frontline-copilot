"""
Airtable REST API client — creates and queries tasks for store managers.

Uses raw `requests` to call the Airtable REST API directly. No SDK wrapper
because Airtable's API is simple enough that raw HTTP is more transparent
(and demonstrates real REST fluency for anyone reading the code).

Airtable API docs: https://airtable.com/developers/web/api/introduction
"""

from dataclasses import dataclass

import requests

from .models import Classification, Review


AIRTABLE_API_ROOT = "https://api.airtable.com/v0"


@dataclass
class Task:
    """A task record that lives in Airtable."""
    id: str
    url: str  # direct Airtable web URL, used to deep-link from Slack alerts


class AirtableClient:
    """
    Thin wrapper over the Airtable REST API for creating and querying tasks.

    Every task represents an actionable review the store manager should handle.
    """

    def __init__(self, api_key: str, base_id: str, table_name: str = "Tasks"):
        self.api_key = api_key
        self.base_id = base_id
        self.table_name = table_name

        self.table_url = f"{AIRTABLE_API_ROOT}/{base_id}/{table_name}"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def task_exists_for(self, review_id: str) -> bool:
        """Check if a task already exists for this review ID (idempotency)."""
        params = {
            "filterByFormula": f"{{Review ID}} = '{review_id}'",
            "maxRecords": 1,
        }
        response = requests.get(self.table_url, headers=self.headers, params=params)
        response.raise_for_status()
        return len(response.json().get("records", [])) > 0

    def create_task(self, review: Review, classification: Classification) -> Task:
        """Create a task record from a review + its classification."""
        payload = {
            "fields": {
                "Review ID": review.id,
                "Store": review.store_name,
                "Category": classification.category.value,
                "Severity": classification.severity,
                "Summary": classification.summary,
                "Review Text": review.text,
                "Author": review.author,
                "Date": review.date,
                "Status": "Open",
            }
        }
        response = requests.post(self.table_url, headers=self.headers, json=payload)
        response.raise_for_status()
        record = response.json()

        return Task(
            id=record["id"],
            url=f"https://airtable.com/{self.base_id}/{self.table_name}/{record['id']}",
        )

    def list_open_tasks(self, store_id: str | None = None) -> list[dict]:
        """
        List currently open tasks, sorted by severity (critical first).

        `store_id` is a case-insensitive substring match against the Store
        field, so callers can pass "brooklyn" or "times_square" without knowing
        the exact stored name.
        """
        formula_parts = ["{Status} = 'Open'"]
        if store_id:
            formula_parts.append(f"FIND(LOWER('{store_id}'), LOWER({{Store}}))")
        formula = "AND(" + ", ".join(formula_parts) + ")"

        params = {
            "filterByFormula": formula,
            "sort[0][field]": "Severity",
            "sort[0][direction]": "desc",
        }
        response = requests.get(self.table_url, headers=self.headers, params=params)
        response.raise_for_status()
        return response.json().get("records", [])
