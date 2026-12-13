#!/usr/bin/env python3
"""K6 MQTT plain/TLS on isolated Group 11 Mininet topology.
Uses Lân's ORIGINAL gw_mqtt_tls.py and srv_mqtt_tls.py from ZIP. No fake measurements.
Run from repo root as root: sudo python3 mqtt/run_k6_mininet.py --cert-dir /path/to/certs --repeats 1
"""
from __future__ import annotations
import argparse
import csv
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "mqtt/ket_qua_k6_loopback_va_k9a_lan.zip"

def command(args, timeout=15):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError("Failed: " + " ".join(map(str,args)) + "\n" + p.stderr)
    return p.stdout

def stop(p, seconds=5):
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=3)

def rows(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))

def preflight(cert_dir):
    files = {name:cert_dir/name for name in ("ca.crt","server.crt","server.key")}
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError("Missing TLS certificate/key: " + str(path))
    command(["openssl","verify","-CAfile",str(files["ca.crt"]),str(files["server.crt"])])
    san = command(["openssl","x509","-in",str(files["server.crt"]),"-noout","-ext","subjectAltName"])
    if "IP Address:10.0.3.2" not in san:
        raise ValueError("server.crt must include IP SAN 10.0.3.2 (gateway uses this IP). Do not disable verification.")
    pubcert = command(["openssl","x509","-in",str(files["server.crt"]),"-pubkey","-noout"])
    pubkey = command(["openssl","pkey","-in",str(files["server.key"]),"-pubout"])
    if pubcert.strip()!=pubkey.strip():
        raise ValueError("server.key does not match server.crt")
    return files

def prepare_scripts(output):
    names=("gw_mqtt_tls.py","srv_mqtt_tls.py")
    dest=output/"scripts"
    dest.mkdir(parents=True)
    with zipfile.ZipFile(ARCHIVE) as source:
        for name in names:
            if name not in source.namelist():
                raise FileNotFoundError(f"{name} absent from original ZIP")
            (dest/name).write_bytes(source.read(name))
    return dest

def wait(cond, label, seconds=20):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if cond(): return
        time.sleep(.2)
    raise TimeoutError(f"Not ready: {label}")

