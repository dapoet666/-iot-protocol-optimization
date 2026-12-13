#!/usr/bin/env python3
"""K9b bounded firewall *verification* in an isolated Mininet lab.
No flood generator. Captures before/after firewall baseline traffic and counters.
This DOES NOT claim flood-resistance and must not be described as a flood test.
"""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
import shlex
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]

def stop(proc):
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try: proc.wait(timeout=4)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)

def run(args):
    from mininet.net import Mininet
    spec=importlib.util.spec_from_file_location("topo_group11",ROOT/"topology/topo.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    root=args.output.resolve()/datetime.now().strftime("%Y%m%d_%H%M%S")
    root.mkdir(parents=True)
    net=Mininet(topo=mod.IoTWanTopo(n_sensors=20),controller=None,autoSetMacs=True)
    captures=[]
    broker=None
    logs=[]
    try:
        net.start()
        hg,r1,server,att=(net.get(n) for n in ("hg","r1","server","att"))
        hg.cmd("ip route replace 10.0.3.0/24 via 10.0.2.2")
        r1.cmd("ip route replace 10.0.1.0/24 via 10.0.2.1")
        ping=att.cmd("ping -c 1 -W 2 10.0.3.2")
        if "1 received" not in ping and "1 packets received" not in ping:
            raise RuntimeError("Routing failed: "+ping)
        config=root/"broker.conf"
        config.write_text("listener 1883 0.0.0.0\nallow_anonymous true\npersistence false\nlog_dest stdout\n")
        brokerlog=(root/"broker.log").open("w");logs.append(brokerlog)
        broker=server.popen(["mosquitto","-c",str(config),"-v"],stdout=brokerlog,stderr=subprocess.STDOUT)
        time.sleep(.7)
        if broker.poll() is not None: raise RuntimeError("Broker failed; inspect broker.log")
        # Five ordinary connectivity probes per phase at 1/s: this is not a stress/flood.
        for label in ("before","after"):
            if label=="after":
                result=r1.cmd("bash "+str(ROOT/"topology/firewall.sh")+"; echo RC:$?")
                (root/"firewall_apply.txt").write_text(result)
                if "RC:0" not in result: raise RuntimeError("Firewall install failed: "+result)
            capturelog=(root/f"{label}_capture.log").open("w");logs.append(capturelog)
            cap=r1.popen(["tcpdump","-U","-i","r1-eth0","-s","0","-w",
                            str(root/f"{label}.pcap"),"host","10.0.1.200","and","tcp","port","1883"],
                            stdout=capturelog,stderr=subprocess.STDOUT)
            captures.append(cap)
            time.sleep(.5)
            if cap.poll() is not None: raise RuntimeError("tcpdump failed")
            before=r1.cmd("iptables -nvL FORWARD; iptables -nvL RATE_LIMIT 2>/dev/null")
            (root/f"{label}_counters_before.txt").write_text(before)
            probe=[]
            for i in range(5):
                snippet="import socket; s=socket.socket();s.settimeout(1); print(s.connect_ex(('10.0.3.2',1883)));s.close()"
                response=att.cmd("python3 -c "+shlex.quote(snippet))
                probe.append({"i":i+1,"connect_ex":response.strip()})
                time.sleep(1)
            after=r1.cmd("iptables -nvL FORWARD; iptables -nvL RATE_LIMIT 2>/dev/null")
            (root/f"{label}_counters_after.txt").write_text(after)
            (root/f"{label}_probes.json").write_text(json.dumps(probe,indent=2))
            stop(cap)
        summary={"status":"BASELINE_ONLY","date_utc":datetime.now(timezone.utc).isoformat(),
                 "node":"att (isolated Mininet node)","probes_per_phase":5,
                 "interval_s":1,"capture_interface":"r1-eth0",
                 "limitations":"Ordinary connectivity verification; no high-rate traffic or flood was generated. Cannot demonstrate flood resistance.",
                 "output":str(root)}
        (root/"summary.json").write_text(json.dumps(summary,indent=2))
        print(json.dumps(summary,indent=2))
    finally:
        for p in captures: stop(p)
        stop(broker)
        for file in logs:file.close()
        net.stop()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"results/K9b_baseline")
    args=parser.parse_args()
    if os.name!="posix" or not hasattr(os,"geteuid") or os.geteuid()!=0:
        parser.error("Requires sudo on Ubuntu/Mininet")
    for exe in ("mosquitto","tcpdump","iptables","ovs-vsctl"):
        if not shutil.which(exe): parser.error("Missing executable "+exe)
    try: run(args)
    except Exception as e:
        print("FAILED: "+str(e),file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
