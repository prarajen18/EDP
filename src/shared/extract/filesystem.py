"""Databricks filesystem access and physical source-layout discovery."""

import logging
from abc import ABC, abstractmethod
from typing import Protocol

from constants import DELTA_LOG_DIRECTORY

from .models import DatasetConfig, SourceLayout


class FileSystemHelper(ABC):
    @abstractmethod
    def list_subdirectories(self, path: str) -> list[str]:
        """List a directory's immediate child directories.

        Args:
            path: Directory to inspect.

        Returns:
            Child directory names.

        Raises:
            SourceListingError: If listing fails for any reason.
        """

    @abstractmethod
    def path_exists(self, path: str) -> bool:
        """Check whether a storage path exists.

        Args:
            path: Path to test.

        Returns:
            True when present, or False only when absence is confirmed.

        Raises:
            SourceListingError: If existence cannot be determined.
        """


class FileInfo(Protocol):
    name: str

    def isDir(self) -> bool:
        """Report whether this filesystem entry is a directory.

        Returns:
            True for a directory entry, otherwise False.
        """


class DatabricksFileSystem(Protocol):
    def ls(self, path: str) -> list[FileInfo]:
        """List immediate filesystem entries at a Databricks storage path.

        Args:
            path: Storage path to list.

        Returns:
            File metadata for each immediate entry.
        """


class SourceListingError(RuntimeError):
    """Source listing failed, rather than indicating an empty source."""


class DatabricksFileSystemHelper(FileSystemHelper):
    """Use dbutils.fs, distinguishing missing paths from denied access."""

    def __init__(self, fs: DatabricksFileSystem, logger: logging.Logger) -> None:
        """Store the Databricks filesystem client and diagnostic logger.

        Args:
            fs: `dbutils.fs`-compatible listing client.
            logger: Logger used to report storage access failures.
        """
        self._fs = fs
        self._logger = logger

    def _list(self, path: str) -> list[FileInfo]:
        """List entries and convert access failures to a source-listing error.

        Args:
            path: Storage directory to list.

        Returns:
            File metadata for the directory's immediate children.

        Raises:
            SourceListingError: If the filesystem client cannot list the path.
        """
        try:
            return self._fs.ls(path)
        except Exception as error:
            self._logger.error("Cannot list storage path %s: %s", path, error)
            raise SourceListingError(f"Cannot list storage path {path}.") from error

    def list_subdirectories(self, path: str) -> list[str]:
        """Return immediate directory names, trimming trailing separators.

        Args:
            path: Storage directory to inspect.

        Returns:
            Names of its immediate child directories.
        """
        return [entry.name.rstrip("/") for entry in self._list(path) if entry.isDir()]

    def path_exists(self, path: str) -> bool:
        """Distinguish a missing path from an inaccessible storage path.

        Args:
            path: Storage path to test.

        Returns:
            False for confirmed absence and True when listing succeeds.

        Raises:
            SourceListingError: If the filesystem error is not a missing-path signal.
        """
        try:
            self._fs.ls(path)
        except Exception as error:
            # dbutils wraps remote JVM errors; do not mistake permissions for absence.
            message = str(error)
            if any(
                marker in message
                for marker in ("java.io.FileNotFoundException", "[PATH_NOT_FOUND]")
            ):
                self._logger.info("Storage path does not exist: %s", path)
                return False
            self._logger.error("Cannot check storage path %s: %s", path, error)
            raise SourceListingError(f"Cannot check storage path {path}.") from error
        return True


class SourceLayoutDetector:
    """Detect physical layout before applying the configured drift policy."""

    def __init__(self, fs_helper: FileSystemHelper) -> None:
        """Set the filesystem helper used for layout probes.

        Args:
            fs_helper: Filesystem interface for checking Delta log paths.
        """
        self._fs = fs_helper

    def detect_dated_layout(
        self, config: DatasetConfig, sample_partition: str
    ) -> SourceLayout:
        """Identify the physical format of a dated source.

        Args:
            config: Dataset whose resolved source root is inspected.
            sample_partition: Existing partition folder used for probing.

        Returns:
            Root-partitioned Delta, per-partition Delta, or dated plain files.
        """
        root = config.source.resolved_path.rstrip("/")
        if self._fs.path_exists(f"{root}/{DELTA_LOG_DIRECTORY}"):
            return SourceLayout.ROOT_PARTITIONED_DELTA
        if self._fs.path_exists(f"{root}/{sample_partition}/{DELTA_LOG_DIRECTORY}"):
            return SourceLayout.PER_PARTITION_DELTA
        return SourceLayout.DATED_PLAIN_FILES

    def detect_flat_layout(self, config: DatasetConfig) -> SourceLayout:
        """Identify whether a flat source root contains Delta or plain files.

        Args:
            config: Dataset whose resolved source root is inspected.

        Returns:
            Flat Delta or flat plain-file layout.
        """
        if self._fs.path_exists(
            f"{config.source.resolved_path.rstrip('/')}/{DELTA_LOG_DIRECTORY}"
        ):
            return SourceLayout.FLAT_DELTA
        return SourceLayout.FLAT_FILES
