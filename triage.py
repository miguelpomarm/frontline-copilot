"""
Frontline Copilot — CLI orchestrator.

Loads reviews from the configured source, classifies each with Claude, and
creates Airtable tasks + Slack alerts for actionable items.

Usage:
    python triage.py                        # process default data/reviews.json
    python triage.py --limit 5              # only process the first 5 reviews
    python triage.py --dry-run              # classify only, no side effects
    python triage.py --input path/to.json   # custom reviews file
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import os
from dotenv import load_dotenv

from frontline_copilot.airtable_client import AirtableClient
from frontline_copilot.classifier import Classifier
from frontline_copilot.slack_client import SlackClient
from frontline_copilot.sources import MockSource


OUTPUTS_DIR = Path("outputs")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Triage retail reviews with Claude, Airtable, and Slack.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/reviews.json"),
        help="Path to the reviews JSON file (default: data/reviews.json).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N reviews (useful during development).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Classify only. Do NOT create Airtable tasks or Slack alerts.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv()

    # --- Init clients (skip Airtable/Slack entirely in dry-run to save keys) ---
    classifier = Classifier(api_key=os.environ["ANTHROPIC_API_KEY"])
    airtable = None
    slack = None
    if not args.dry_run:
        airtable = AirtableClient(
            api_key=os.environ["AIRTABLE_API_KEY"],
            base_id=os.environ["AIRTABLE_BASE_ID"],
            table_name=os.environ.get("AIRTABLE_TABLE_NAME", "Tasks"),
        )
        slack = SlackClient(webhook_url=os.environ["SLACK_WEBHOOK_URL"])

    # --- Load reviews ---
    source = MockSource(args.input)
    reviews = source.fetch_reviews()
    if args.limit:
        reviews = reviews[: args.limit]
    print(f"Loaded {len(reviews)} reviews from {args.input}")
    if args.dry_run:
        print("⚠️  Dry-run mode: no Airtable tasks or Slack alerts will be sent.\n")

    # --- Process each review ---
    run_log: list[dict] = []
    tasks_created = 0
    alerts_sent = 0
    skipped_existing = 0

    for i, review in enumerate(reviews, start=1):
        print(f"[{i}/{len(reviews)}] {review.store_name} — {review.author}")

        classification = classifier.classify(review)
        print(f"    → {classification.category.value}, severity {classification.severity}")
        print(f"    → {classification.summary}")

        entry = {
            "review_id": review.id,
            "store": review.store_name,
            "category": classification.category.value,
            "severity": classification.severity,
            "summary": classification.summary,
            "task_created": False,
            "alert_sent": False,
        }

        if classification.action_required and not args.dry_run:
            if airtable.task_exists_for(review.id):
                print(f"    ⏭  Task already exists for {review.id}, skipping.")
                skipped_existing += 1
            else:
                task = airtable.create_task(review, classification)
                tasks_created += 1
                entry["task_created"] = True
                entry["task_url"] = task.url
                print(f"    ✓ Task created: {task.url}")

                if classification.alert_required:
                    slack.send_critical_alert(review, classification, task.url)
                    alerts_sent += 1
                    entry["alert_sent"] = True
                    print("    🚨 Slack alert sent.")

        print()  # visual separator between reviews
        run_log.append(entry)

    # --- Persist run log for traceability ---
    OUTPUTS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    log_path = OUTPUTS_DIR / f"run_{timestamp}.json"
    log_path.write_text(json.dumps(run_log, indent=2, ensure_ascii=False))

    # --- Summary ---
    print("=" * 50)
    print(f"Processed:        {len(reviews)}")
    print(f"Tasks created:    {tasks_created}")
    print(f"Alerts sent:      {alerts_sent}")
    print(f"Skipped (dup):    {skipped_existing}")
    print(f"Run log written:  {log_path}")
    print("=" * 50)

    return 0


if __name__ == "__main__":
    sys.exit(main())
