from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any


def load_topology_class(topo_file: Path):
    if not topo_file.is_file():
        raise FileNotFoundError(f"Topology file not found: {topo_file}")
    spec = importlib.util.spec_from_file_location("group_topology", topo_file)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load topology module: {topo_file}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if not hasattr(module, "IoTWanTopo"):
        raise AttributeError("topo.py must define class IoTWanTopo")
    return module.IoTWanTopo


def wait_for_tcp(
    node: Any,
    port: int,
    timeout: float = 10.0,
    tls_ca_cert: Path | None = None,
) -> None:
    
    deadline = time.monotonic() + timeout
    last_output = ""
    while time.monotonic() < deadline:
        if tls_ca_cert is None:
            marker_code = (
                "import socket; s=socket.socket(); s.settimeout(0.4); "
                f"r=s.connect_ex(('127.0.0.1',{port})); s.close(); "
                "print('READY' if r == 0 else 'WAIT')"
            )
        else:
            # Complete a real TLS handshake and verify the certificate. The
            # supplied certificate includes 127.0.0.1 in its subjectAltName.
            ca_literal = repr(str(tls_ca_cert))
            marker_code = (
                "import http.client,ssl; "
                f"ctx=ssl.create_default_context(cafile={ca_literal}); "
                "ctx.verify_flags &= ~getattr(ssl,'VERIFY_X509_STRICT',0); "
                "ctx.verify_mode=ssl.CERT_REQUIRED; ctx.check_hostname=True; "
                f"c=http.client.HTTPSConnection('127.0.0.1',{port},context=ctx,timeout=0.8); "
                "c.request('GET','/health'); r=c.getresponse(); r.read(); "
                "print('READY' if r.status == 200 else 'WAIT'); c.close()"
            )
        output = node.cmd(f"python3 -c {shlex.quote(marker_code)}")
        last_output = output.strip()
        if "READY" in output:
            return
        time.sleep(0.2)
    service = "HTTPS" if tls_ca_cert is not None else "HTTP"
    detail = f"; last readiness probe: {last_output[-500:]}" if last_output else ""
    raise TimeoutError(
        f"{service} server did not become ready on port {port} within {timeout}s{detail}"
    )


def run_tc(node: Any, tc_args: list[str], check: bool = True,
            quiet_err: bool = False) -> None:
    
    stdout, stderr, return_code = node.pexec("tc", *tc_args)
    if return_code != 0 and check:
        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")
        detail = "" if quiet_err else f": {str(stderr).strip()}"
        raise RuntimeError(f"tc {' '.join(tc_args)} failed on {node.name}{detail}")


def clear_iface(node: Any, iface: str) -> None:
    
    run_tc(node, ["qdisc", "del", "dev", iface, "root"],
           check=False, quiet_err=True)


def apply_iface(node: Any, iface: str, delay_ms: float,
                loss_pct: float, rate: str | None) -> None:
    
    clear_iface(node, iface)

    netem_cmd = ["netem", "delay", f"{delay_ms:g}ms"]
    if loss_pct > 0:
        netem_cmd.extend(["loss", f"{loss_pct:g}%"])

    if rate:
        burst = "4kbit" if rate.lower().startswith("64k") else "32kbit"
        latency = "1000ms" if rate.lower().startswith("64k") else "400ms"
        run_tc(node, ["qdisc", "add", "dev", iface, "root", "handle", "1:",
                      "tbf", "rate", rate, "burst", burst, "latency", latency])
        run_tc(node, ["qdisc", "add", "dev", iface, "parent", "1:1",
                      "handle", "10:", *netem_cmd])
    else:
        run_tc(node, ["qdisc", "add", "dev", iface, "root", "handle", "10:",
                      *netem_cmd])


