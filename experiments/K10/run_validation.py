#!/usr/bin/env python3
"""K10 validation suite (derived from audited K5/K8 runner).

K5: fixed CoAP NON, batch sizes 1,5,20, max wait 1s.
K8: MQTT QoS0/1, CoAP NON/CON, HTTP keep-alive/new.
The WAN interruption is a temporary 100% loss on the TWO Mininet WAN
interfaces only. It is not a forced TCP teardown or a physical unplug.
No synthetic result rows are generated.
"""
import argparse
import csv
import json
import os
import re
import shutil
import signal
import statistics
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SERVER = "10.0.3.2"
N = 20
DURATION = 60
GRACE = 10
CONFIG = None
# Predeclared development and held-out network conditions; no dynamic changes.
CASES = {
    "A": dict(split="development", rtt_ms=20, loss_pct=0, rate="64kbit", rate_mbps=0.064, sensors=20),
    "B": dict(split="development", rtt_ms=20, loss_pct=0, rate="10mbit", rate_mbps=10, sensors=100),
    "C": dict(split="heldout", rtt_ms=20, loss_pct=0, rate="64kbit", rate_mbps=0.064, sensors=100),
    "D": dict(split="heldout", rtt_ms=150, loss_pct=3, rate="1mbit", rate_mbps=1, sensors=40),
}
MODES = (("mqtt","0"),("coap","con"),("http","keep-alive"))

def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def stop(p, sig=signal.SIGTERM, timeout=35):
    if p is None or p.poll() is not None:
        return
    p.send_signal(sig)
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=5)
        raise RuntimeError("Process did not shut down gracefully")

def wait_for(p, pred, label):
    until = time.monotonic() + 15
    while time.monotonic() < until:
        if p.poll() is not None:
            raise RuntimeError(label + " exited during startup")
        if pred():
            return
        time.sleep(.1)
    raise RuntimeError("Not ready: " + label)

def has_text(path, text):
    return path.exists() and text in path.read_text(errors="replace")

def pcap_totals(path):
    """Classic Ethernet PCAP, complete frames, original wire-capture lengths.
    Counts both captured directions, no pcap file headers. Not payload goodput."""
    formats = {b"\xd4\xc3\xb2\xa1": "<", b"\xa1\xb2\xc3\xd4": ">",
               b"\x4d\x3c\xb2\xa1": "<", b"\xa1\xb2\x3c\x4d": ">"}
    count = total = 0
    with path.open("rb") as f:
        h = f.read(24)
        if len(h) != 24 or h[:4] not in formats:
            raise ValueError("Invalid classic PCAP header")
        endian = formats[h[:4]]
        if struct.unpack(endian + "I", h[20:24])[0] & 0xffff != 1:
            raise ValueError("Expected Ethernet capture")
        while True:
            h = f.read(16)
            if not h:
                break
            if len(h) != 16:
                raise ValueError("Incomplete PCAP packet header")
            _, _, incl, orig = struct.unpack(endian + "IIII", h)
            if not 0 < incl <= orig or incl > 16_777_216 or len(f.read(incl)) != incl:
                raise ValueError("Invalid/truncated PCAP record")
            count += 1
            total += orig
    if not count:
        raise ValueError("Empty PCAP")
    return count, total

