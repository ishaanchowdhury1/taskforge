import pytest

from solution import TTLCache


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def make(capacity=3, ttl=10):
    clock = FakeClock()
    return TTLCache(capacity, ttl, clock), clock


def test_put_and_get():
    cache, _ = make()
    cache.put("a", 1)
    assert cache.get("a") == 1
    assert cache.get("missing") is None
    assert cache.get("missing", "fallback") == "fallback"


def test_falsy_values_are_stored():
    cache, _ = make()
    cache.put("zero", 0)
    cache.put("none", None)
    cache.put("empty", "")
    assert cache.get("zero", "fallback") == 0
    assert cache.get("none", "fallback") is None
    assert cache.get("empty", "fallback") == ""
    assert len(cache) == 3


def test_entry_expires_exactly_at_ttl():
    cache, clock = make(ttl=10)
    cache.put("a", 1)
    clock.now = 9.99
    assert cache.get("a") == 1
    clock.now = 10
    assert cache.get("a") is None


def test_put_on_existing_key_restarts_ttl():
    cache, clock = make(ttl=10)
    cache.put("a", 1)
    clock.now = 6
    cache.put("a", 2)
    clock.now = 12
    assert cache.get("a") == 2
    clock.now = 16
    assert cache.get("a") is None


def test_get_does_not_refresh_ttl():
    cache, clock = make(ttl=10)
    cache.put("a", 1)
    clock.now = 6
    assert cache.get("a") == 1
    clock.now = 10
    assert cache.get("a") is None


def test_least_recently_used_entry_is_evicted():
    cache, _ = make(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]
    assert cache.get("a") is None


def test_get_makes_an_entry_most_recently_used():
    cache, _ = make(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")
    cache.put("c", 3)
    assert cache.keys() == ["a", "c"]


def test_put_on_existing_key_does_not_evict_and_refreshes_order():
    cache, _ = make(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 10)
    assert cache.keys() == ["b", "a"]
    assert len(cache) == 2
    cache.put("c", 3)
    assert cache.keys() == ["a", "c"]
    assert cache.get("a") == 10


def test_expired_entries_are_dropped_before_evicting_a_live_one():
    cache, clock = make(capacity=2, ttl=10)
    cache.put("a", 1)  # expires at 10
    clock.now = 5
    cache.put("b", 2)  # expires at 15
    clock.now = 6
    cache.get("a")  # "a" is now the most recently used, "b" the least
    clock.now = 11  # "a" has expired, "b" is still live
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]
    assert cache.get("b") == 2


def test_len_does_not_count_expired_entries():
    cache, clock = make()
    cache.put("a", 1)
    cache.put("b", 2)
    assert len(cache) == 2
    clock.now = 10
    assert len(cache) == 0


def test_contains_does_not_change_recency():
    cache, _ = make(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert "a" in cache
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]


def test_contains_is_false_for_expired_entries():
    cache, clock = make(ttl=5)
    cache.put("a", 1)
    clock.now = 5
    assert "a" not in cache


def test_keys_does_not_change_recency():
    cache, _ = make(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.keys() == ["a", "b"]
    assert cache.keys() == ["a", "b"]
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]


def test_delete():
    cache, clock = make(ttl=5)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.delete("a") is True
    assert cache.delete("a") is False
    assert cache.delete("missing") is False
    assert cache.keys() == ["b"]
    clock.now = 5
    assert cache.delete("b") is False


def test_capacity_of_one():
    cache, _ = make(capacity=1)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.keys() == ["b"]
    assert cache.get("a") is None


def test_expired_key_can_be_put_again():
    cache, clock = make(capacity=2, ttl=10)
    cache.put("a", 1)
    clock.now = 1
    cache.put("b", 2)
    clock.now = 10
    cache.put("a", 3)
    assert cache.keys() == ["b", "a"]
    assert cache.get("a") == 3


@pytest.mark.parametrize("capacity", [0, -1])
def test_invalid_capacity(capacity):
    with pytest.raises(ValueError):
        TTLCache(capacity, 10, FakeClock())


@pytest.mark.parametrize("ttl", [0, -5])
def test_invalid_ttl(ttl):
    with pytest.raises(ValueError):
        TTLCache(2, ttl, FakeClock())
