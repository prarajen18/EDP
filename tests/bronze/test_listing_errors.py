
# ======================================================================
# Cell 2
# ======================================================================
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

# ======================================================================
# Cell 3
# ======================================================================
%run gdp/ingestion_framework/util

# ======================================================================
# Cell 4
# ======================================================================
class FakeFs:
    """Stand-in for mssparkutils.fs: raises the given error, or returns entries."""

    def __init__(self, error: Exception | None = None, entries: list | None = None) -> None:
        self.error = error
        self.entries = entries or []

    def ls(self, _path: str) -> list:
        if self.error:
            raise self.error
        return self.entries

    def exists(self, _path: str) -> bool:
        if self.error:
            raise self.error
        return True


def make_helper(fs: FakeFs) -> MsSparkUtilsFileSystemHelper:
    """Build the helper with the fake filesystem."""
    global mssparkutils
    mssparkutils = SimpleNamespace(fs=fs)
    return MsSparkUtilsFileSystemHelper()


def raises_listing_error(call) -> bool:
    """Return True if call() raises SourceListingError."""
    try:
        call()
    except SourceListingError:
        return True
    return False


def test_list_raises_on_403_404_and_unknown() -> None:
    for text in ["403 Forbidden", "404 Not Found", "boom"]:
        helper = make_helper(FakeFs(error=Exception(text)))
        assert raises_listing_error(lambda: helper.list_subdirectories("p")), text


def test_list_empty_folder_is_not_an_error() -> None:
    helper = make_helper(FakeFs(entries=[]))
    assert helper.list_subdirectories("p") == []


def test_list_returns_only_folders() -> None:
    entries = [SimpleNamespace(name="a/", isDir=True), SimpleNamespace(name="f.txt", isDir=False)]
    helper = make_helper(FakeFs(entries=entries))
    assert helper.list_subdirectories("p") == ["a"]


def test_exists_404_is_false() -> None:
    helper = make_helper(FakeFs(error=Exception("404 Not Found")))
    assert helper.path_exists("p") is False


def test_exists_raises_on_403_and_unknown() -> None:
    for text in ["403 Forbidden", "boom"]:
        helper = make_helper(FakeFs(error=Exception(text)))
        assert raises_listing_error(lambda: helper.path_exists("p")), text


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"{len(tests)} passed")
