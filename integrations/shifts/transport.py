"""Bounded request/reply transport for trusted local policies."""
from contextlib import contextmanager, suppress
import json
import os
from queue import Empty, Queue
import signal
import subprocess
from threading import Thread

LIMIT = 4096
TURN_ERRORS = ("timeout", "invalid-output", "eof", "pipe-error")
EXIT_ERRORS = ("exit-timeout", "nonzero-exit", "extra-output", "exit-pipe-error")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def read_action(stream):
    line = bytearray()
    while b"\n" not in line:
        chunk = stream.read1(LIMIT + 1 - len(line))
        if not chunk:
            return None, "invalid-output" if line else "eof"
        line.extend(chunk)
        if len(line) > LIMIT:
            return None, "invalid-output"
    if line.index(b"\n") != len(line) - 1:
        return None, "invalid-output"
    try:
        reply = json.loads(line.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return None, "invalid-output"
    if isinstance(reply, dict) and reply.keys() == {"action"} and isinstance(reply["action"], str):
        return reply["action"], None
    return None, "invalid-output"


def serve(child, requests, replies):
    # Keep blocking writes, partial lines and EOF waits off the simulation thread.
    while True:
        packet = requests.get()
        if packet is False:
            return
        try:
            if packet is None:
                child.stdin.close()
                if child.stdout.read(1):
                    replies.put((None, "extra-output"))
                else:
                    replies.put((None, "nonzero-exit" if child.wait() else None))
                return
            child.stdin.write(packet)
            child.stdin.flush()
            replies.put(read_action(child.stdout))
        except OSError:
            replies.put((None, "exit-pipe-error" if packet is None else "pipe-error"))
            return


@contextmanager
def windows_job(child):
    # Attach before sending the first observation. A helper inheriting the
    # pipe must not keep the reader alive after its parent times out.
    import ctypes as ct
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPVOID
    kernel = ct.WinDLL("kernel32", use_last_error=True)

    def api(name, result, *args):
        fn = getattr(kernel, name)
        fn.argtypes, fn.restype = args, result
        return fn

    create = api("CreateJobObjectW", HANDLE, LPVOID, LPCWSTR)
    acquire = api("OpenProcess", HANDLE, DWORD, BOOL, DWORD)
    assign = api("AssignProcessToJobObject", BOOL, HANDLE, HANDLE)
    stop = api("TerminateJobObject", BOOL, HANDLE, DWORD)
    close = api("CloseHandle", BOOL, HANDLE)
    job = create(None, None)
    if not job:
        raise ct.WinError(ct.get_last_error())
    try:
        proc = acquire(0x0100 | 0x0001, False, child.pid)  # SET_QUOTA | TERMINATE
        try:
            if (not proc or not assign(job, proc)) and child.poll() is None:
                raise ct.WinError(ct.get_last_error())
        finally:
            if proc:
                close(proc)
        try:
            yield
        finally:
            if not stop(job, 1):
                raise ct.WinError(ct.get_last_error())
    finally:
        close(job)


@contextmanager
def process_group(child):
    if os.name == "nt":
        with windows_job(child):
            yield
    else:
        try:
            yield
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


@contextmanager
def policy(argv, timeout):
    """One process per shift. Call exchange(None) to signal the end of input."""
    requests, replies = Queue(), Queue()

    def exchange(request):
        packet = None if request is None else json.dumps(request).encode("ascii") + b"\n"
        requests.put(packet)
        try:
            return replies.get(timeout=timeout)
        except Empty:
            return None, "exit-timeout" if request is None else "timeout"

    child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, shell=False,
                             start_new_session=os.name != "nt")
    worker = Thread(target=serve, args=(child, requests, replies), daemon=True)
    try:
        with process_group(child):
            worker.start()
            yield exchange
    finally:
        requests.put(False)
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)
        if worker.ident is not None:
            worker.join(timeout=2)
        if not worker.is_alive():
            with suppress(BrokenPipeError):
                child.stdin.close()
            child.stdout.close()
