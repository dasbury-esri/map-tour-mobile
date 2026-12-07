"""PathCast: the in-app publish (docs/decisions/ADR-004). The app calls publish() on a trip zip with the access
token from its ArcGIS sign-in, and polls progress() for the lines the publisher prints.

This is a thin layer over maptour_publisher.cli: the publisher is the same code the command line runs. The token
goes in through ARCGIS_TOKEN for the duration of the call only and is not written anywhere.
"""
import contextlib
import io
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path

_lines = []
_lock = threading.Lock()
_cancel = threading.Event()


def reset():
    """Forget an earlier cancel. The app calls this before publish(), so a cancel() that arrives between is kept."""
    _cancel.clear()


def cancel():
    """Ask the running publish to stop. A request already on its way finishes; no further one is sent."""
    _cancel.set()


class _Lines(io.TextIOBase):
    """A file-like object that keeps each printed line for progress()."""

    def __init__(self):
        self._pending = ""

    def writable(self):
        return True

    def write(self, text):
        self._pending += text
        while "\n" in self._pending:
            line, self._pending = self._pending.split("\n", 1)
            if line.strip():
                with _lock:
                    _lines.append(line.rstrip())
        return len(text)

    def flush_pending(self):
        if self._pending.strip():
            with _lock:
                _lines.append(self._pending.rstrip())
        self._pending = ""


def progress():
    """Everything the publisher has printed so far, one line per line."""
    with _lock:
        return "\n".join(_lines)


def publish(zip_path, out_dir, token, portal, smooth_m=0):
    """Publish the trip zip. smooth_m > 0 tidies the drawn track (the publisher's --smooth-track and --remove-stops). Returns JSON text: {"rc": 0 or more, "published": the publisher's published.json or null,
    "error": the last line starting 'error:' or null}. The publisher's own refusal or failure is rc != 0, not an exception."""
    from maptour_publisher import arcgis_rest, cli

    with _lock:
        del _lines[:]
    sink = _Lines()
    # The publisher unpacks the zip into a temp folder that it removes when Python exits. In the app Python does not
    # exit, so each publish would leave a copy of the trip (photos, map) behind: use a folder removed here instead.
    scratch = Path(out_dir).parent / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    previous_tempdir = tempfile.tempdir
    tempfile.tempdir = str(scratch)
    previous = os.environ.get("ARCGIS_TOKEN")
    os.environ["ARCGIS_TOKEN"] = token
    send = arcgis_rest._request

    def send_unless_cancelled(*args, **kwargs):
        if _cancel.is_set():
            # The publisher treats this like any failed request: it stops and records what it had already created.
            raise arcgis_rest.ArcGISError("cancelled")
        return send(*args, **kwargs)

    arcgis_rest._request = send_unless_cancelled
    rc = 1
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            try:
                args = ["maptour", str(zip_path), "--out", str(out_dir), "--publish", "--portal", portal]
                if smooth_m > 0:
                    args += ["--smooth-track", str(smooth_m), "--remove-stops"]
                rc = cli.main(args)
            except SystemExit as e:  # the argument parser exits instead of returning
                rc = e.code if isinstance(e.code, int) else 2
            except Exception as e:  # anything unexpected: say what, without a traceback full of paths
                print("error: %s: %s" % (type(e).__name__, e))
                rc = 1
    finally:
        sink.flush_pending()
        arcgis_rest._request = send
        tempfile.tempdir = previous_tempdir
        shutil.rmtree(scratch, ignore_errors=True)
        if previous is None:
            os.environ.pop("ARCGIS_TOKEN", None)
        else:
            os.environ["ARCGIS_TOKEN"] = previous
    published = None
    record = Path(out_dir) / "published.json"
    if record.is_file():
        try:
            published = json.loads(record.read_text(encoding="utf-8"))
        except ValueError:
            published = None
    error = None
    with _lock:
        for line in _lines:
            if line.startswith("error:"):
                error = line
    return json.dumps({"rc": rc, "published": published, "error": error, "cancelled": rc != 0 and _cancel.is_set()})
