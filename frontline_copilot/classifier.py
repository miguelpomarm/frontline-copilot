"""
Claude API integration — the classification brain.

Sends each review to Claude with a strict tool-use schema and gets back a
structured Classification. Using tool use (not prompt engineering) guarantees
schema-valid output and eliminates parsing bugs.

We use Haiku 4.5 by default: for a well-scoped classification task, it's
fast (sub-second), cheap (~$0.001 per review), and accurate enough. Cost
optimization is what a Forward Deployed Engineer thinks about.
"""

from anthropic import Anthropic

from .models import Category, Classification, Review


# Default model: Haiku 4.5 is the sweet spot for structured classification.
# Swap to claude-sonnet-4-6 if you need deeper reasoning on ambiguous cases.
DEFAULT_MODEL = "claude-haiku-4-5-20251001"


# Tool schema Claude must respect. Enum enforcement means it cannot invent
# a category outside the closed taxonomy defined in Category.
CLASSIFY_TOOL = {
    "name": "classify_review",
    "description": "Classify a single customer review from a retail store.",
    "input_schema": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": [c.value for c in Category],
                "description": "The single best-fit category from the closed taxonomy."
            },
            "severity": {
                "type": "integer",
                "minimum": 1,
                "maximum": 5,
                "description": (
                    "1 = positive feedback, 2 = minor complaint, "
                    "3 = recurring operational issue, 4 = serious problem, "
                    "5 = critical safety or reputational risk."
                )
            },
            "summary": {
                "type": "string",
                "description": (
                    "One short actionable sentence for the store manager. "
                    "Focus on what needs to happen, not on restating the review."
                )
            }
        },
        "required": ["category", "severity", "summary"]
    }
}


SYSTEM_PROMPT = """You are a retail operations AI assistant.

For each customer review, classify it by calling the classify_review tool.

Severity guide:
- 1: Positive feedback (praise, no action needed)
- 2: Minor complaint (nice to fix, not urgent)
- 3: Recurring operational issue (broken equipment, systemic app problems)
- 4: Serious problem (staff conduct, hygiene, spoiled products, angry customers)
- 5: Critical safety issue or reputational risk (injury, discrimination, health hazard)

Rules:
- Use "Other" only when the review genuinely doesn't fit any listed category.
  Do not force-fit. Other is monitored to expand the taxonomy later.
- Weigh the review text over the star rating. A 4-star review that mentions
  food safety is severity 5, not 2. A 1-star review complaining about music
  volume is severity 2, not 4.
- The summary must be an ACTION, not a description.
  Bad: "Customer says bathroom is dirty."
  Good: "Deep-clean bathroom and audit cleaning schedule at SoHo."
"""


class Classifier:
    """
    Classifies reviews using Claude via tool use for guaranteed structured output.
    """

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        self.client = Anthropic(api_key=api_key)
        self.model = model

    def classify(self, review: Review) -> Classification:
        """Send one review to Claude and parse the structured response."""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=[CLASSIFY_TOOL],
            tool_choice={"type": "tool", "name": "classify_review"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Store: {review.store_name}\n"
                        f"Customer rating: {review.rating}/5 stars\n"
                        f"Review text:\n{review.text}"
                    )
                }
            ]
        )

        # Extract the tool_use block. Because we forced tool_choice, there
        # must be exactly one; otherwise the API contract has been broken.
        tool_use = next(
            block for block in response.content if block.type == "tool_use"
        )
        payload = tool_use.input

        return Classification(
            category=Category(payload["category"]),
            severity=int(payload["severity"]),
            summary=payload["summary"]
        )
