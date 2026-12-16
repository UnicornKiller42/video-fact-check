from vfc.cache import DiskCache


def test_corrupt_entry_is_a_miss(tmp_path):
    cache = DiskCache(tmp_path)
    cache.set("page", "k", "value")
    path = cache._path("page", "k")
    path.write_text("{not json", encoding="utf-8")
    assert cache.get("page", "k") is None
    cache.set("page", "k", "fresh")
    assert cache.get("page", "k") == "fresh"


def test_set_is_atomic_and_leaves_no_temp_files(tmp_path, monkeypatch):
    import os

    cache = DiskCache(tmp_path)
    cache.set("page", "k", "old")
    replaced = []
    real_replace = os.replace

    def spy(src, dst):
        replaced.append((str(src), str(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    cache.set("page", "k", "new")
    path = cache._path("page", "k")
    assert replaced and replaced[0][1] == str(path)
    assert cache.get("page", "k") == "new"
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name]


def test_has_treats_corrupt_entry_as_miss(tmp_path):
    cache = DiskCache(tmp_path)
    cache.set("page", "k", "value")
    assert cache.has("page", "k")
    cache._path("page", "k").write_text("{not json", encoding="utf-8")
    assert not cache.has("page", "k")
