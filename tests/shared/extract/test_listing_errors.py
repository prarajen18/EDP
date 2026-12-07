import logging
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from shared.extract.filesystem import (
    DatabricksFileSystemHelper,
    SourceListingError,
)


def helper(fs: Mock) -> DatabricksFileSystemHelper:
    return DatabricksFileSystemHelper(fs, logging.getLogger("test"))


@pytest.mark.parametrize(
    "message",
    ["403 Forbidden", "404 Not Found", "java.io.FileNotFoundException", "boom"],
)
def test_listing_errors_fail_the_run(message):
    fs = Mock()
    fs.ls.side_effect = RuntimeError(message)
    with pytest.raises(SourceListingError):
        helper(fs).list_subdirectories("p")


def test_empty_directory_is_not_an_error():
    fs = Mock()
    fs.ls.return_value = []
    assert helper(fs).list_subdirectories("p") == []
    assert helper(fs).path_exists("p") is True


def test_lists_only_directories_using_databricks_isdir_method():
    fs = Mock()
    fs.ls.return_value = [
        SimpleNamespace(name="a/", isDir=lambda: True),
        SimpleNamespace(name="f.txt", isDir=lambda: False),
    ]
    assert helper(fs).list_subdirectories("p") == ["a"]


@pytest.mark.parametrize(
    "message", ["java.io.FileNotFoundException: p", "[PATH_NOT_FOUND] p"]
)
def test_confirmed_missing_path_returns_false(message):
    fs = Mock()
    fs.ls.side_effect = RuntimeError(message)
    assert helper(fs).path_exists("p") is False


@pytest.mark.parametrize("message", ["403 Forbidden", "404 Unknown", "boom"])
def test_unconfirmed_missing_or_denied_path_raises(message):
    fs = Mock()
    fs.ls.side_effect = RuntimeError(message)
    with pytest.raises(SourceListingError):
        helper(fs).path_exists("p")
