from typing import Callable, Dict, List, Any
from Addons.Czech_journals.utils.logger import get_logger

_log = get_logger("event_bus")

class ScraperEvents:
    """Standardized event types for the scraper system."""
    LOG = "log"
    PROGRESS = "progress"
    DATA_READY = "data_ready"
    STATUS_CHANGE = "status_change"
    FINISHED = "finished"
    ARTICLE_FAILED = "article_failed"

class EventBus:
    """
    A simple Publisher/Subscriber (Pub/Sub) event bus.
    Allows decoupling of the scraping logic from the UI or CLI consumers.
    """
    def __init__(self):
        self._subscribers: Dict[str, List[Callable]] = {}

    def subscribe(self, event_type: str, callback: Callable):
        """Registers a subscriber for a specific event type."""
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)

    def publish(self, event_type: str, *args, **kwargs):
        """Broadcasts an event to all registered subscribers."""
        if event_type in self._subscribers:
            for callback in self._subscribers[event_type]:
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    _log.exception("Error in subscriber for %s: %s", event_type, e)

    def clear(self):
        """Removes all subscribers."""
        self._subscribers = {}
