"""
Data models for Frontline Copilot.

Two simple dataclasses represent the domain:
- Review: raw customer feedback from any source (mock, Google Places, etc.).
- Classification: the LLM's structured output for a single review.
"""

from dataclasses import dataclass
from enum import Enum


class Category(str, Enum):
    """
    Closed taxonomy the LLM must choose from.

    A fixed list gives consistent routing and downstream metrics. `OTHER` is
    the escape hatch for reviews that don't fit any bucket — reviewing it
    periodically surfaces new categories worth adding to the taxonomy.
    """
    FOOD_SAFETY = "Food Safety"
    STAFF_BEHAVIOR = "Staff Behavior"
    EQUIPMENT = "Equipment"
    PRODUCT_QUALITY = "Product Quality"
    PRICING = "Pricing"
    FACILITIES = "Facilities"
    APP_TECH = "App/Tech"
    POSITIVE = "Positive"
    OTHER = "Other"


# Severity thresholds. Tuned so the store manager isn't spammed.
ACTION_THRESHOLD = 3  # severity >= this creates a task in Airtable
ALERT_THRESHOLD = 4   # severity >= this also sends a real-time Slack alert


@dataclass
class Review:
    """A single customer review, source-agnostic."""
    id: str
    store_id: str
    store_name: str  # human-readable name, resolved by the source
    author: str
    date: str
    rating: int  # 1-5 stars as given by the customer
    text: str


@dataclass
class Classification:
    """Structured LLM output for a single review."""
    category: Category
    severity: int  # 1 (positive) to 5 (critical safety issue)
    summary: str  # one-line actionable summary for the store manager

    @property
    def action_required(self) -> bool:
        """True if this review should create a task in the tracking system."""
        return self.severity >= ACTION_THRESHOLD

    @property
    def alert_required(self) -> bool:
        """True if this review should trigger a real-time Slack alert."""
        return self.severity >= ALERT_THRESHOLD
