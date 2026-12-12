from __future__ import annotations

import argparse
import csv
import http.client
import json
import queue
import os
import signal
import socket
import ssl
import struct
import sys
import threading
import time
from datetime import datetime, timezone

SENSOR_RECORD = struct.Struct("!HIf")
SENSOR_PACKET_SIZE = SENSOR_RECORD.size


class Adapter:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.stop_event = threading.Event()
        self.log_lock = threading.Lock()
        # A persistent HTTP connection belongs to exactly one worker.
        self.local = threading.local()
        self.pending = queue.Queue(maxsize=args.queue_size)
        self.stats_lock = threading.Lock()
        self.stats = dict(udp_received=0, invalid=0, enqueued=0, queue_full=0,
                          started=0, completed=0, success=0, failed=0)
        self.ssl_context: ssl.SSLContext | None = None
        if self.args.scheme == "https":
            # Keep CA-chain and hostname/IP verification enabled. The supplied
            # lab CA lacks the Key Usage extension required by OpenSSL strict
            # profile checks. Disable ONLY VERIFY_X509_STRICT so this legacy CA
            # can be used; do not disable CERT_REQUIRED or check_hostname.
            self.ssl_context = ssl.create_default_context(cafile=self.args.ca_cert)
            strict_flag = getattr(ssl, "VERIFY_X509_STRICT", 0)
            if strict_flag:
                self.ssl_context.verify_flags &= ~strict_flag
            self.ssl_context.verify_mode = ssl.CERT_REQUIRED
            self.ssl_context.check_hostname = True
        self.log_file = None
        self.log_writer = None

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
        if getattr(self.local, "connection", None) is None:
            self.local.connection = self._new_connection()
        return self.local.connection

    def _forward(self, payload: bytes) -> tuple[bool, int | None, str]:
        connection: http.client.HTTPConnection
        owns_connection = self.args.mode == "new"

        if owns_connection:
            connection = self._new_connection()
        else:
            connection = self._get_keepalive_connection()

        headers = {
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(payload)),
        }
        if owns_connection:
            headers["Connection"] = "close"

        try:
            connection.request("POST", self.args.path, body=payload, headers=headers)
            response = connection.getresponse()
            response_body = response.read()  # Must consume body before reusing connection.
            status = response.status
            response_text = response_body.decode("utf-8", errors="replace")[:100]
            ok = 200 <= status < 300
            if not owns_connection and (response.will_close or connection.sock is None):
                connection.close()
                self.local.connection = None
            return ok, status, response_text
        except (OSError, http.client.HTTPException) as exc:
            connection.close()
            if not owns_connection:
                self.local.connection = None
            return False, None, str(exc)
        finally:
            if owns_connection:
                connection.close()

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
        if self.log_writer is None:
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

    def _count(self, field: str) -> None:
        with self.stats_lock:
            self.stats[field] += 1

    def _worker(self) -> None:
        try:
            while not self.stop_event.is_set():
                try:
                    payload, source, sensor_id, sequence_id = self.pending.get(timeout=0.1)
                except queue.Empty:
                    continue
                try:
                    if self.stop_event.is_set():
                        continue
                    self._count("started")
                    ok, status, detail = self._forward(payload)
                    self._write_log(sensor_id, sequence_id, source[0], source[1],
                                    len(payload), ok, status, detail)
                    self._count("success" if ok else "failed")
                    self._count("completed")
                    if not ok:
                        print(f"Forward failed: sensor={sensor_id}, seq={sequence_id}: {detail}",
                              file=sys.stderr, flush=True)
                finally:
                    self.pending.task_done()
        finally:
            connection = getattr(self.local, "connection", None)
            if connection is not None:
                connection.close()

    def run(self) -> None:
        if self.args.log:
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

        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        udp_socket.bind((self.args.udp_host, self.args.udp_port))
        udp_socket.settimeout(0.1)
        actual_rcvbuf = udp_socket.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
        workers = [threading.Thread(target=self._worker, name=f'http-worker-{i}', daemon=True)
                   for i in range(self.args.workers)]
        for worker in workers:
            worker.start()
        if self.args.ready_file:
            ready_path = os.path.abspath(self.args.ready_file)
            os.makedirs(os.path.dirname(ready_path), exist_ok=True)
            with open(ready_path, "w", encoding="utf-8") as ready:
                ready.write("ready\n")

        print(
            f"UDP adapter listening on {self.args.udp_host}:{self.args.udp_port}; "
            f"forwarding to {self.args.scheme}://{self.args.server_host}:{self.args.server_port}"
            f"{self.args.path} using {self.args.mode}"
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
                        f"Invalid sensor packet size: expected "
                        f"{SENSOR_PACKET_SIZE}, got {len(payload)}"
                    )
                    print(f"Invalid UDP datagram from {source}: {detail}", file=sys.stderr)
                    self._write_log("", "", source[0], source[1], len(payload), False, None, detail)
                    continue

                try:
                    sensor_id, sequence_id, _measurement = SENSOR_RECORD.unpack(payload)
                except struct.error as exc:
                    self._count("invalid")
                    print(f"Invalid UDP datagram from {source}: {exc}", file=sys.stderr)
                    self._write_log("", "", source[0], source[1], len(payload), False, None, str(exc))
                    continue

                try:
                    self.pending.put_nowait((payload, source, sensor_id, sequence_id))
                    self._count("enqueued")
                except queue.Full:
                    self._count("queue_full")
                    self._write_log(sensor_id, sequence_id, source[0], source[1],
                                    len(payload), False, None, "queue_full")
        finally:
            self.stop_event.set()
            udp_socket.close()
            # Stop starting queued requests at cutoff. Allow in-flight requests
            # to finish for diagnostic logging; receiver timestamps determine
            # whether a message belongs to the measurement window.
            for worker in workers:
                worker.join()
            summary = dict(self.stats)
            summary.update(workers=self.args.workers, queue_size=self.args.queue_size,
                           udp_rcvbuf_bytes=actual_rcvbuf,
                           abandoned_at_cutoff=self.stats["enqueued"] - self.stats["started"])
            if self.log_file is not None:
                self.log_file.close()
            if self.args.log:
                summary_path = os.path.join(os.path.dirname(os.path.abspath(self.args.log)),
                                            "adapter-summary.json")
                with open(summary_path, "w", encoding="utf-8") as handle:
                    json.dump(summary, handle, indent=2)

    def stop(self, *_: object) -> None:
        self.stop_event.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="UDP-to-HTTP IoT gateway adapter")
    parser.add_argument("--udp-host", default="0.0.0.0", help="UDP bind address")
    parser.add_argument("--udp-port", type=int, default=5000, help="UDP listen port")
    parser.add_argument("--server-host", default="10.0.3.2", help="HTTP server IP/host")
    parser.add_argument("--server-port", type=int, default=8080, help="HTTP/HTTPS server port")
    parser.add_argument("--scheme", choices=("http", "https"), default="http",
                        help="Use plain HTTP or verified HTTPS/TLS")
    parser.add_argument("--ca-cert", default="",
                        help="CA certificate PEM required when --scheme https")
    parser.add_argument("--path", default="/telemetry", help="HTTP POST path")
    parser.add_argument(
        "--mode", choices=("keep-alive", "new"), default="keep-alive",
        help="Reuse HTTP connection or open a new one per UDP packet",
    )
    parser.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds")
    parser.add_argument("--workers", type=int, default=8,
                        help="Fixed HTTP worker count; one connection per worker in keep-alive mode")
    parser.add_argument("--queue-size", type=int, default=4096,
                        help="Maximum pending sensor datagrams before explicit queue_full drops")
    parser.add_argument("--log", default="", help="Optional adapter CSV log path")
    parser.add_argument("--ready-file", default="", help="Optional file touched after UDP bind is ready")
    args = parser.parse_args()

    for name in ("udp_port", "server_port"):
        if not 1 <= getattr(args, name) <= 65535:
            parser.error(f"--{name.replace('_', '-')} must be between 1 and 65535")
    if not 1 <= args.workers <= 64 or args.queue_size < 1:
        parser.error("--workers must be 1..64 and --queue-size positive")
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


