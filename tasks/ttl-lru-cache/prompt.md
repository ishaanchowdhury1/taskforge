Write a class `TTLCache` that keeps at most `capacity` key/value pairs and forgets each pair `ttl` seconds after it was set.

`TTLCache(capacity, ttl, clock)`
- `capacity`: an integer of at least 1. Otherwise raise `ValueError`.
- `ttl`: a number greater than 0. Otherwise raise `ValueError`.
- `clock`: a function that takes no arguments and returns the current time in seconds. Always use it to get the time. Never use the real clock.

Expiry: an entry set at time `t` is live while `now < t + ttl`. When `now >= t + ttl` it is expired. Expired entries behave as if they were not there: they are not counted, not returned and never block a new entry.

Methods:
- `put(key, value)`: store the value. This sets the entry's time to now, so its ttl starts again, and makes the key the most recently used. If the key already exists and is live, its value is replaced. If a new key would make the number of live entries larger than `capacity`, remove the least recently used live entry. Expired entries are dropped first and never count toward `capacity`.
- `get(key, default=None)`: return the value of a live entry, otherwise `default`. A successful `get` makes the key the most recently used. It does **not** restart the ttl.
- `delete(key)`: remove the key. Return `True` if a live entry was removed, otherwise `False`.
- `keys()`: return a list of the live keys, from least recently used to most recently used. It does not change the order.
- `len(cache)`: the number of live entries.
- `key in cache`: `True` if the key is live. It does not change the order.

Values can be anything, including `None`, `0` and `""`.
