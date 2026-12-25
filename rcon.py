"""Minimální RCON klient: příkazy běžícímu Minecraft serveru i po restartu webu."""
import socket
import struct

LOGIN, COMMAND = 3, 2
AUTH_FAILED = -1


def _send(sock, packet_type, payload):
    body = struct.pack("<ii", 1, packet_type) + payload.encode("utf-8") + b"\0\0"
    sock.sendall(struct.pack("<i", len(body)) + body)


def send_rcon_command(port, password, command, timeout=5):
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        stream = sock.makefile("rb")

        _send(sock, LOGIN, password)
        size, request_id = struct.unpack("<ii", stream.read(8))
        if request_id == AUTH_FAILED:
            raise PermissionError("RCON odmítl heslo")
        stream.read(size - 4)

        _send(sock, COMMAND, command)
        # Ne každý server na příkaz odpoví; po ukončení zápisu ho ale zpracuje a spojení zavře
        sock.shutdown(socket.SHUT_WR)
        stream.read()
