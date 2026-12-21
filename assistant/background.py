"""Runs work in a thread of the web server, so a request can answer at once.

A few staff asking now and then do not justify a queue and a worker process. If the server restarts, the turn is
lost and is later marked as failed; the drafts it had already created stay.
"""
import threading
from collections.abc import Callable

from django.db import connection


def in_thread(work: Callable[[], None]) -> None:
    def run() -> None:
        try:
            work()
        finally:
            connection.close()  # this thread's own; no request will close it

    threading.Thread(target=run, name="assistant", daemon=True).start()
