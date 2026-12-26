"""Helper functions for the tests of flop counting."""

import threading
from collections.abc import Callable


def call_in_thread(function: Callable[[], object]) -> BaseException | None:
    """Run a function on another thread, wait for its end, and return the exception that it raised, if any."""
    caught: list[BaseException] = []

    def call_and_catch() -> None:
        """Call the function, and keep the exception that it raises."""
        try:
            function()
        except BaseException as error:  # noqa: BLE001 -- the calling thread inspects the exception
            caught.append(error)

    thread = threading.Thread(target=call_and_catch, daemon=True)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive()
    if caught:
        return caught[0]
    else:
        return None
