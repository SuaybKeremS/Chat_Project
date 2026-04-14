from __future__ import annotations

import argparse
import socket
import threading
from dataclasses import dataclass, field


DEFAULT_GROUP = "lobby"
ENCODING = "utf-8"


@dataclass
class ClientSession:
    connection: socket.socket
    address: tuple[str, int]
    username: str
    group: str
    send_lock: threading.Lock = field(default_factory=threading.Lock)

    def send(self, message: str) -> None:
        payload = f"{message}\n".encode(ENCODING)
        with self.send_lock:
            self.connection.sendall(payload)


clients: dict[int, ClientSession] = {}
clients_lock = threading.Lock()


def normalize_group(name: str | None) -> str:
    cleaned = (name or "").strip()
    return cleaned or DEFAULT_GROUP


def read_line(reader) -> str | None:
    line = reader.readline()
    if not line:
        return None
    return line.rstrip("\r\n")


def remove_client(session: ClientSession) -> None:
    with clients_lock:
        clients.pop(session.connection.fileno(), None)


def clients_in_group(group: str) -> list[ClientSession]:
    with clients_lock:
        return [session for session in clients.values() if session.group == group]


def list_groups() -> list[str]:
    with clients_lock:
        return sorted({session.group for session in clients.values()})


def broadcast(group: str, message: str) -> None:
    disconnected: list[ClientSession] = []

    for session in clients_in_group(group):
        try:
            session.send(message)
        except OSError:
            disconnected.append(session)

    for session in disconnected:
        disconnect(session, announce=False)


def disconnect(session: ClientSession, announce: bool = True) -> None:
    remove_client(session)

    try:
        session.connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    finally:
        try:
            session.connection.close()
        except OSError:
            pass

    if announce:
        broadcast(
            session.group,
            f"[server] {session.username} left the group. Group: {session.group}",
        )
        print(
            f"{session.username} connection closed "
            f"({session.address[0]}:{session.address[1]})."
        )


def handle_command(session: ClientSession, command: str) -> bool:
    if command == "/quit":
        session.send("[server] Closing connection...")
        return False

    if command == "/groups":
        groups = ", ".join(list_groups())
        session.send(f"[server] Active groups: {groups}")
        return True

    if command == "/who":
        members = ", ".join(
            sorted(client.username for client in clients_in_group(session.group))
        )
        session.send(f"[server] Users in {session.group}: {members}")
        return True

    if command.startswith("/switch"):
        parts = command.split(maxsplit=1)
        if len(parts) != 2:
            session.send("[server] Usage: /switch <group_name>")
            return True

        new_group = normalize_group(parts[1])
        old_group = session.group

        if old_group == new_group:
            session.send(f"[server] You are already in {new_group}.")
            return True

        with clients_lock:
            stored = clients.get(session.connection.fileno())
            if stored is not None:
                stored.group = new_group
            session.group = new_group

        broadcast(old_group, f"[server] {session.username} left the group: {old_group}")
        broadcast(new_group, f"[server] {session.username} joined the group: {new_group}")
        session.send(f"[server] Your new group: {new_group}")
        return True

    session.send(
        "[server] Unknown command. Supported commands: /groups, /who, /switch, /quit"
    )
    return True


def handle_client(connection: socket.socket, address: tuple[str, int]) -> None:
    session: ClientSession | None = None
    reader = connection.makefile("r", encoding=ENCODING, newline="\n")

    try:
        connection.sendall(
            (
                "Welcome to the server.\n"
                "Enter your username:\n"
            ).encode(ENCODING)
        )
        username = read_line(reader)
        if username is None or not username.strip():
            return

        connection.sendall(
            (
                "Enter a group name (leave blank to use lobby):\n"
            ).encode(ENCODING)
        )
        group = normalize_group(read_line(reader))

        session = ClientSession(
            connection=connection,
            address=address,
            username=username.strip(),
            group=group,
        )

        with clients_lock:
            clients[connection.fileno()] = session

        print(f"{session.username} connected ({address[0]}:{address[1]}) -> {session.group}")
        session.send("[server] Commands: /groups, /who, /switch <group_name>, /quit")
        broadcast(session.group, f"[server] {session.username} joined the group: {session.group}")

        while True:
            incoming = read_line(reader)
            if incoming is None:
                break

            message = incoming.strip()
            if not message:
                continue

            if message.startswith("/"):
                should_continue = handle_command(session, message)
                if not should_continue:
                    break
                continue

            broadcast(session.group, f"[{session.group}] {session.username}: {message}")

    except ConnectionResetError:
        pass
    finally:
        reader.close()
        if session is not None:
            disconnect(session)
        else:
            try:
                connection.close()
            except OSError:
                pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-client chat server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")
    parser.add_argument("--port", type=int, default=5000, help="Port to bind")
    args = parser.parse_args()

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((args.host, args.port))
    server_socket.listen()

    print(f"Chat server listening on: {args.host}:{args.port}")
    print("Use Ctrl+C to stop the server.")

    try:
        while True:
            connection, address = server_socket.accept()
            worker = threading.Thread(
                target=handle_client,
                args=(connection, address),
                daemon=True,
            )
            worker.start()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server_socket.close()


if __name__ == "__main__":
    main()