def run_case(args, mode, qos, rep, files, scripts):
    from mininet.net import Mininet
    output=args.output.resolve()/f"{mode}_qos{qos}_r{rep:02d}_{datetime.now():%Y%m%dT%H%M%S}"
    output.mkdir(parents=True)
    logfiles=[]
    processes=[]
    net=None
    successful=False
    def launch(node, argv, logfile):
        stream=(output/logfile).open("w")
        logfiles.append(stream)
        proc=node.popen(argv,stdout=stream,stderr=subprocess.STDOUT)
        processes.append(proc)
        return proc
    try:
        spec=importlib.util.spec_from_file_location("iot_topology",ROOT/"topology/topo.py")
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        net=Mininet(topo=module.IoTWanTopo(n_sensors=args.sensors), controller=None, autoSetMacs=True)
        net.start()
        hg,r1,server=(net.get(n) for n in ("hg","r1","server"))
        hg.cmd("ip route replace 10.0.3.0/24 via 10.0.2.2")
        r1.cmd("ip route replace 10.0.1.0/24 via 10.0.2.1")
        ping=net.get("h1").cmd("ping -c 1 -W 2 10.0.3.2")
        if "1 received" not in ping and "1 packets received" not in ping:
            raise RuntimeError("Routing failed: "+ping)
        # 10 ms delay in both directions -> nominal RTT 20 ms.
        for node,intf in ((hg,"hg-eth1"),(r1,"r1-eth0")):
            msg=node.cmd(f"tc qdisc replace dev {intf} root netem delay 10ms loss 0% rate 10mbit; echo RC:$?")
            if "RC:0" not in msg:
                raise RuntimeError(f"tc failed on {intf}: {msg}")
            (output/f"tc_{intf}_start.txt").write_text(node.cmd(f"tc -s qdisc show dev {intf}"))
        # Generate broker config: never use fixed /home/adminlan... paths.
        config=output/"mosquitto.conf"
        port=8883 if mode=="tls" else 1883
        parts=[f"listener {port} 0.0.0.0","allow_anonymous true","persistence false","log_dest stdout",
               "user root"]  # isolated lab netns; certificate key is otherwise unreadable after privilege drop
        if mode=="tls":
            parts.extend([f"cafile {files['ca.crt']}",f"certfile {files['server.crt']}",f"keyfile {files['server.key']}"])
        config.write_text("\n".join(parts)+"\n")
        broker=launch(server,["mosquitto","-c",str(config),"-v"],"broker.log")
        check=f"python3 -c \"import socket; s=socket.socket(); s.settimeout(.4); print(s.connect_ex(('127.0.0.1',{port}))==0);s.close()\""
        wait(lambda:broker.poll() is None and server.cmd(check).strip().endswith("True"),"broker")
        flags=["--tls","--ca",str(files["ca.crt"])] if mode=="tls" else []
        subscriber=launch(server,[sys.executable,"-u",str(scripts/"srv_mqtt_tls.py"),
             "--broker","10.0.3.2","--port",str(port),"--out",str(output/"server.csv"),*flags],"subscriber.log")
        wait(lambda:subscriber.poll() is None and "Subscribed" in (output/"subscriber.log").read_text(errors="replace"),"subscriber")
        time.sleep(.5)  # wait for SUBACK; existing client does not log SUBACK separately
        gateway=launch(hg,[sys.executable,"-u",str(scripts/"gw_mqtt_tls.py"),
            "--server","10.0.3.2","--port",str(port),"--qos",str(qos),*flags],"gateway.log")
        wait(lambda:gateway.poll() is None and "Receiving sensor UDP" in (output/"gateway.log").read_text(errors="replace"),"gateway")
        capture=launch(hg,["tcpdump","-U","-i","hg-eth1","-s","0","-w",str(output/"mqtt.pcap"),
                            "tcp","port",str(port)],"capture.log")
        time.sleep(.7)
        if capture.poll() is not None:
            raise RuntimeError("tcpdump exited; inspect capture.log")
        sensors=[]
        for i in range(1,args.sensors+1):
            sensors.append(launch(net.get(f"h{i}"),[sys.executable,"-u",str(ROOT/"sensor.py"),
                "--id",str(i),"--gateway","10.0.1.1","--port","5000","--duration",str(args.duration),
                "--interval",str(args.interval),"--log-dir",str(output),"--jitter"],f"sensor_h{i}.err"))
        for sensor in sensors:
            if sensor.wait(timeout=args.duration+40)!=0:
                raise RuntimeError("A sensor failed; inspect sensor errors")
        # Treat unexpected service exits as failures, not measurements.
        for label,process in (("broker",broker),("subscriber",subscriber),("gateway",gateway)):
            if process.poll() is not None:
                raise RuntimeError(f"{label} exited early; inspect its log")
        # Consistent drain/freeze for both modes.
        stop(gateway)
        time.sleep(2)
        stop(subscriber)
        stop(capture)
        sent=set()
        for file in output.glob("sensor_h*.csv"):
            sent.update((int(x["sensor_id"]),int(x["seq"])) for x in rows(file))
        server_rows=rows(output/"server.csv")
        received={(int(x["sensor_id"]),int(x["seq"])) for x in server_rows}
        expected=args.sensors*round(args.duration/args.interval)
        if len(list(output.glob("sensor_h*.csv")))!=args.sensors or len(sent)!=expected:
            raise RuntimeError(f"Incomplete sensor output: {len(sent)} unique vs {expected} expected")
        if not (output/"mqtt.pcap").is_file() or (output/"mqtt.pcap").stat().st_size<=24:
            raise RuntimeError("Missing/empty PCAP")
        if any(k not in sent for k in received):
            raise RuntimeError("Received keys absent from sent keys")
        summary=dict(mode=mode,qos=qos,repeat=rep,status="OK",sent_unique=len(sent),
            received_unique=len(sent&received),received_rows=len(server_rows),
            delivery_ratio=len(sent&received)/len(sent),duration_s=args.duration,
            sensors=args.sensors,interval_s=args.interval,
            nominal_rtt_ms=20,nominal_rate_mbit=10,loss_percent_each_direction=0,
            pcap=str(output/"mqtt.pcap"),timestamp_utc=datetime.now(timezone.utc).isoformat(),
            note="K6 isolated Mininet run; configured RTT/bandwidth not independently calibrated.")
        (output/"summary.json").write_text(json.dumps(summary,indent=2))
        successful=True
        return summary
    finally:
        for p in reversed(processes): stop(p)
        for f in logfiles: f.close()
        if net is not None: net.stop()
        if not successful: (output/"FAILED.txt").write_text("INVALID: investigate logs; do not count as a successful run.\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cert-dir",type=Path,required=True,help="Directory holding matching CA, server cert & private key; never commit keys")
    p.add_argument("--repeats",type=int,default=1)
    p.add_argument("--sensors",type=int,default=20)
    p.add_argument("--duration",type=int,default=60)
    p.add_argument("--interval",type=int,default=1)
    p.add_argument("--qos",choices=("0","1"),default="1")
    p.add_argument("--output",type=Path,default=ROOT/"results/mqtt/K6")
    args=p.parse_args()
    if os.name!="posix" or not hasattr(os,"geteuid") or os.geteuid()!=0:
        p.error("Requires sudo on Ubuntu/Mininet")
    if args.repeats<1 or not 10<=args.sensors<=100 or not 1<=args.duration<=3600 or args.interval<=0 or args.duration%args.interval:
        p.error("Invalid repeats/sensors/duration/interval")
    for exe in ("openssl","mosquitto","tcpdump","tc","ovs-vsctl"):
        if not shutil.which(exe): p.error("Missing executable "+exe)
    try:
        import mininet  # noqa
        import paho.mqtt.client  # noqa
        if not ARCHIVE.is_file(): raise FileNotFoundError(ARCHIVE)
        files=preflight(args.cert_dir.resolve())
        scripts=prepare_scripts(args.output.resolve())
        summaries=[]
        for mode in ("plain","tls"):
            for i in range(1,args.repeats+1):
                summaries.append(run_case(args,mode,int(args.qos),i,files,scripts))
        output=args.output.resolve()
        with (output/"index.csv").open("w",newline="") as out:
            w=csv.DictWriter(out,fieldnames=list(summaries[0]))
            w.writeheader();w.writerows(summaries)
        print(json.dumps({"total_ok":len(summaries),"index":str(output/"index.csv")},indent=2))
    except Exception as error:
        print(f"FAILED: {error}",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
