"""Exercise a local, previously EULA-authorized test installation twice."""
import argparse
import json
from pathlib import Path
import queue
import socket
import struct
import subprocess
import threading
import time


def varint(value):
    data = bytearray()
    while value > 127:
        data.append((value & 127) | 128)
        value >>= 7
    data.append(value)
    return bytes(data)


def read_varint(stream):
    value = 0
    for shift in range(0, 35, 7):
        byte = stream.read(1)
        if not byte:
            raise EOFError("Incomplete server status")
        value |= (byte[0] & 127) << shift
        if byte[0] < 128:
            return value
    raise ValueError("Oversize VarInt")


def status(port):
    host = b"127.0.0.1"
    handshake = b"\0" + varint(0xffffffff) + varint(len(host)) + host + struct.pack(">HB", port, 1)
    with socket.create_connection(("127.0.0.1", port), 10) as conn:
        conn.sendall(varint(len(handshake)) + handshake + b"\x01\x00")
        with conn.makefile("rb") as stream:
            size = read_varint(stream)
            if size > 2**20 or read_varint(stream) != 0:
                raise ValueError("Unexpected server status packet")
            length = read_varint(stream)
            if length > size:
                raise ValueError("Bad status length")
            return json.loads(stream.read(length))


def run(args, first):
    with (args.directory / ("first.log" if first else "second.log")).open("w") as log:
        proc = subprocess.Popen(["java", "-Xmx2G", "--add-modules=jdk.incubator.vector",
                                 "-jar", str(args.jar.resolve()), "--nogui"],
                                cwd=args.directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace")
        lines = queue.Queue()

        def consume():
            for line in proc.stdout:
                log.write(line)
                log.flush()
                lines.put(line)
            lines.put(None)

        def wait_for(needle):
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                line = lines.get(timeout=max(0.1, deadline - time.monotonic()))
                if line is None:
                    raise RuntimeError("Server exited waiting for " + needle)
                if needle in line:
                    return
            raise TimeoutError(needle)

        def send(command):
            proc.stdin.write(command + "\n")
            proc.stdin.flush()

        thread = threading.Thread(target=consume)
        thread.start()
        try:
            wait_for("Done (")
            version = status(args.port)["version"]
            print(version)
            if args.version not in version["name"].split():
                raise RuntimeError("Unexpected version")
            if first:
                send("scoreboard objectives add leaf_smoke dummy")
                send("scoreboard players set marker leaf_smoke 731")
                send("save-all flush")
                wait_for("Saved the game")
            send("scoreboard players get marker leaf_smoke")
            wait_for("marker has 731")
            send("stop")
            if proc.wait(timeout=120) != 0:
                raise RuntimeError("Unclean exit")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("version")
    parser.add_argument("--port", type=int, default=25580)
    args = parser.parse_args()
    if not args.jar.is_file() or not (args.directory / "eula.txt").is_file():
        parser.error("Supply a server jar and an authorized test directory containing eula.txt")
    with (args.directory / "server.properties").open("x") as out:
        out.write(f"server-ip=127.0.0.1\nserver-port={args.port}\nlevel-seed=731\n"
                  "view-distance=4\nsimulation-distance=4\nenable-status=true\n")
    for first in (True, False):
        run(args, first)
