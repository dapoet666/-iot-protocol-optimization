from __future__ import annotations

import argparse
import csv
import http.client
import json
import os
import queue
import signal
import socket
import ssl
import struct
import sys
import threading
import time
from datetime import datetime, timezone
from typing import TextIO

SENSOR_RECORD = struct.Struct("!HIf")
SENSOR_PACKET_SIZE = SENSOR_RECORD.size


class Adapter:
    """UDP-to-HTTP adapter with bounded parallel workers and bounded shutdown.

    Compatible with the project's run_one.py CLI. On SIGTERM/SIGINT it stops
    accepting UDP packets, drains the HTTP queue for a finite grace period,
    allows in-flight requests to finish up to their socket timeout, then writes
    adapter-summary.json even if some queued items remain.
    """

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.stop_event = threading.Event()
        self.receiver_done = threading.Event()
        self.shutdown_deadline: float | None = None
        self.log_lock = threading.Lock()
        self.stats_lock = threading.Lock()
        self.connection_lock = threading.Lock()
        self.local = threading.local()
        self.active_connections: set[http.client.HTTPConnection] = set()
        self.pending: queue.Queue[tuple[bytes, tuple[str, int], int, int]] = queue.Queue(
            maxsize=args.queue_size
        )
        self.stats = {
            "udp_received": 0,
            "invalid": 0,
            "enqueued": 0,
            "queue_full": 0,
            "started": 0,
            "completed": 0,
            "success": 0,
            "failed": 0,
        }
        self.ssl_context: ssl.SSLContext | None = None
        if self.args.scheme == "https":
            self.ssl_context = ssl.create_default_context(cafile=self.args.ca_cert)
            strict_flag = getattr(ssl, "VERIFY_X509_STRICT", 0)
            if strict_flag:
                self.ssl_context.verify_flags &= ~strict_flag
            self.ssl_context.verify_mode = ssl.CERT_REQUIRED
            self.ssl_context.check_hostname = True

        self.log_file: TextIO | None = None
        self.log_writer: csv.writer | None = None

    def _register_connection(self, connection: http.client.HTTPConnection) -> None:
        with self.connection_lock:
            self.active_connections.add(connection)

    def _unregister_connection(self, connection: http.client.HTTPConnection) -> None:
        with self.connection_lock:
            self.active_connections.discard(connection)

    def _close_connection(self, connection: http.client.HTTPConnection) -> None:
        try:
            connection.close()
        finally:
            self._unregister_connection(connection)

    def _close_active_connections(self) -> None:
        with self.connection_lock:
            connections = list(self.active_connections)
        for connection in connections:
            try:
                connection.close()
            except Exception:
                pass
            finally:
                self._unregister_connection(connection)

    def _new_connection(self) -> http.client.HTTPConnection:
        if self.args.scheme == "https":
            connection: http.client.HTTPConnection = http.client.HTTPSConnection(
                self.args.server_host,
                self.args.server_port,
                timeout=self.args.timeout,
                context=self.ssl_context,
            )
        else:
            connection = http.client.HTTPConnection(
                self.args.server_host,
                self.args.server_port,
                timeout=self.args.timeout,
            )
        self._register_connection(connection)
        return connection

    def _get_keepalive_connection(self) -> http.client.HTTPConnection:
        connection = getattr(self.local, "connection", None)
        if connection is None:
            connection = self._new_connection()
            self.local.connection = connection
        return connection

    def _forward(self, payload: bytes) -> tuple[bool, int | None, str]:
        owns_connection = self.args.mode == "new"
        connection = self._new_connection() if owns_connection else self._get_keepalive_connection()
        headers = {
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(payload)),
        }
        if owns_connection:
            headers["Connection"] = "close"

        try:
            connection.request("POST", self.args.path, body=payload, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
            status = response.status
            detail = response_body.decode("utf-8", errors="replace")[:100]
            ok = 200 <= status < 300
            if not owns_connection and (response.will_close or connection.sock is None):
                self._close_connection(connection)
                self.local.connection = None
            return ok, status, detail
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            self._close_connection(connection)
            if not owns_connection:
                self.local.connection = None
            return False, None, str(exc)
        finally:
            if owns_connection:
                self._close_connection(connection)

    def _count(self, field: str) -> None:
        with self.stats_lock:
            self.stats[field] += 1

    def _write_log(
        self,
        sensor_id: int | str,
        sequence_id: int | str,
        source_ip: str,
        source_port: int,
        payload_size: int,
        success: bool,
        http_status: int | None,
        detail: str,
    ) -> None:
        now_ns = time.time_ns()
        with self.log_lock:
            if self.log_writer is None or self.log_file is None:
                return
            self.log_writer.writerow(
                [
                    now_ns,
                    datetime.fromtimestamp(now_ns / 1_000_000_000, timezone.utc).isoformat(),
                    sensor_id,
                    sequence_id,
                    source_ip,
                    source_port,
                    payload_size,
                    self.args.mode,
                    "OK" if success else "ERROR",
                    http_status if http_status is not None else "",
                    detail.replace("\n", " ")[:200],
                ]
            )
            self.log_file.flush()

    def _worker(self) -> None:
        try:
            while True:
                # After the receiver stops, workers may drain only until this
                # fixed deadline. This prevents an unbounded join at high loss.
                deadline = self.shutdown_deadline
                if self.receiver_done.is_set() and deadline is not None:
                    if time.monotonic() >= deadline:
                        return

                try:
                    item = self.pending.get(timeout=0.1)
                except queue.Empty:
                    if self.receiver_done.is_set() and self.pending.empty():
                        return
                    continue

                payload, source, sensor_id, sequence_id = item
                # If the deadline elapsed just after get(), put the item back so
                # it remains visible in queue_remaining/abandoned diagnostics.
                deadline = self.shutdown_deadline
                if self.receiver_done.is_set() and deadline is not None and time.monotonic() >= deadline:
                    try:
                        self.pending.put_nowait(item)
                    finally:
                        self.pending.task_done()
                    return

                try:
                    self._count("started")
                    try:
                        ok, status, detail = self._forward(payload)
                    except Exception as exc:
                        ok, status, detail = False, None, f"Unexpected forwarding error: {exc}"
                    try:
                        self._write_log(
                            sensor_id, sequence_id, source[0], source[1], len(payload),
                            ok, status, detail,
                        )
                    except Exception as exc:
                        print(f"Adapter log write failed: {exc}", file=sys.stderr, flush=True)
                    self._count("success" if ok else "failed")
                    self._count("completed")
                    if not ok:
                        print(
                            f"Forward failed: sensor={sensor_id}, seq={sequence_id}: {detail}",
                            file=sys.stderr,
                            flush=True,
                        )
                finally:
                    self.pending.task_done()
        finally:
            connection = getattr(self.local, "connection", None)
            if connection is not None:
                self._close_connection(connection)
                self.local.connection = None

    def _open_log(self) -> None:
        if not self.args.log:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.args.log)), exist_ok=True)
        self.log_file = open(self.args.log, "w", newline="", encoding="utf-8")
        self.log_writer = csv.writer(self.log_file)
        self.log_writer.writerow(
            [
                "adapter_epoch_ns",
                "adapter_time_utc",
                "sensor_id",
                "seq",
                "sensor_ip",
                "sensor_port",
                "udp_payload_bytes",
                "http_mode",
                "forward_status",
                "http_status",
                "detail",
            ]
        )
        self.log_file.flush()

    def _write_summary(self, actual_rcvbuf: int, workers_alive: list[str]) -> None:
        with self.stats_lock:
            summary = dict(self.stats)
        queue_remaining = self.pending.qsize()
        summary.update(
            workers=self.args.workers,
            queue_size=self.args.queue_size,
            udp_rcvbuf_bytes=actual_rcvbuf,
            shutdown_grace_seconds=self.args.shutdown_grace,
            workers_alive_after_shutdown=workers_alive,
            queue_remaining=queue_remaining,
            abandoned_at_cutoff=max(0, summary["enqueued"] - summary["started"]),
        )

        with self.log_lock:
            if self.log_file is not None:
                self.log_file.flush()
                self.log_file.close()
                self.log_file = None
                self.log_writer = None

        if self.args.log:
            summary_path = os.path.join(
                os.path.dirname(os.path.abspath(self.args.log)), "adapter-summary.json"
            )
            temporary_path = summary_path + ".tmp"
            with open(temporary_path, "w", encoding="utf-8") as handle:
                json.dump(summary, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, summary_path)

    def run(self) -> None:
        self._open_log()
        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        udp_socket.bind((self.args.udp_host, self.args.udp_port))
        udp_socket.settimeout(0.1)
        actual_rcvbuf = udp_socket.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)

        workers = [
            threading.Thread(
                target=self._worker,
                name=f"http-worker-{index + 1}",
                daemon=True,
            )
            for index in range(self.args.workers)
        ]
        for worker in workers:
            worker.start()

        if self.args.ready_file:
            ready_path = os.path.abspath(self.args.ready_file)
            os.makedirs(os.path.dirname(ready_path), exist_ok=True)
            with open(ready_path, "w", encoding="utf-8") as ready:
                ready.write("ready\n")

        print(
            f"UDP adapter listening on {self.args.udp_host}:{self.args.udp_port}; "
            f"forwarding to {self.args.scheme}://{self.args.server_host}:"
            f"{self.args.server_port}{self.args.path} using {self.args.mode}; "
            f"workers={self.args.workers}, queue_size={self.args.queue_size}, "
            f"timeout={self.args.timeout}s",
            flush=True,
        )

        try:
            while not self.stop_event.is_set():
                try:
                    payload, source = udp_socket.recvfrom(65535)
                except socket.timeout:
                    continue

                if self.stop_event.is_set():
                    break
                self._count("udp_received")

                if len(payload) != SENSOR_PACKET_SIZE:
                    self._count("invalid")
                    detail = (
                        f"Invalid UDP packet size: expected {SENSOR_PACKET_SIZE}, got {len(payload)}"
                    )
                    self._write_log(
                        "", "", source[0], source[1], len(payload), False, None, detail
                    )
                    print(f"Invalid UDP datagram from {source}: {detail}", file=sys.stderr)
                    continue

                try:
                    sensor_id, sequence_id, _measurement = SENSOR_RECORD.unpack(payload)
                except struct.error as exc:
                    self._count("invalid")
                    self._write_log(
                        "", "", source[0], source[1], len(payload), False, None, str(exc)
                    )
                    continue

                try:
                    self.pending.put_nowait((payload, source, sensor_id, sequence_id))
                    self._count("enqueued")
                except queue.Full:
                    self._count("queue_full")
                    self._write_log(
                        sensor_id, sequence_id, source[0], source[1], len(payload),
                        False, None, "queue_full",
                    )
        finally:
            # Stop accepting new packets, then drain the queue for a bounded time.
            self.stop_event.set()
            udp_socket.close()
            self.shutdown_deadline = time.monotonic() + self.args.shutdown_grace
            self.receiver_done.set()

            # A worker request may be active at the drain deadline. The socket
            # timeout bounds that request; this join budget includes the drain
            # grace plus time for the in-flight HTTP operations to finish.
            join_budget = self.args.shutdown_grace + (3 * self.args.timeout) + 5.0
            join_deadline = time.monotonic() + join_budget
            for worker in workers:
                worker.join(timeout=max(0.0, join_deadline - time.monotonic()))

            alive = [worker.name for worker in workers if worker.is_alive()]
            if alive:
                print(
                    "WARNING: closing active HTTP sockets after bounded shutdown: "
                    + ", ".join(alive),
                    file=sys.stderr,
                    flush=True,
                )
                self._close_active_connections()
                for worker in workers:
                    worker.join(timeout=2.0)
                alive = [worker.name for worker in workers if worker.is_alive()]

            self._write_summary(actual_rcvbuf, alive)
            if self.pending.qsize():
                print(
                    f"WARNING: adapter shutdown left {self.pending.qsize()} queued datagrams; "
                    "see adapter-summary.json",
                    file=sys.stderr,
                    flush=True,
                )
            if alive:
                print(
                    "ERROR: some HTTP workers did not stop cleanly: " + ", ".join(alive),
                    file=sys.stderr,
                    flush=True,
                )

    def stop(self, *_: object) -> None:
        self.stop_event.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="UDP-to-HTTP adapter with bounded parallel workers")
    parser.add_argument("--udp-host", default="0.0.0.0")
    parser.add_argument("--udp-port", type=int, default=5000)
    parser.add_argument("--server-host", default="10.0.3.2")
    parser.add_argument("--server-port", type=int, default=8080)
    parser.add_argument("--scheme", choices=("http", "https"), default="http")
    parser.add_argument("--ca-cert", default="")
    parser.add_argument("--path", default="/telemetry")
    parser.add_argument("--mode", choices=("keep-alive", "new"), default="keep-alive")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="HTTP request/socket timeout in seconds (default: 10)")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--queue-size", type=int, default=4096)
    parser.add_argument("--shutdown-grace", type=float, default=10.0,
                        help="Maximum time to start queued requests during shutdown (default: 10s)")
    parser.add_argument("--log", default="")
    parser.add_argument("--ready-file", default="")
    args = parser.parse_args()

    for name in ("udp_port", "server_port"):
        if not 1 <= getattr(args, name) <= 65535:
            parser.error(f"--{name.replace('_', '-')} must be between 1 and 65535")
    if not 1 <= args.workers <= 64 or args.queue_size < 1:
        parser.error("--workers must be 1..64 and --queue-size must be positive")
    if args.timeout <= 0 or args.shutdown_grace < 0:
        parser.error("--timeout must be positive and --shutdown-grace must be non-negative")
    if args.scheme == "https":
        if not args.ca_cert:
            parser.error("--scheme https requires --ca-cert")
        if not os.path.isfile(args.ca_cert):
            parser.error(f"CA certificate not found: {args.ca_cert}")

    try:
        adapter = Adapter(args)
    except OSError as exc:
        parser.error(f"Cannot initialize HTTP/TLS adapter: {exc}")
    signal.signal(signal.SIGINT, adapter.stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, adapter.stop)
    try:
        adapter.run()
    except OSError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
