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
    """UDP-to-HTTP adapter with a bounded queue and fixed worker pool.

    Backward compatible with the original run_one.py command line: workers
    and queue size have defaults, so the old runner does not need new flags.
    On SIGTERM/SIGINT the UDP listener stops first, then workers drain queued
    packets before the adapter exits and writes adapter-summary.json.
    """

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.stop_event = threading.Event()
        self.receiver_done = threading.Event()
        self.log_lock = threading.Lock()
        self.stats_lock = threading.Lock()
        self.local = threading.local()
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
            # Keep CA-chain and hostname/IP verification enabled. The supplied
            # lab CA lacks the Key Usage extension required by OpenSSL strict
            # profile checks. Disable ONLY VERIFY_X509_STRICT for this lab CA.
            self.ssl_context = ssl.create_default_context(cafile=self.args.ca_cert)
            strict_flag = getattr(ssl, "VERIFY_X509_STRICT", 0)
            if strict_flag:
                self.ssl_context.verify_flags &= ~strict_flag
            self.ssl_context.verify_mode = ssl.CERT_REQUIRED
            self.ssl_context.check_hostname = True

        self.log_file: TextIO | None = None
        self.log_writer: csv.writer | None = None

    def _new_connection(self) -> http.client.HTTPConnection:
        if self.args.scheme == "https":
            return http.client.HTTPSConnection(
                self.args.server_host,
                self.args.server_port,
                timeout=self.args.timeout,
                context=self.ssl_context,
            )
        return http.client.HTTPConnection(
            self.args.server_host,
            self.args.server_port,
            timeout=self.args.timeout,
        )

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
            response_body = response.read()  # Consume the body before connection reuse.
            status = response.status
            detail = response_body.decode("utf-8", errors="replace")[:100]
            ok = 200 <= status < 300
            if not owns_connection and (response.will_close or connection.sock is None):
                connection.close()
                self.local.connection = None
            return ok, status, detail
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            connection.close()
            if not owns_connection:
                self.local.connection = None
            return False, None, str(exc)
        finally:
            if owns_connection:
                connection.close()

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
        if self.log_writer is None or self.log_file is None:
            return
        now_ns = time.time_ns()
        with self.log_lock:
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
                try:
                    item = self.pending.get(timeout=0.1)
                except queue.Empty:
                    # Do not exit just because shutdown was requested: the
                    # receiver must have stopped and the queue must be empty.
                    if self.receiver_done.is_set() and self.pending.empty():
                        return
                    continue

                payload, source, sensor_id, sequence_id = item
                try:
                    self._count("started")
                    try:
                        ok, status, detail = self._forward(payload)
                    except Exception as exc:  # Keep one bad request from killing a worker.
                        ok, status, detail = False, None, f"Unexpected forwarding error: {exc}"
                    self._write_log(
                        sensor_id, sequence_id, source[0], source[1], len(payload),
                        ok, status, detail,
                    )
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
                connection.close()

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

    def _write_summary(self, actual_rcvbuf: int) -> None:
        with self.stats_lock:
            summary = dict(self.stats)
        summary.update(
            workers=self.args.workers,
            queue_size=self.args.queue_size,
            udp_rcvbuf_bytes=actual_rcvbuf,
            queue_remaining=self.pending.qsize(),
            abandoned_at_cutoff=max(0, summary["enqueued"] - summary["started"]),
        )
        if self.log_file is not None:
            self.log_file.flush()
            self.log_file.close()
            self.log_file = None
        if self.args.log:
            summary_path = os.path.join(
                os.path.dirname(os.path.abspath(self.args.log)), "adapter-summary.json"
            )
            with open(summary_path, "w", encoding="utf-8") as handle:
                json.dump(summary, handle, indent=2)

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
            f"workers={self.args.workers}, queue_size={self.args.queue_size}",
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
            # Stop input first, then let every accepted datagram finish.
            self.stop_event.set()
            udp_socket.close()
            self.receiver_done.set()
            for worker in workers:
                worker.join()
            self._write_summary(actual_rcvbuf)

    def stop(self, *_: object) -> None:
        self.stop_event.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="UDP-to-HTTP IoT adapter with parallel workers")
    parser.add_argument("--udp-host", default="0.0.0.0", help="UDP bind address")
    parser.add_argument("--udp-port", type=int, default=5000, help="UDP listen port")
    parser.add_argument("--server-host", default="10.0.3.2", help="HTTP server IP/host")
    parser.add_argument("--server-port", type=int, default=8080, help="HTTP/HTTPS port")
    parser.add_argument("--scheme", choices=("http", "https"), default="http")
    parser.add_argument("--ca-cert", default="", help="CA certificate PEM required for HTTPS")
    parser.add_argument("--path", default="/telemetry")
    parser.add_argument(
        "--mode", choices=("keep-alive", "new"), default="keep-alive",
        help="Reuse one HTTP connection per worker or open a new connection per packet",
    )
    parser.add_argument(
        "--timeout", type=float, default=10.0,
        help="HTTP request/socket timeout in seconds (default: 10)",
    )
    # Defaults preserve compatibility with the user's original run_one.py.
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--queue-size", type=int, default=4096)
    parser.add_argument("--log", default="")
    parser.add_argument("--ready-file", default="")
    args = parser.parse_args()

    for name in ("udp_port", "server_port"):
        if not 1 <= getattr(args, name) <= 65535:
            parser.error(f"--{name.replace('_', '-')} must be between 1 and 65535")
    if not 1 <= args.workers <= 64 or args.queue_size < 1:
        parser.error("--workers must be 1..64 and --queue-size must be positive")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.scheme == "https":
        if not args.ca_cert:
            parser.error("--scheme https requires --ca-cert")
        if not os.path.isfile(args.ca_cert):
            parser.error(f"CA certificate not found: {args.ca_cert}")

    try:
        adapter = Adapter(args)
    except OSError as exc:
        parser.error(f"Cannot initialize HTTP/TLS connection context: {exc}")
    signal.signal(signal.SIGINT, adapter.stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, adapter.stop)
    try:
        adapter.run()
    except OSError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
