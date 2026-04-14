from __future__ import annotations

import contextlib
import queue
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path


HOST = "127.0.0.1"
PROJECT_DIR = Path(__file__).resolve().parent
ENCODING = "utf-8"


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


def wait_for_server(host: str, port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout

    while time.time() < deadline:
        with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as probe:
            try:
                probe.connect((host, port))
                return
            except OSError:
                time.sleep(0.05)

    raise TimeoutError(f"Server {host}:{port} did not start in time.")


class ChatClient:
    def __init__(self, host: str, port: int, username: str, group: str) -> None:
        self.connection = socket.create_connection((host, port), timeout=5)
        self.connection.settimeout(None)
        self.reader = self.connection.makefile("r", encoding=ENCODING, newline="\n")
        self.messages: queue.Queue[str] = queue.Queue()
        self.history: list[str] = []
        self.stop_event = threading.Event()
        self.listener = threading.Thread(target=self._listen, daemon=True)
        self.listener.start()

        self.wait_for_text("Welcome to the server.")
        self.wait_for_text("Enter your username:")
        self.send(username)
        self.wait_for_text("Enter a group name")
        self.send(group)
        self.wait_for_text("[server] Commands:")

    def _listen(self) -> None:
        try:
            while not self.stop_event.is_set():
                line = self.reader.readline()
                if not line:
                    return

                message = line.rstrip("\r\n")
                self.history.append(message)
                self.messages.put(message)
        except OSError:
            return

    def send(self, message: str) -> None:
        self.connection.sendall(f"{message}\n".encode(ENCODING))

    def wait_for_text(self, text: str, timeout: float = 5.0) -> str:
        deadline = time.time() + timeout

        while time.time() < deadline:
            remaining = max(0.01, deadline - time.time())
            try:
                line = self.messages.get(timeout=remaining)
            except queue.Empty:
                break

            if text in line:
                return line

        joined = "\n".join(self.history)
        raise AssertionError(f"'{text}' was not received. Messages received:\n{joined}")

    def assert_no_text(self, text: str, timeout: float = 0.75) -> None:
        deadline = time.time() + timeout

        while time.time() < deadline:
            remaining = max(0.01, deadline - time.time())
            try:
                line = self.messages.get(timeout=remaining)
            except queue.Empty:
                return

            if text in line:
                raise AssertionError(f"Unexpected message received: {line}")

    def drain_messages(self) -> None:
        while True:
            try:
                self.messages.get_nowait()
            except queue.Empty:
                return

    def close(self) -> None:
        if self.stop_event.is_set():
            return

        self.stop_event.set()
        with contextlib.suppress(OSError):
            self.connection.sendall(b"/quit\n")
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            self.connection.close()
        with contextlib.suppress(OSError):
            self.reader.close()
        self.listener.join(timeout=1)


class ChatApplicationIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.port = get_free_port()
        self.server = subprocess.Popen(
            [
                sys.executable,
                "chat_server.py",
                "--host",
                HOST,
                "--port",
                str(self.port),
            ],
            cwd=PROJECT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.clients: list[ChatClient] = []
        wait_for_server(HOST, self.port)

    def tearDown(self) -> None:
        for client in reversed(self.clients):
            client.close()

        if self.server.poll() is None:
            self.server.terminate()
            try:
                self.server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.server.kill()
                self.server.wait(timeout=5)
        if self.server.stdout is not None:
            self.server.stdout.close()

    def connect_client(self, username: str, group: str) -> ChatClient:
        client = ChatClient(HOST, self.port, username, group)
        self.clients.append(client)
        return client

    def test_step1_two_clients_can_chat_through_single_server(self) -> None:
        alice = self.connect_client("alice", "lobby")
        bob = self.connect_client("bob", "lobby")

        alice.drain_messages()
        bob.drain_messages()

        alice.send("Hello Bob")

        expected = "[lobby] alice: Hello Bob"
        alice.wait_for_text(expected)
        bob.wait_for_text(expected)

    def test_step2_server_broadcasts_to_more_than_two_clients(self) -> None:
        alice = self.connect_client("alice", "lobby")
        bob = self.connect_client("bob", "lobby")
        carol = self.connect_client("carol", "lobby")

        alice.drain_messages()
        bob.drain_messages()
        carol.drain_messages()

        carol.send("Hello everyone")

        expected = "[lobby] carol: Hello everyone"
        alice.wait_for_text(expected)
        bob.wait_for_text(expected)
        carol.wait_for_text(expected)

    def test_step3_messages_stay_inside_the_same_group(self) -> None:
        alice = self.connect_client("alice", "group1")
        bob = self.connect_client("bob", "group1")
        carol = self.connect_client("carol", "group2")

        alice.drain_messages()
        bob.drain_messages()
        carol.drain_messages()

        alice.send("Only group1")

        expected = "[group1] alice: Only group1"
        alice.wait_for_text(expected)
        bob.wait_for_text(expected)
        carol.assert_no_text(expected)

    def test_groups_command_lists_active_groups(self) -> None:
        alice = self.connect_client("alice", "group1")
        bob = self.connect_client("bob", "group2")

        alice.drain_messages()
        bob.drain_messages()

        alice.send("/groups")

        response = alice.wait_for_text("[server] Active groups:")
        self.assertIn("group1", response)
        self.assertIn("group2", response)


if __name__ == "__main__":
    unittest.main(verbosity=2)
