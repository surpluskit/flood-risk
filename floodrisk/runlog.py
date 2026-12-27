"""Keep a plain-text log of a run: logs/<date>_<time>_<script>_<arguments>.log in the project folder.

A script that people start calls runlog.start() before its other imports. That runs the same script
again as a child process and copies everything it and its own child processes print to both the screen
and the log. Watching from outside means the log also records failed imports, crashes and running out of memory.

Only the command and its output are logged, never environment variables. A log that cannot be written
never stops a run. The newest KEEP logs are kept.
"""
import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
KEEP = 30
OURS = re.compile(r"\d{4}-\d\d-\d\d_\d{6}_[A-Za-z0-9_-]+\.log")    # only files named like this are ever deleted
CHILD = "FLOODRISK_LOG_CHILD"                            # set in the child, so it does not start a log of its own
LINE_END = re.compile(rb"\r?\n|\r(?=[^\n])")             # a progress line redrawn with \r becomes one line each time


def now():
    """The time on the user's clock. Docker's is UTC, so the menu passes the PC's offset, in minutes."""
    try:
        return datetime.now(timezone(timedelta(minutes=int(os.environ["FLOODRISK_UTC_OFFSET"]))))
    except (KeyError, ValueError):
        return datetime.now().astimezone()


def commit():
    """The checked-out git commit, read from .git directly because the container's git may refuse to."""
    try:
        git = ROOT / ".git"
        head = (git / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head[:7]
        ref = head[5:]
        branch = ref.removeprefix("refs/heads/")
        if (git / ref).exists():
            return f"{(git / ref).read_text().strip()[:7]} ({branch})"
        for line in (git / "packed-refs").read_text().splitlines():
            if line.endswith(" " + ref):
                return f"{line[:7]} ({branch})"
    except OSError:
        pass
    return "unknown"


def tidy():
    """Delete the oldest logs beyond KEEP. A log still being written counts as new."""
    ours = [p for p in LOGS.iterdir() if OURS.fullmatch(p.name) and p.is_file() and not p.is_symlink()]
    ours.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    for p in ours[KEEP:]:
        p.unlink(missing_ok=True)


class Log:
    def __init__(self, script, args):
        LOGS.mkdir(exist_ok=True)
        self.began, self.t = now(), time.monotonic()
        label = re.sub(r"[^A-Za-z0-9]+", "_", " ".join([script, *args])).strip("_")[:60]
        stem = f"{self.began:%Y-%m-%d_%H%M%S}_{label}"
        for i in range(1, 100):                          # two runs may start in the same second
            self.path = LOGS / (f"{stem}.log" if i == 1 else f"{stem}-{i}.log")
            try:
                self.file = open(self.path, "xb", buffering=0)   # unbuffered: nothing is lost in a crash
                break
            except FileExistsError:
                continue
        else:
            raise OSError("too many logs with the same name")
        self.lock, self.broken = threading.Lock(), False

    def write(self, data):
        with self.lock:
            if self.broken:
                return
            try:
                self.file.write(data)
            except OSError as err:                       # a full disk, say: the run itself goes on
                self.broken = True
                print(f"(The log stopped: {err})", file=sys.stderr, flush=True)

    def text(self, text):
        self.write((text + "\n").encode("utf-8", "replace"))

    def line(self, data):
        self.write(f"{now():%H:%M:%S}  ".encode() + data + b"\n")


def copy(pipe, screen, log):
    """Pass bytes to the screen as they arrive, and whole lines, with the time, to the log."""
    rest = b""
    while data := os.read(pipe.fileno(), 65536):
        *lines, rest = LINE_END.split(rest + data)
        for line in lines:
            log.line(line)
        try:
            screen.buffer.write(data)
            screen.buffer.flush()
        except OSError:                                  # nobody is reading the screen any more
            pass
    if rest:
        log.line(rest.rstrip(b"\r"))


def start(skip=(), fine=(0,)):
    """Run this script again under a log, then exit with its exit code. Returns only in that second run.

    skip: arguments that mean "do not log". fine: exit codes that are not failures.
    """
    args = sys.argv[1:]
    if os.environ.get(CHILD) or any(a in ("-h", "--help", *skip) for a in args):
        return
    script = Path(sys.argv[0]).name
    try:
        log = Log(Path(script).stem, args)
    except OSError as err:
        print(f"(No log is being kept: {err})", file=sys.stderr, flush=True)
        return
    try:
        tidy()
    except OSError:
        pass
    log.text(f"Command:  python scripts/{script} {subprocess.list2cmdline(args)}".rstrip())
    log.text(f"Version:  {commit()}")
    log.text(f"Started:  {log.began:%Y-%m-%d %H:%M:%S %Z}\n")

    posix = os.name == "posix"
    proc = subprocess.Popen([sys.executable, *sys.argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(os.environ, PYTHONUNBUFFERED="1", **{CHILD: "1"}), start_new_session=posix)

    def pass_on(number, _frame=None):                    # Ctrl+C or "docker stop": the script and its steps
        if posix:                                        # (on Windows itself Ctrl+C reaches them anyway)
            try:
                os.killpg(proc.pid, number)
            except ProcessLookupError:
                pass

    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), pass_on)
    copiers = [threading.Thread(target=copy, args=(p, s, log))
               for p, s in ((proc.stdout, sys.stdout), (proc.stderr, sys.stderr))]
    for c in copiers:
        c.start()
    code = proc.wait()
    if posix:
        pass_on(signal.SIGKILL)                          # a step left behind by a crash would hold us up
    for c in copiers:
        c.join()
    code = 128 - code if code < 0 else code              # killed by a signal: as a shell or Docker reports it

    log.text(f"\nEnded:    {now():%Y-%m-%d %H:%M:%S %Z}, after {timedelta(seconds=round(time.monotonic() - log.t))}")
    log.text(f"Result:   {'OK' if code == 0 else 'stopped' if code in fine else 'FAILED'} (exit code {code})")
    if code not in fine:
        print(f"The full log of this run is in the project folder: {log.path.relative_to(ROOT).as_posix()}",
              file=sys.stderr, flush=True)
    sys.exit(code)
