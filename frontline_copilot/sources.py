"""
Review sources — the pluggable data layer.

All sources implement the same `ReviewSource` interface, so the rest of the
system (classifier, integrations) doesn't care where reviews come from.
Classic adapter pattern applied to real-world review APIs.
"""

from abc import ABC, abstractmethod
from pathlib import Path
import json

from .models import Review


class ReviewSource(ABC):
    """
    Contract every review source must implement.

    Add a new source (Yelp, TrustPilot, custom feed...) by subclassing this
    and implementing `fetch_reviews`. The rest of the pipeline stays untouched.
    """

    @abstractmethod
    def fetch_reviews(self) -> list[Review]:
        """Return all currently available reviews."""


class MockSource(ReviewSource):
    """
    Loads reviews from a local JSON file. Default source for development,
    demos, and running the repo out of the box (no external API keys needed).
    """

    def __init__(self, json_path: str | Path):
        self.json_path = Path(json_path)

    def fetch_reviews(self) -> list[Review]:
        data = json.loads(self.json_path.read_text(encoding="utf-8"))
        stores = data.get("stores", {})

        reviews = []
        for raw in data["reviews"]:
            reviews.append(
                Review(
                    id=raw["id"],
                    store_id=raw["store_id"],
                    store_name=stores.get(raw["store_id"], raw["store_id"]),
                    author=raw["author"],
                    date=raw["date"],
                    rating=raw["rating"],
                    text=raw["text"],
                )
            )
        return reviews


class GooglePlacesSource(ReviewSource):
    """
    Adapter for Google Places API — documented stub.

    In production, this would:
      1. For each place_id, call GET https://places.googleapis.com/v1/places/{place_id}
         with fieldMask=reviews,displayName and X-Goog-Api-Key header.
      2. Map the response into `Review` objects (Google returns max 5 reviews
         per place; use nextPageToken for pagination when available).
      3. Handle rate limits, retries, and respect Google's ToS on caching
         (reviews cannot be stored indefinitely).

    Not implemented on purpose: the abstract interface and MockSource prove
    the design. Enabling this adapter is a matter of hours, not architecture.
    """

    def __init__(self, api_key: str, place_ids: list[str]):
        self.api_key = api_key
        self.place_ids = place_ids

    def fetch_reviews(self) -> list[Review]:
        raise NotImplementedError(
            "GooglePlacesSource is a documented stub. "
            "See docstring for the production implementation path."
        )