def audit(folder, meta):
    sent = {}
    for f in sorted((folder / "sensors").glob("sensor_h*.csv")):
        for r in rows(f):
            key = int(r["sensor_id"]), int(r["seq"])
            if key in sent:
                raise ValueError("Duplicate sent record")
            sent[key] = int(r["send_epoch_ns"])
    if len(list((folder / "sensors").glob("sensor_h*.csv"))) != N or len(sent) != N * DURATION:
        raise ValueError("Incomplete sensor logs")
    coap = meta["protocol"] == "coap"
    received = {}
    duplicates = late = 0
    for r in rows(folder / "receive.csv"):
        if coap:
            key = int(r["sid"]), int(r["seq"])
            ts = int(Decimal(r["recv_ts"]) * 10**9)
        else:
            key = int(r["sensor_id"]), int(r["seq"])
            ts = int(r["recv_epoch_ns"])
        if key not in sent or ts < sent[key]:
            raise ValueError("Unexpected key or negative latency: " + str(key))
        if ts > meta["cutoff_ns"]:
            late += 1
            continue
        if key in received:
            duplicates += 1
        received[key] = min(ts, received.get(key, ts))
    if not received and meta["scenario"] != "K10":
        raise ValueError("No received sample within observation window")
    delays = sorted((ts - sent[key])/1e6 for key, ts in received.items())
    count, wire = pcap_totals(folder / "wan.pcap")
    capture_log = (folder / "capture.log").read_text(errors="replace")
    dropped = re.search(r"(\d+) packets? dropped by kernel", capture_log)
    if dropped is None or int(dropped.group(1)) != 0:
        raise ValueError("Capture drop count missing or nonzero; inspect capture.log")
    result = dict(scenario=meta["scenario"], protocol=meta["protocol"], mode=meta["mode"],
                  batch_k=meta["batch_k"], sent=len(sent), received_by_cutoff=len(received),
                  delivery_pct=100*len(received)/len(sent),
                  delay_mean_ms=statistics.mean(delays) if delays else None,
                  delay_p95_ms=delays[(95*len(delays)+99)//100-1] if delays else None,
                  duplicates_by_cutoff=duplicates, raw_rows_after_cutoff=late,
                  pcap_frames=count, pcap_frame_bytes=wire)
    if meta["scenario"] == "K10":
        hit = sum(key in received and received[key] - t <= 2_000_000_000 for key, t in sent.items())
        bounded = sum(min((received[key]-t)/1e6, 2000) if key in received else 2000 for key,t in sent.items()) / len(sent)
        result.update(group=meta["group"], split=meta["split"], rtt_ms=meta["rtt_target_ms"],
                      loss_pct=meta["loss_percent_each_direction"], rate_mbps=meta["rate_mbps"],
                      sensors=meta["n_sensors"], payload_bytes=10, blackout_s=0,
                      deadline2_pct=100*hit/len(sent), bounded_delay_ms=bounded,
                      observed_pcap_bytes_per_sent=wire/len(sent))
    elif meta["scenario"] == "K5":
        adapter = rows(folder / "adapter.csv")
        waits = [(float(r["t_tx"])-float(r["t_in"]))*1000 for r in adapter
                 if r.get("t_tx") and r.get("t_in")]
        if not waits or min(waits) < -0.01:
            raise ValueError("Missing or invalid batching timestamps")
        sizes = {}
        mids = set()
        keys = set()
        for r in adapter:
            key = int(r["sid"]), int(r["seq"])
            if key in keys or key not in sent:
                raise ValueError("Invalid adapter sample key")
            keys.add(key)
            mid = r["mid"]
            if mid not in mids:
                mids.add(mid)
                size = int(r["batch_n"])
                sizes[size] = sizes.get(size, 0) + 1
        if len(keys) != len(sent) or sum(k*v for k,v in sizes.items()) != len(sent):
            raise ValueError("Incomplete batching evidence")
        result.update(batch_messages=len(mids),
                      actual_mean_batch_size=len(keys)/len(mids),
                      actual_batch_size_counts=sizes,
                      gateway_wait_mean_ms=statistics.mean(waits),
                      capture_frames_minus_batch_messages=count-len(mids),
                      wire_bytes_per_sent_sample=wire/len(sent),
                      wire_bytes_per_received_sample=wire/len(received))
    else:
        start, restore_start, restored = (meta[k] for k in
            ("blackout_applied_ns","restore_start_ns","restored_ns"))
        outage = [k for k,t in sent.items() if start <= t < restore_start]
        pre = [k for k,t in sent.items() if t < meta["blackout_start_ns"]]
        post = [k for k,t in sent.items() if t >= restored]
        if not outage or not pre or not post:
            raise ValueError("Missing sample cohort for at least one K8 phase")
        any_arrival = [t for t in received.values() if t >= restored]
        fresh = [received[k] for k in post if k in received]
        result.update(
            pre_sent=len(pre), pre_received_by_cutoff=sum(k in received for k in pre),
            outage_sent=len(outage), outage_received_by_cutoff=sum(k in received for k in outage),
            outage_not_received_by_cutoff=sum(k not in received for k in outage),
            post_sent=len(post), post_received_by_cutoff=sum(k in received for k in post),
            recovery_any_ms=(min(any_arrival)-restored)/1e6 if any_arrival else None,
            recovery_fresh_ms=(min(fresh)-restored)/1e6 if fresh else None,
            fresh_recovery_censored=not fresh,
            observation_after_restore_ms=(meta["cutoff_ns"]-restored)/1e6)
    return result

def experiment(folder, scenario, proto, mode, k):
    from mininet.net import Mininet
    from mininet.log import setLogLevel
    from topology.topo import IoTWanTopo
    import sensor
    setLogLevel("warning")
    folder.mkdir(parents=True)
    procs, handles, sensors = [], [], []
    net = None
    success = False
    meta = dict(scenario=scenario, protocol=proto, mode=mode, batch_k=k,
                n_sensors=N, duration_s=DURATION, interval_s=1, jitter=True,
                rtt_target_ms=CONFIG["rtt_ms"], rate_each_direction=CONFIG["rate"],
                loss_percent_each_direction=CONFIG["loss_pct"], rate_mbps=CONFIG["rate_mbps"],
                group=CONFIG["group"], split=CONFIG["split"], capture_interface="r1-eth0",
                max_batch_wait_s=1 if scenario=="K5" else None,
                receive_grace_s=GRACE,
                interruption_model="100% loss on isolated WAN both directions" if scenario=="K8" else None)
    write_json(folder/"metadata.json",meta)
    def launch(node, argv, name):
        h = (folder/name).open("w",encoding="utf-8")
        handles.append(h)
        p = node.popen([str(v) for v in argv],stdout=h,stderr=subprocess.STDOUT)
        procs.append(p)
        return p
    def py(node, script, args, name):
        return launch(node,[sys.executable,"-u",ROOT/script,*args],name)
    def wan(loss, label):
        # hg/r1 are nodes from this run's private network namespaces.
        delay = CONFIG["rtt_ms"] // 2
        rate = CONFIG["rate"]
        for node, iface in ((hg,"hg-eth1"),(r1,"r1-eth0")):
            result=node.cmd(f"tc qdisc replace dev {iface} root netem delay {delay}ms loss {loss}% rate {rate}; echo EXIT:$?")
            if "EXIT:0" not in result:
                raise RuntimeError(f"qdisc failed {iface}: {result}")
            snap=node.cmd(f"tc -s qdisc show dev {iface}")
            (folder/f"qdisc_{label}_{iface}.txt").write_text(snap)
            if "netem" not in snap or f"{delay}ms" not in snap or rate.lower() not in snap.lower():
                raise RuntimeError(f"unexpected qdisc on {iface}: {snap}")
            if loss == 100 and "loss 100%" not in snap:
                raise RuntimeError(f"blackout not verified on {iface}: {snap}")
            if loss and not re.search(rf"loss\s+{loss}(?:\.0+)?%", snap):
                raise RuntimeError(f"loss target not verified on {iface}: {snap}")
            if loss == 0 and re.search(r"loss\s+[1-9]", snap):
                raise RuntimeError(f"unexpected loss on {iface}: {snap}")
    try:
        net=Mininet(topo=IoTWanTopo(n_sensors=N),controller=None,autoSetMacs=True)
        net.start()
        hg,r1,srv=(net.get(n) for n in ("hg","r1","server"))
        hg.cmd("ip route replace 10.0.3.0/24 via 10.0.2.2")
        r1.cmd("ip route replace 10.0.1.0/24 via 10.0.2.1")
        wan(CONFIG["loss_pct"],"baseline")
        ping=hg.cmd(f"ping -c 2 -W 2 {SERVER}")
        (folder/"routing.txt").write_text(ping)
        if "packets transmitted" not in ping or "100% packet loss" in ping:
            raise RuntimeError("Routing check failed")
        recv=str(folder/"receive.csv")
        adapter=str(folder/"adapter.csv")
        broker=None
        if proto=="mqtt":
            broker=launch(srv,["mosquitto","-c",ROOT/"mqtt/mosq.conf","-v"],"broker.log")
            wait_for(broker,lambda: has_text(folder/"broker.log","mosquitto version") and
                     has_text(folder/"broker.log","running"),"broker")
            server=py(srv,"mqtt/srv_mqtt.py",["--broker","127.0.0.1","--out",recv],"server.log")
            wait_for(server,lambda:has_text(folder/"server.log","Ready; writing"),"MQTT subscriber")
            gw=py(hg,"mqtt/gw_mqtt.py",["--server",SERVER,"--qos",mode],"gateway.log")
            wait_for(gw,lambda:has_text(folder/"gateway.log","Receiving sensor UDP"),"MQTT gateway")
            filt=["tcp","port","1883"]
        elif proto=="coap":
            server=py(srv,"coap/coap_server.py",["--port","5683","--log",recv],"server.log")
            wait_for(server,lambda:has_text(folder/"server.log","udp://"),"CoAP server")
            gw=py(hg,"coap/coap_adapter.py",["--listen","0.0.0.0:5000","--server",SERVER+":5683",
                        "--policy",mode,"--k",str(k),"--max-wait","1","--duration","0",
                        "--drain","10","--log",adapter],"gateway.log")
            wait_for(gw,lambda:has_text(folder/"gateway.log","[adapter] policy="),"CoAP gateway")
            filt=["udp","port","5683"]
        else:
            server=py(srv,"http/http_server.py",["--host","0.0.0.0","--port","8080","--log",recv],"server.log")
            wait_for(server,lambda:has_text(folder/"server.log","server listening"),"HTTP server")
            ready=folder/"adapter.ready"
            gw=py(hg,"http/http_adapter.py",["--udp-host","0.0.0.0","--udp-port","5000",
                   "--server-host",SERVER,"--server-port","8080","--mode",mode,"--scheme","http",
                   "--workers","8","--queue-size","4096","--shutdown-grace","0",
                   "--log",adapter,"--ready-file",str(ready)],"gateway.log")
            wait_for(gw,ready.exists,"HTTP gateway")
            filt=["tcp","port","8080"]
        cap=launch(r1,["tcpdump","-i","r1-eth0","-U","-s","0","-w",folder/"wan.pcap",*filt],"capture.log")
        wait_for(cap,lambda:has_text(folder/"capture.log","listening on"),"tcpdump")
        sensors=sensor.start_sensors(net,N,gateway="10.0.1.1",port=5000,interval=1,
                      duration=DURATION,log_dir=str(folder/"sensors"),jitter=True)
        meta["all_sensors_launched_ns"]=time.time_ns()
        if scenario=="K8":
            time.sleep(20)
            meta["blackout_start_ns"]=time.time_ns()
            wan(100,"blackout")
            meta["blackout_applied_ns"]=time.time_ns()
            write_json(folder/"metadata.json",meta)
            try:
                time.sleep(10)
            finally:
                meta["restore_start_ns"]=time.time_ns()
                wan(0,"restored")
                meta["restored_ns"]=time.time_ns()
                write_json(folder/"metadata.json",meta)
        deadline=time.monotonic()+DURATION+15
        for p,_ in sensors:
            if p.wait(timeout=max(1,deadline-time.monotonic())) != 0:
                raise RuntimeError("Sensor process failed")
        meta["sensors_finished_ns"]=time.time_ns()
        time.sleep(GRACE)
        meta["cutoff_ns"]=time.time_ns()
        write_json(folder/"metadata.json",meta)
        if gw.poll() is not None or server.poll() is not None or cap.poll() is not None:
            raise RuntimeError("Experiment process exited before cutoff")
        stop(cap,signal.SIGINT)
        stop(gw,timeout=55)
        stop(server,signal.SIGINT)
        if broker is not None:
            stop(broker)
        for node,iface in ((hg,"hg-eth1"),(r1,"r1-eth0")):
            (folder/f"qdisc_end_{iface}.txt").write_text(node.cmd(f"tc -s qdisc show dev {iface}"))
        result=audit(folder,meta)
        write_json(folder/"summary.json",result)
        success=True
        return result
    finally:
        if sensors:
            sensor.stop_sensors(sensors)
        for p in reversed(procs):
            try:
                stop(p,signal.SIGTERM,5)
            except Exception:
                pass
        for h in handles:
            h.close()
        if net is not None:
            net.stop()
        if not success:
            (folder/"FAILED.txt").write_text("Incomplete run; inspect logs. Do not count as official data.\n")

def main():
    global N, CONFIG
    ap=argparse.ArgumentParser(description="K10 independent validation; isolated Mininet only")
    ap.add_argument("--stage", choices=("smoke","official"), required=True)
    ap.add_argument("--case", choices=tuple(CASES), help="Only smoke may select a case")
    ap.add_argument("--out", type=Path, required=True)
    args=ap.parse_args()
    if not hasattr(os,"geteuid") or os.geteuid()!=0:
        ap.error("Run as root inside the Ubuntu Mininet lab")
    if args.stage=="official" and args.case:
        ap.error("Official stage must cover all four conditions")
    for exe in ("tc","tcpdump","ovs-vsctl","mosquitto","ping"):
        if not shutil.which(exe):
            ap.error("Missing executable: "+exe)
    try:
        import mininet
        import paho.mqtt.client
    except ImportError as e:
        ap.error("Missing Python dependency: "+str(e))
    if args.stage=="smoke":
        selected=[args.case or "A"]
        repeats=1
    else:
        selected=list(CASES)
        repeats=2
    root=args.out.resolve()/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    root.mkdir(parents=True)
    write_json(root/"plan.json",dict(stage=args.stage,cases={k:CASES[k] for k in selected},
                                    modes=MODES,repeats=repeats,duration_s=DURATION,grace_s=GRACE))
    results=[]
    for case in selected:
        CONFIG=dict(CASES[case],group="K10_"+case)
        N=CONFIG["sensors"]
        for proto,mode in MODES:
            for repeat in range(1,repeats+1):
                folder=root/f"K10_{case}_{proto}_{mode}_r{repeat:02d}"
                print("START",folder,flush=True)
                try:
                    result=experiment(folder,"K10",proto,mode,1)
                    result.update(repeat=repeat,directory=folder.name,stage=args.stage)
                    results.append(result)
                    keys=list(dict.fromkeys(key for row in results for key in row))
                    with (root/"index.csv").open("w",newline="",encoding="utf-8") as f:
                        w=csv.DictWriter(f,fieldnames=keys)
                        w.writeheader()
                        w.writerows(results)
                    print("OK",folder,flush=True)
                except Exception as e:
                    print("FAILED",folder,repr(e),file=sys.stderr,flush=True)
                    return 1
    print("Done:",root)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
