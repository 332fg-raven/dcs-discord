import json
import struct

import discord_rpc

from .support import TempDirTest


class FrameTest(TempDirTest):
    """Frames already in the buffer, so no Discord pipe is needed."""

    def setUp(self):
        super().setUp()
        self.ipc = discord_rpc.DiscordIPC("client")

    def receive(self, payload, op=discord_rpc.OP_FRAME):
        body = json.dumps(payload).encode()
        self.ipc._buffer += struct.pack("<ii", op, len(body)) + body

    def test_frames_are_taken_apart(self):
        self.receive({"evt": "one"})
        self.receive({"evt": "two"})
        self.assertEqual(self.ipc.poll(), {"evt": "one"})
        self.assertEqual(self.ipc.poll(), {"evt": "two"})

    def test_part_of_a_frame_is_not_a_frame(self):
        self.ipc._buffer += struct.pack("<ii", discord_rpc.OP_FRAME, 10) + b"{"
        self.assertFalse(self.ipc._has_frame())
