"""What the command-line worker (``ithax.runs.worker``) and those that start it agree on: the
file that cancels a run and the exit statuses. A module of its own, which imports nothing, so
that the remote host's commands start without loading the model layer and the engines (#574)."""

__all__ = [
    "CANCEL_FILE",
    "EXIT_CANCELLED",
    "EXIT_DONE",
    "EXIT_ERROR",
    "EXIT_ISSUE",
    "EXIT_USAGE",
]

#: The file whose presence in ``workdir`` cancels a remote or cluster run.
CANCEL_FILE = "CANCEL"

EXIT_DONE = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_CANCELLED = 3
EXIT_ISSUE = 4
