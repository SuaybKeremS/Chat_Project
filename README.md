# Chat Application Project

A console-based chat application built with Python `socket` and `threading`. Multiple clients connect to a single server, chat in shared groups, switch groups at runtime, and stay isolated from users in other groups.

## Features

- Single server with multiple concurrent clients
- Group-based messaging
- Runtime group switching with `/switch <group_name>`
- Active group listing with `/groups`
- Group member listing with `/who`
- Automated integration tests
- GitHub Actions workflow for test automation

## Project Structure

- `chat_server.py`: Accepts client connections, manages sessions, and broadcasts messages.
- `chat_client.py`: Console client that sends messages and listens for incoming messages in parallel.
- `test_chat_application.py`: Integration tests for the required assignment behaviors.
- `Project.pdf`: Assignment brief.

## Requirements

- Python 3.10 or newer

## Run the Project

1. Start the server:

```powershell
python chat_server.py
```

2. Open a new terminal for each client and start the client:

```powershell
python chat_client.py
```

3. When prompted:

- Enter a username
- Enter a group name, or leave it blank to join `lobby`

You can also connect to a server running on another machine:

```powershell
python chat_client.py --host 192.168.1.20 --port 5000
```

## Available Commands

- `/groups`: Lists the active groups on the server.
- `/who`: Lists the users in your current group.
- `/switch <group_name>`: Moves you to another group.
- `/quit`: Closes the client connection.

## How It Works

- The server opens one TCP socket and listens for incoming connections.
- Each client connection is handled in its own thread.
- Every connected user is stored with a username, connection, and current group.
- When a user sends a normal message, the server broadcasts it only to users in the same group.
- Commands starting with `/` are handled separately from chat messages.

## Assignment Coverage

### Step 1

- Two clients can chat through a single server.

### Step 2

- More than two clients can chat concurrently through the same server.

### Step 3

- Multiple groups can exist at the same time.
- Messages are delivered only to clients inside the same group.
- Only one server is required.

## Run the Tests

```powershell
python -m unittest -v test_chat_application.py
```

The tests verify:

- Two-client communication through one server
- Broadcasting to more than two clients
- Group isolation
- Active group listing with `/groups`

## GitHub Publishing Notes

- `.gitignore` excludes Python cache files, virtual environments, and editor-specific files.
- `.github/workflows/python-tests.yml` runs the integration test suite on pushes and pull requests.
- The repository is ready to be initialized and pushed to GitHub.
