from enum import Enum, auto

class ScraperEvents(Enum):
    LOG = auto()
    PROGRESS = auto()
    STATUS_CHANGE = auto()
    DATA_READY = auto()
    FINISHED = auto()

class EventBus:
    def __init__(self):
        self._subscribers = {}

    def subscribe(self, event_type: ScraperEvents, callback):
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)

    def publish(self, event_type: ScraperEvents, *args, **kwargs):
        if event_type in self._subscribers:
            for callback in self._subscribers[event_type]:
                callback(*args, **kwargs)
