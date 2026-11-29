"""Guard a local watch directory for the entire service lifetime."""
import errno
import os
from contextlib import contextmanager

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class WatchAlreadyOpen(RuntimeError):
    pass


@contextmanager
def exclusive_watch_directory(directory):
    # The OS releases the lock on process exit, including after an abrupt stop.
    # Keep the lock file in place so concurrent services always lock the same file.
    with (directory / ".bellledger.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise
            raise WatchAlreadyOpen(
                "BellLedger is already using this watch folder. Close the other session "
                "or start an independent watch with --data-dir OTHER_FOLDER."
            ) from None
        yield
