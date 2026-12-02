"""Explicit, per-instance workspace lifecycle; no startup hooks or background data jobs."""

import json
import os
import subprocess
import sys
import time
import webbrowser
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from .core import Conflict, WikiError, read_json

SESSION = ".workspace-session.json"


@contextmanager
def lifecycle_lock(store):
    # OS-held locks release on process exit; the marker file need not be deleted.
    path = store.root / ".workspace-control.lock"
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Conflict(
                "Another workspace lifecycle operation is running; retry shortly."
            ) from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def session(store):
    path = store.root / SESSION
    if not path.is_file():
        return None
    data = read_json(path)
    if not isinstance(data, dict):
        raise WikiError("Malformed workspace session file.")
    url = urlsplit(data.get("origin", ""))
    if (
        url.scheme != "http"
        or url.hostname != "127.0.0.1"
        or not url.port
        or url.path
        or url.query
        or url.fragment
        or url.username
        or url.password
        or data.get("instance_id") != store.config["id"]
        or not isinstance(data.get("token"), str)
        or not 30 <= len(data["token"]) <= 200
    ):
        raise WikiError("Invalid workspace session; refusing an unverified address.")
    return data


def process_alive(pid):
    if type(pid) is not int or pid <= 0:
        raise WikiError("Invalid workspace process identifier.")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return False
            raise WikiError("Cannot verify the workspace process; retry status.")
        try:
            code = wintypes.DWORD()
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                raise WikiError("Cannot inspect workspace process state.")
            return code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError as exc:
        raise WikiError("Cannot inspect workspace process state.") from exc


def request(data, path, method="GET"):
    url = urlsplit(data["origin"])
    connection = HTTPConnection("127.0.0.1", url.port, timeout=2)
    headers = {"Cookie": "agentwiki_session=" + data["token"], "Origin": data["origin"]}
    body = None
    if method == "POST":
        headers["Content-Type"] = "application/json"
        body = "{}"
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read(16000)
        if response.status in (401, 403, 404):
            return None
        if response.status != 200:
            raise WikiError("Workspace responded with an error; inspect its local log.")
        return json.loads(raw)
    except ConnectionRefusedError:
        return None
    except (TimeoutError, ConnectionError, HTTPException, json.JSONDecodeError) as exc:
        raise WikiError(
            "Workspace state is uncertain; retry status before starting another process."
        ) from exc
    finally:
        connection.close()


def probe(store):
    data = session(store)
    if data is None:
        return None
    if not process_alive(data.get("pid")):
        return None
    response = request(data, "/api/runtime")
    if response is None:
        return None
    if response.get("data", {}).get("instance_id") != store.config["id"]:
        raise WikiError("The responding service does not match this instance.")
    return data


def status(store):
    data = probe(store)
    return {"running": bool(data), "url": data["origin"] if data else None}


def open_workspace(store, *, open_browser=True):
    with lifecycle_lock(store):
        data = probe(store)
        reused = data is not None
        if data is None:
            options = {"cwd": store.root, "stdin": subprocess.DEVNULL}
            if os.name == "nt":
                options["creationflags"] = (
                    subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
                )
            else:
                options["start_new_session"] = True
            with (store.root / ".workspace.log").open("ab") as log:
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "agentwiki",
                        "--instance",
                        str(store.root),
                        "serve",
                        "--managed",
                        "--no-browser",
                    ],
                    stdout=log,
                    stderr=log,
                    **options,
                )
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise WikiError(
                            "Workspace startup failed. Inspect the instance's .workspace.log."
                        )
                    data = probe(store)
                    if data is not None:
                        break
                    time.sleep(0.1)
                if data is None:
                    raise WikiError(
                        "Workspace did not become ready within 10 seconds; startup was cancelled."
                    )
            except Exception:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
                raise
    opened = bool(webbrowser.open(data["origin"])) if open_browser else False
    return {"running": True, "url": data["origin"], "reused": reused, "browser_opened": opened}


def stop(store):
    with lifecycle_lock(store):
        data = probe(store)
        if data is None:
            return {"running": False, "stopped": False}
        response = request(data, "/api/shutdown", "POST")
        if response is None:
            raise WikiError("Workspace session changed; no stop was confirmed.")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                if probe(store) is None:
                    return {"running": False, "stopped": True}
            except WikiError:
                pass  # A shutdown can reset a request; verify the same handle again.
            time.sleep(0.1)
        raise WikiError("Shutdown is still pending; check workspace status.")