def configure_wan(gateway: Any, router: Any, scenario: str,
                  rtt_ms: float, loss_pct: float, rate: str | None) -> None:
    
    if scenario == "K1":
        # Match Group 11 MQTT/CoAP K1: 20ms target RTT, 10Mbps, 0% loss.
        # The original HTTP script cleared the qdisc entirely, unfairly giving
        # HTTP a near-zero-delay/unlimited-bandwidth K1 baseline.
        rtt_ms, loss_pct, rate = 20.0, 0.0, "10mbit"

    # apply_iface() first removes any previous root qdisc on each interface.
    delay_one_way = rtt_ms / 2.0
    apply_iface(gateway, "hg-eth1", delay_one_way, loss_pct, rate)
    apply_iface(router, "r1-eth0", delay_one_way, loss_pct, rate)
    print(
        f"WAN: hg-eth1 <-> r1-eth0 | RTT={rtt_ms:g}ms "
        f"({delay_one_way:g}ms each way) | loss={loss_pct:g}% | "
        f"rate={rate or 'unlimited'}"
    )


def stop_process(proc: Any | None, name: str, timeout: float = 5.0) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"WARNING: force-killing {name}", file=sys.stderr)
        proc.kill()
        proc.wait(timeout=2)
    except Exception as exc:  # cleanup should continue for remaining processes
        print(f"WARNING: could not stop {name}: {exc}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    project_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Run one HTTP/HTTPS experiment on Mininet")
    parser.add_argument("--topo-file", type=Path, default=project_dir.parent / "topology" / "topo.py")
    parser.add_argument("--sensor-script", type=Path, default=project_dir.parent / "sensor.py")
    parser.add_argument("--server-script", type=Path, default=project_dir / "http_server.py")
    parser.add_argument("--adapter-script", type=Path, default=project_dir / "http_adapter.py")
    parser.add_argument("--scenario", choices=("K1", "K2", "K3"), default="K1",
                        help="K1: good network; K2: packet-loss experiment")
    parser.add_argument("--loss", type=float, default=None,
                        help="K2 loss percentage; choose one of 0, 5, 10, 20")
    parser.add_argument("--rtt", type=float, default=None,
                        help="WAN round-trip delay in ms; each direction gets RTT/2")
    parser.add_argument("--rate", type=str, default=None,
                        help="Optional WAN rate limit, e.g. 10mbit or 64kbit")
    parser.add_argument("--n-sensors", type=int, default=20)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--udp-port", type=int, default=5000)
    parser.add_argument("--http-port", type=int, default=8080,
                        help="Server TCP port for HTTP or HTTPS")
    parser.add_argument("--scheme", choices=("http", "https"), default="http",
                        help="Use plain HTTP or HTTPS with certificate verification")
    parser.add_argument("--server-cert", type=Path,
                        default=project_dir / "certs" / "server.crt",
                        help="Server certificate PEM (HTTPS only)")
    parser.add_argument("--server-key", type=Path,
                        default=project_dir / "certs" / "server.key",
                        help="Server private key PEM (HTTPS only; do not commit publicly)")
    parser.add_argument("--ca-cert", type=Path,
                        default=project_dir / "certs" / "ca.crt",
                        help="CA certificate PEM used by the HTTPS adapter")
    parser.add_argument("--mode", choices=("keep-alive", "new"), default="keep-alive")
    parser.add_argument("--jitter", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--queue-size", type=int, default=4096)
    parser.add_argument("--drain-seconds", type=float, default=2.0,
                        help="Fixed receive grace period after sensors exit (same nominal grace as MQTT)")
    parser.add_argument("--capture-interface", default="r1-eth0")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Output directory; default results/<scenario>/<run-label>")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if os.name != "posix":
        raise SystemExit("Run run_one.py inside the Ubuntu/Linux VM, not Windows PowerShell.")
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        raise SystemExit("Run with sudo: sudo python3 run_one.py ...")
    if not 10 <= args.n_sensors <= 100:
        raise SystemExit("--n-sensors must be between 10 and 100 for the supplied topology")
    if args.interval <= 0 or args.duration <= 0:
        raise SystemExit("--interval and --duration must be positive for this experiment")
    ratio = args.duration / args.interval
    if abs(ratio - round(ratio)) > 1e-9:
        raise SystemExit("--duration must be an integer multiple of --interval")
    if not 1 <= args.udp_port <= 65535 or not 1 <= args.http_port <= 65535:
        raise SystemExit("UDP and HTTP/HTTPS ports must be between 1 and 65535")
    if args.rtt is not None and args.rtt < 0:
        raise SystemExit("--rtt must be >= 0")

    if args.scenario == "K3":
        if args.loss not in (None, 0, 0.0) or args.rtt not in (20, 100, 300) or args.rate not in (None, "10mbit"):
            raise SystemExit("K3 requires RTT 20/100/300 ms, zero loss, 10mbit")
        args.loss, args.rate = 0.0, "10mbit"
    if args.scenario in ("K2", "K3"):
        if args.loss is None:
            raise SystemExit("K2 requires --loss 0, 5, 10, or 20")
        if not any(abs(args.loss - allowed) < 1e-9 for allowed in (0, 5, 10, 20)):
            raise SystemExit("For K2, --loss must be one of: 0, 5, 10, 20")
        loss_pct = float(args.loss)
        if args.rtt is None:
            args.rtt = 100.0
        if args.rate is None:
            args.rate = "10mbit"
    else:
        if args.loss not in (None, 0, 0.0):
            raise SystemExit("K1 is the good-network baseline; do not set non-zero --loss")
        if args.rtt is not None or args.rate:
            raise SystemExit("K1 baseline does not accept --rtt or --rate")
        loss_pct = 0.0

    if not 1 <= args.workers <= 64 or args.queue_size < 1 or args.drain_seconds < 0:
        raise SystemExit("Invalid worker, queue or drain configuration")

    server_cert = args.server_cert.resolve()
    server_key = args.server_key.resolve()
    ca_cert = args.ca_cert.resolve()
    if args.scheme == "https":
        for cert_path, label in (
            (server_cert, "server certificate"),
            (server_key, "server private key"),
            (ca_cert, "CA certificate"),
        ):
            if not cert_path.is_file():
                raise SystemExit(f"HTTPS {label} not found: {cert_path}")

    topo_file = args.topo_file.resolve()
    sensor_script = args.sensor_script.resolve()
    server_script = args.server_script.resolve()
    adapter_script = args.adapter_script.resolve()
    for required in (topo_file, sensor_script, server_script, adapter_script):
        if not required.is_file():
            raise SystemExit(f"Required file not found: {required}")

    if args.output_dir is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if args.scenario in ("K2", "K3"):
            run_label = f"rtt_{args.rtt:g}ms_loss_{loss_pct:g}pct_{args.scheme}_{args.mode}_{stamp}"
        else:
            run_label = f"{args.scheme}_{args.mode}_{stamp}"
        output_dir = Path("results") / args.scenario / run_label
    else:
        output_dir = args.output_dir
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Mininet is available on the Ubuntu host, not ordinary Windows PowerShell.
    try:
        from mininet.net import Mininet
    except ImportError as exc:
        raise SystemExit(
            "Mininet is not installed in this Python environment. Run this script "
            "inside the Ubuntu VM with Mininet installed."
        ) from exc

    # Ensure local imports from the selected topology directory work.
    sys.path.insert(0, str(topo_file.parent))
    Topology = load_topology_class(topo_file)

    net = None
    server_proc = adapter_proc = capture_proc = None
    server_log = adapter_log = capture_log = None
    sensor_processes: list[tuple[Any, Any]] = []
    run_error: BaseException | None = None

    try:
        from mininet.log import setLogLevel
        setLogLevel("warning")

        print(f"Starting topology with {args.n_sensors} sensors...")
        topo = Topology(n_sensors=args.n_sensors)
        net = Mininet(topo=topo, controller=None, autoSetMacs=True)
        net.start()

        gateway = net.get("hg")
        router = net.get("r1")
        server_node = net.get("server")

        # These are the same static routes configured in the supplied topo.py.
        gateway.cmd("ip route replace 10.0.3.0/24 via 10.0.2.2")
        router.cmd("ip route replace 10.0.1.0/24 via 10.0.2.1")

        # Configure the WAN before starting services and sending sensor traffic.
        configure_wan(gateway, router, args.scenario, args.rtt, loss_pct, args.rate)

        # Capture the *actually applied* WAN qdiscs for reproducibility.
        # Metadata alone records targets rather than the running kernel config.
        (output_dir / "qdisc_hg_start.txt").write_text(
            gateway.cmd("tc -s qdisc show dev hg-eth1"), encoding="utf-8"
        )
        (output_dir / "qdisc_r1_start.txt").write_text(
            router.cmd("tc -s qdisc show dev r1-eth0"), encoding="utf-8"
        )

        metadata = {
            "scenario": args.scenario,
            "protocol": "HTTP/1.1",
            "scheme": args.scheme,
            "tls_enabled": args.scheme == "https",
            "http_mode": args.mode,
            "n_sensors": args.n_sensors,
            "duration_seconds": args.duration,
            "interval_seconds": args.interval,
            "expected_messages_per_sensor": round(args.duration / args.interval),
            "udp_gateway": "10.0.1.1",
            "udp_port": args.udp_port,
            "http_server": "10.0.3.2",
            "http_port": args.http_port,
            "server_certificate": server_cert.name if args.scheme == "https" else "",
            "ca_certificate": ca_cert.name if args.scheme == "https" else "",
            "jitter": args.jitter,
            "http_workers": args.workers,
            "http_queue_size": args.queue_size,
            "receive_grace_seconds": args.drain_seconds,
            "adapter_variant": "bounded_parallel_v3",
            "capture_interface": args.capture_interface,
            "wan": {
                "interfaces": {"gateway": "hg-eth1", "router": "r1-eth0"},
                "rtt_ms": args.rtt if args.scenario in ("K2", "K3") else 20.0,
                "delay_one_way_ms": args.rtt / 2.0 if args.scenario in ("K2", "K3") else 10.0,
                "loss_percent_each_direction": loss_pct,
                "rate_limit": args.rate if args.scenario in ("K2", "K3") else "10mbit",
                "qdisc_applied": True,
            },
        }
        (output_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        server_log = open(output_dir / "server.log", "w", encoding="utf-8")
        server_cmd = [
            sys.executable, str(server_script),
            "--host", "0.0.0.0",
            "--port", str(args.http_port),
            "--log", str(output_dir / "receive.csv"),
        ]
        if args.scheme == "https":
            server_cmd.extend([
                "--tls",
                "--certfile", str(server_cert),
                "--keyfile", str(server_key),
            ])
        server_proc = server_node.popen(
            server_cmd,
            stdout=server_log,
            stderr=subprocess.STDOUT,
        )
        wait_for_tcp(
            server_node,
            args.http_port,
            tls_ca_cert=ca_cert if args.scheme == "https" else None,
        )
        if server_proc.poll() is not None:
            raise RuntimeError("HTTP server exited during startup; inspect server.log")

        # Capture the gateway-to-router WAN side. This records forwarded HTTP/TCP.
        capture_log = open(output_dir / "tcpdump.log", "w", encoding="utf-8")
        capture_proc = router.popen(
            ["tcpdump", "-U", "-i", args.capture_interface, "-s", "0", "-w",
             str(output_dir / "capture.pcap"), f"tcp port {args.http_port}"],
            stdout=subprocess.DEVNULL,
            stderr=capture_log,
        )
        time.sleep(0.5)
        if capture_proc.poll() is not None:
            raise RuntimeError("tcpdump exited; check tcpdump installation and interface name")

        adapter_log = open(output_dir / "adapter-process.log", "w", encoding="utf-8")
        ready_file = output_dir / "adapter.ready"
        adapter_cmd = [
            sys.executable, str(adapter_script),
            "--udp-host", "0.0.0.0", "--udp-port", str(args.udp_port),
            "--server-host", "10.0.3.2", "--server-port", str(args.http_port),
            "--scheme", args.scheme,
            "--mode", args.mode,
            "--workers", str(args.workers),
            "--queue-size", str(args.queue_size),
            "--log", str(output_dir / "adapter.csv"),
            "--ready-file", str(ready_file),
        ]
        if args.scheme == "https":
            adapter_cmd.extend(["--ca-cert", str(ca_cert)])
        adapter_proc = gateway.popen(
            adapter_cmd,
            stdout=adapter_log,
            stderr=subprocess.STDOUT,
        )
        ready_deadline = time.monotonic() + 10.0
        while time.monotonic() < ready_deadline and not ready_file.exists():
            if adapter_proc.poll() is not None:
                raise RuntimeError("HTTP adapter exited during startup; inspect adapter-process.log")
            time.sleep(0.1)
        if not ready_file.exists():
            raise TimeoutError("HTTP adapter did not bind its UDP port within 10 seconds")

        expected_per_sensor = round(args.duration / args.interval)
        print(f"Starting {args.n_sensors} sensor processes...")
        for sensor_id in range(1, args.n_sensors + 1):
            sensor_node = net.get(f"h{sensor_id}")
            sensor_err = open(output_dir / f"sensor_h{sensor_id}.err", "w", encoding="utf-8")
            cmd = [
                sys.executable, str(sensor_script),
                "--id", str(sensor_id),
                "--gateway", "10.0.1.1",
                "--port", str(args.udp_port),
                "--interval", str(args.interval),
                "--duration", str(args.duration),
                "--log-dir", str(output_dir),
            ]
            if args.jitter:
                cmd.append("--jitter")
            proc = sensor_node.popen(cmd, stdout=subprocess.DEVNULL, stderr=sensor_err)
            sensor_processes.append((proc, sensor_err))

        deadline = time.monotonic() + args.duration + 30.0
        for index, (proc, _err) in enumerate(sensor_processes, start=1):
            remaining = max(1.0, deadline - time.monotonic())
            try:
                return_code = proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired as exc:
                raise TimeoutError(f"Sensor process h{index} did not finish before timeout") from exc
            if return_code != 0:
                raise RuntimeError(
                    f"Sensor process h{index} exited with code {return_code}; "
                    f"inspect sensor_h{index}.err"
                )

        # Fixed, recorded receive window; do not extend it for slow configurations.
        metadata["sensors_finished_epoch_ns"] = time.time_ns()
        time.sleep(args.drain_seconds)
        metadata["measurement_cutoff_epoch_ns"] = time.time_ns()
        (output_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        # Stop accepting new work; retain post-cutoff arrivals in raw CSV for audit.
        stop_process(adapter_proc, "HTTP adapter", timeout=90.0)
        if not (output_dir / "adapter-summary.json").is_file():
            raise RuntimeError("HTTP adapter did not write final diagnostics")
        (output_dir / "qdisc_hg_end.txt").write_text(
            gateway.cmd("tc -s qdisc show dev hg-eth1"), encoding="utf-8")
        (output_dir / "qdisc_r1_end.txt").write_text(
            router.cmd("tc -s qdisc show dev r1-eth0"), encoding="utf-8")

        # Summarize how many datagrams the adapter actually received/handled.
        adapter_rows = 0
        adapter_csv = output_dir / "adapter.csv"
        if adapter_csv.exists():
            with adapter_csv.open("r", newline="", encoding="utf-8") as file:
                adapter_rows = max(0, sum(1 for _ in csv.reader(file)) - 1)

        print("Experiment finished.")
        print(f"Output directory: {output_dir}")
        print(f"Expected sensor sends: {args.n_sensors * expected_per_sensor}")
        print(f"UDP datagrams logged by adapter: {adapter_rows}")

    except BaseException as exc:
        run_error = exc
    finally:
        # Stop application processes first, then capture, then the Mininet network.
        stop_process(adapter_proc, "HTTP adapter")
        stop_process(server_proc, "HTTP server")
        stop_process(capture_proc, "tcpdump")
        for index, (proc, err_file) in enumerate(sensor_processes, start=1):
            stop_process(proc, f"sensor h{index}")
            try:
                err_file.close()
            except Exception:
                pass
        for file_obj in (server_log, adapter_log, capture_log):
            if file_obj is not None:
                try:
                    file_obj.close()
                except Exception:
                    pass
        if net is not None:
            # Always remove WAN qdiscs, including after an exception, so the next
            # experiment starts from a clean network configuration.
            try:
                clear_iface(net.get("hg"), "hg-eth1")
                clear_iface(net.get("r1"), "r1-eth0")
            except Exception as exc:
                print(f"WARNING: WAN qdisc cleanup failed: {exc}", file=sys.stderr)
            try:
                net.stop()
            except Exception as exc:
                print(f"WARNING: Mininet cleanup failed: {exc}", file=sys.stderr)

    if run_error is not None:
        raise run_error
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


