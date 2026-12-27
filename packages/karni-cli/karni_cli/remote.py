"""Experimental. Commands on a server, over ssh, through one shell that tests replace.

``karni deploy vps`` and ``karni deploy move`` (:mod:`karni_cli.commands.deploy`) run every
step on a server as a command line here: an ``ssh`` call, or a ``tar`` stream piped from
one command into another. :class:`Runner` runs them, :class:`Printer` only prints them
(``--print``), and a test passes a stand-in that records them. Nothing here opens a
connection by itself.

Override / escape hatch: :class:`Server` builds the ssh command (``--key``, ``KARNI_SSH``
for another ssh command, the ``sudo -n`` prefix for a user other than root), and any
object with ``run``, ``capture`` and ``pipe`` is a shell.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

__all__ = ["Printer", "Runner", "Server", "Shell", "valid_host"]

_HOST = re.compile(r"^(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9.:\[\]-]*$")
_IPV4 = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")


class Shell(Protocol):
    """What runs the commands: :class:`Runner`, :class:`Printer`, or a test's stand-in."""

    def run(self, argv: Sequence[str]) -> int:
        """Run ``argv`` with its output on this terminal. Returns the exit status."""
        ...

    def capture(self, argv: Sequence[str]) -> tuple[int, str]:
        """Run ``argv``, its output shown and returned. Returns the exit status and output."""
        ...

    def pipe(self, source: Sequence[str], target: Sequence[str]) -> int:
        """Run ``source`` with its output going into ``target``. Returns the first failure."""
        ...


class Runner:
    """Runs the commands on this machine (ssh and tar do the rest)."""

    def run(self, argv: Sequence[str]) -> int:
        return subprocess.run(list(argv), check=False).returncode

    def capture(self, argv: Sequence[str]) -> tuple[int, str]:
        done = subprocess.run(list(argv), check=False, capture_output=True, text=True)
        sys.stdout.write(done.stdout)
        sys.stderr.write(done.stderr)
        return done.returncode, done.stdout

    def pipe(self, source: Sequence[str], target: Sequence[str]) -> int:
        producer = subprocess.Popen(list(source), stdout=subprocess.PIPE)
        consumer = subprocess.Popen(list(target), stdin=producer.stdout)
        if producer.stdout is not None:
            producer.stdout.close()  # the consumer holds it: a SIGPIPE reaches the producer
        consumer_status = consumer.wait()
        producer_status = producer.wait()
        return producer_status or consumer_status


class Printer:
    """Prints each command instead of running it (``--print``): a dry run to read or copy."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def _show(self, line: str) -> None:
        self.lines.append(line)
        print(line)

    def run(self, argv: Sequence[str]) -> int:
        self._show(shlex.join(argv))
        return 0

    def capture(self, argv: Sequence[str]) -> tuple[int, str]:
        self._show(shlex.join(argv))
        return 0, ""

    def pipe(self, source: Sequence[str], target: Sequence[str]) -> int:
        self._show(f"{shlex.join(source)} | {shlex.join(target)}")
        return 0


@dataclass(frozen=True)
class Server:
    """A server reached over ssh: ``root@203.0.113.10`` or ``deploy@example.org``."""

    host: str
    key: str = ""

    @property
    def root_user(self) -> bool:
        return self.host.startswith("root@")

    @property
    def address(self) -> str:
        """The host without the user: an IP address or a name."""
        return self.host.rsplit("@", 1)[-1].strip("[]")

    @property
    def ip(self) -> str:
        """The address when it is an IPv4 address, else empty."""
        return self.address if _IPV4.match(self.address) else ""

    def ssh(self, command: str) -> list[str]:
        """The ssh command that runs ``command`` (a shell line) on the server."""
        base = shlex.split(os.environ.get("KARNI_SSH", "") or "ssh")
        options = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new"]
        key = ["-i", self.key] if self.key else []
        return [*base, *options, *key, self.host, command]

    def sudo(self, line: str) -> str:
        """``line`` as root: as it is for root@, else through ``sudo -n``."""
        return line if self.root_user else f"sudo -n bash -c {shlex.quote(line)}"


def valid_host(value: str) -> bool:
    """Whether ``value`` reads as ``[user@]host`` (no spaces, no options, no shell)."""
    return bool(_HOST.match(value.strip())) and not value.startswith("-")
