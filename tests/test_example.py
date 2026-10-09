"""Basic pytest examples for teams adding Python code.

Put tests in `tests/test_<module>.py` and name them
`test_<function>_<expected_behavior>` so pytest discovers them. In each test,
set up inputs, call the function, and assert an observable result. Cover a
normal case and a meaningful error or edge case. Mock external collaborators
(such as network clients), not the function you are testing.

The small functions below are stand-ins: replace them with imports from your
own code and adapt the assertions to its expected behavior. Run from the repo
root with `poetry run pytest -q tests/test_example.py` (or `python -m pytest`).
"""

from collections.abc import Callable
from unittest.mock import Mock

import pytest


def make_greeting(name: str) -> str:
    if not name:
        raise ValueError("name is required")
    return f"Hello, {name}!"


def send_greeting(name: str, send: Callable[[str], None]) -> None:
    send(make_greeting(name))


def test_make_greeting_returns_message() -> None:
    assert make_greeting("Ada") == "Hello, Ada!"


def test_make_greeting_rejects_empty_name() -> None:
    with pytest.raises(ValueError, match="name is required"):
        make_greeting("")


def test_send_greeting_calls_sender_with_message() -> None:
    sender = Mock()

    send_greeting("Ada", sender)

    sender.assert_called_once_with("Hello, Ada!")
