"""Minimal client for the Discord desktop app's local RPC pipe (Windows, stdlib only).

Protocol: https://docs.discord.com/developers/topics/rpc
Each frame is <opcode:int32 LE><length:int32 LE><JSON>.
The pipe is opened for overlapped I/O, so that waiting for Discord costs nothing: select() only
takes sockets on Windows.
"""

import json
import struct
import time
import uuid
import _winapi

import channel_filter
from log import show

PIPE_NAME = r"\\.\pipe\discord-ipc-{}"
READ_SIZE = 65536
OP_HANDSHAKE, OP_FRAME, OP_CLOSE, OP_PING, OP_PONG = range(5)
OP_NAMES = ("HANDSHAKE", "FRAME", "CLOSE", "PING", "PONG")
# who is in your channel and who is talking: shown in the window, never written to disk
PRIVATE_EVENTS = ("VOICE_STATE_CREATE", "VOICE_STATE_UPDATE", "VOICE_STATE_DELETE",
                  "SPEAKING_START", "SPEAKING_STOP")


class DiscordError(Exception):
    """Discord answered a command with an error."""

    def __init__(self, code, message):
        super().__init__(f"Discord error {code}: {message}")
        self.code = code


def trace(direction, op, payload):
    """Log one message, if debug_discord_events is on.

    Only names and ids are picked out: payloads also carry the login token.
    """
    if not channel_filter.debug_events():
        return
    data = payload.get("data") or {}
    args = payload.get("args") or {}
    cmd, evt = payload.get("cmd"), payload.get("evt")
    words = [direction, cmd or OP_NAMES[op], evt]
    for source in (args, data, data.get("user") or {}):
        for key in ("guild_id", "channel_id", "user_id", "id"):
            if isinstance(source.get(key), str):
                words.append(f"{key}={source[key]}")
    if evt == "ERROR":
        words.append(f"{data.get('code')}: {data.get('message')}")
    private = cmd == "DISPATCH" and evt in PRIVATE_EVENTS
    show(" ".join(word for word in words if word), keep=not private)


class DiscordIPC:
    def __init__(self, client_id):
        self.client_id = client_id
        self._pipe = None
        self._read = None  # the overlapped read in progress
        self._buffer = bytearray()  # received, not yet taken apart into frames
        self._backlog = []  # events received while waiting for a command reply

    def connect(self):
        for index in range(10):
            try:
                self._pipe = _winapi.CreateFile(
                    PIPE_NAME.format(index), _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
                    _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED, _winapi.NULL)
                break
            except OSError:
                continue
        else:
            raise ConnectionError("Discord is not running")

        self._send(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
        op, data = self._read_frame(timeout=10)
        if op == OP_CLOSE or data.get("evt") != "READY":
            raise ConnectionError(f"handshake rejected: {data.get('message', data)}")

    def close(self):
        if self._read:
            try:
                self._read.cancel()
                self._read.GetOverlappedResult(True)  # Windows lets go of the buffer
            except OSError:
                pass
            self._read = None
        if self._pipe:
            _winapi.CloseHandle(self._pipe)
            self._pipe = None

    def wait(self, timeout, *others):
        """Sleep until Discord sends something, one of the other handles is signalled, or timeout."""
        if self._backlog or self._has_frame():
            return
        self._start_read()
        # Windows may end a wait up to one timer tick early, and the caller would then spin
        # until its time has really come
        _winapi.WaitForMultipleObjects([self._read.event, *others], False, int(timeout * 1000) + 16)

    def request(self, cmd, args=None, evt=None, timeout=15):
        """Send a command and return the reply's data."""
        nonce = str(uuid.uuid4())
        payload = {"cmd": cmd, "args": args or {}, "nonce": nonce}
        if evt:
            payload["evt"] = evt
        self._send(OP_FRAME, payload)

        deadline = time.monotonic() + timeout
        while True:
            reply = self._read_message(timeout=max(0.0, deadline - time.monotonic()))
            if reply is None:
                raise ConnectionError(f"no reply to {cmd}")
            if reply.get("nonce") != nonce:
                self._backlog.append(reply)
                continue
            if reply.get("evt") == "ERROR":
                error = reply.get("data") or {}
                raise DiscordError(error.get("code"), error.get("message"))
            return reply.get("data")

    def poll(self):
        """Return the next pending event, or None without blocking."""
        if self._backlog:
            return self._backlog.pop(0)
        return self._read_message(timeout=0)

    def _read_message(self, timeout):
        deadline = time.monotonic() + timeout
        while True:
            if not self._receive(max(0.0, deadline - time.monotonic())):
                return None
            op, data = self._read_frame()
            if op == OP_FRAME:
                return data
            if op == OP_PING:
                self._send(OP_PONG, data)
            elif op == OP_CLOSE:
                raise ConnectionError(f"Discord closed the connection: {data.get('message')}")

    def _start_read(self):
        if self._read is None:
            self._read, _ = _winapi.ReadFile(self._pipe, READ_SIZE, overlapped=True)

    def _has_frame(self):
        if len(self._buffer) < 8:
            return False
        return len(self._buffer) >= 8 + struct.unpack_from("<i", self._buffer, 4)[0]

    def _receive(self, timeout):
        """Collect data until a whole frame is there. False if it is not there in time."""
        deadline = time.monotonic() + timeout
        while not self._has_frame():
            self._start_read()
            left = int(max(0.0, deadline - time.monotonic()) * 1000)
            if _winapi.WaitForSingleObject(self._read.event, left) != _winapi.WAIT_OBJECT_0:
                return False
            read, self._read = self._read, None
            count, _ = read.GetOverlappedResult(True)  # raises if the pipe broke
            if not count:
                raise ConnectionError("Discord pipe closed")
            self._buffer += read.getbuffer()
        return True

    def _send(self, op, payload):
        trace("->", op, payload)
        body = json.dumps(payload).encode("utf-8")
        data = struct.pack("<ii", op, len(body)) + body
        while data:
            write, _ = _winapi.WriteFile(self._pipe, data, overlapped=True)
            count, _ = write.GetOverlappedResult(True)
            data = data[count:]

    def _read_frame(self, timeout=None):
        if not self._receive(15 if timeout is None else timeout):
            raise ConnectionError("Discord did not answer")
        op, length = struct.unpack_from("<ii", self._buffer)
        payload = json.loads(self._buffer[8:8 + length].decode("utf-8"))
        del self._buffer[:8 + length]
        trace("<-", op, payload)
        return op, payload
