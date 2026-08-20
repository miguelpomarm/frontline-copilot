"""
Slack Incoming Webhook client — sends alerts for critical reviews.

Uses Slack's Block Kit for rich formatting (headers, fields, buttons).
A well-formatted alert makes the difference between "noise the manager ignores"
and "signal the manager acts on."

Slack Block Kit docs: https://api.slack.com/block-kit
"""

import requests

from .models import Classification, Review


# Longest review excerpt shown inside the Slack card. Slack messages get
# unreadable past ~200 chars; the full text lives in the Airtable task.
EXCERPT_MAX_CHARS = 200


class SlackClient:
    """
    Thin wrapper around a Slack Incoming Webhook.

    Only used for critical alerts (severity >= ALERT_THRESHOLD). Non-critical
    tasks still land in Airtable but don't wake anyone up.
    """

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_critical_alert(
        self,
        review: Review,
        classification: Classification,
        task_url: str,
    ) -> None:
        """Post a Block Kit alert with a button linking back to the Airtable task."""
        severity_emoji = "🚨" if classification.severity == 5 else "⚠️"
        header_text = (
            f"{severity_emoji} Severity {classification.severity} — "
            f"{review.store_name}"
        )

        excerpt = review.text
        if len(excerpt) > EXCERPT_MAX_CHARS:
            excerpt = excerpt[: EXCERPT_MAX_CHARS - 3] + "..."

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": header_text},
            },
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*Category:*\n{classification.category.value}",
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Customer rating:*\n{review.rating}/5 ⭐",
                    },
                ],
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Action needed:*\n{classification.summary}",
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f">>> _{excerpt}_\n\n— {review.author} · {review.date}",
                },
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "View task in Airtable"},
                        "url": task_url,
                        "style": "primary",
                    }
                ],
            },
        ]

        payload = {
            "blocks": blocks,
            # Plain-text fallback shown in mobile push notifications and screen readers.
            "text": (
                f"{severity_emoji} Critical review at {review.store_name}: "
                f"{classification.summary}"
            ),
        }

        response = requests.post(self.webhook_url, json=payload)
        response.raise_for_status()
