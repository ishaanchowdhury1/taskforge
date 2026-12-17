from collections import OrderedDict


class TTLCache:
    def __init__(self, capacity, ttl, clock):
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            raise ValueError("capacity must be an integer of at least 1")
        if ttl <= 0:
            raise ValueError("ttl must be greater than 0")
        self._capacity = capacity
        self._ttl = ttl
        self._clock = clock
        self._items = OrderedDict()  # key -> (value, expires_at), least recently used first

    def _purge(self):
        now = self._clock()
        expired = [key for key, (_, expires_at) in self._items.items() if expires_at <= now]
        for key in expired:
            del self._items[key]
        return now

    def put(self, key, value):
        now = self._purge()
        if key in self._items:
            del self._items[key]
        elif len(self._items) >= self._capacity:
            self._items.popitem(last=False)
        self._items[key] = (value, now + self._ttl)

    def get(self, key, default=None):
        self._purge()
        if key not in self._items:
            return default
        self._items.move_to_end(key)
        return self._items[key][0]

    def delete(self, key):
        self._purge()
        if key in self._items:
            del self._items[key]
            return True
        return False

    def keys(self):
        self._purge()
        return list(self._items)

    def __len__(self):
        self._purge()
        return len(self._items)

    def __contains__(self, key):
        self._purge()
        return key in self._items
