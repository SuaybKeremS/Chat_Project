from __future__ import annotations

import argparse
import socket
import threading


ENCODING = "utf-8"


def send_line(connection: socket.socket, message: str) -> None:
    connection.sendall(f"{message}\n".encode(ENCODING))


def receive_messages(connection: socket.socket, stop_event: threading.Event) -> None:
    reader = connection.makefile("r", encoding=ENCODING, newline="\n")

    try:
        while not stop_event.is_set():
            line = reader.readline()
            if not line:
                print("Connection closed.")
                stop_event.set()
                return

            print(line.rstrip("\r\n"))
    except OSError:
        stop_event.set()
    finally:
        reader.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Console chat client")
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    parser.add_argument("--port", type=int, default=5000, help="Server port")
    args = parser.parse_args()

    connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    connection.connect((args.host, args.port))

    print(f"Connected to server: {args.host}:{args.port}")
    print("Type a message and press Enter. Use /quit to exit.")

    stop_event = threading.Event()
    listener = threading.Thread(
        target=receive_messages,
        args=(connection, stop_event),
        daemon=True,
    )
    listener.start()

    try:
        while not stop_event.is_set():
            try:
                message = input()
            except EOFError:
                message = "/quit"

            if not message.strip():
                continue

            send_line(connection, message)

            if message.strip() == "/quit":
                stop_event.set()
                break
    except KeyboardInterrupt:
        try:
            send_line(connection, "/quit")
        except OSError:
            pass
        stop_event.set()
    finally:
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        connection.close()
        listener.join(timeout=1)


if __name__ == "__main__":
    main()
