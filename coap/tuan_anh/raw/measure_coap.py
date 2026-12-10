#!/usr/bin/env python3
"""Do do dai goi CoAP that (aiocoap) tren loopback bang raw socket (thay tcpdump/Wireshark)."""
import asyncio, socket, struct, threading, time
import aiocoap, aiocoap.resource as resource
from aiocoap import Message, Code, Context

PORT = 5683
cap = []
stop = False

def sniff():
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(3))
    s.bind(('lo', 0)); s.settimeout(0.2)
    while not stop:
        try:
            pkt, addr = s.recvfrom(65535)
            if addr[2] != 4:      # chi dem chieu OUTGOING de khong tinh trung moi goi 2 lan tren lo
                continue
        except socket.timeout:
            continue
        ip = pkt[14:]
        if len(ip) < 28 or ip[0] >> 4 != 4 or ip[9] != 17:
            continue
        ihl = (ip[0] & 15) * 4
        sp, dp, ul = struct.unpack('!HHH', ip[ihl:ihl + 6])
        if PORT not in (sp, dp):
            continue
        total = struct.unpack('!H', ip[2:4])[0]
        cap.append((time.time(), sp, dp, total, ip[ihl + 8:ihl + ul]))

class T(resource.Resource):
    async def render_post(self, request):
        return Message(code=Code.CHANGED)          # 2.04 Changed, khong payload

async def main():
    site = resource.Site(); site.add_resource(['t'], T())
    await Context.create_server_context(site, bind=('127.0.0.1', PORT))
    cli = await Context.create_client_context()
    payload = b'0123456789'                         # 10 byte
    results = []
    for label, mtype, noresp in (('CON POST', aiocoap.CON, False), ('NON POST (cho phan hoi)', aiocoap.NON, False),
                                 ('NON POST + No-Response', aiocoap.NON, True)):
        cap.clear()
        req = Message(code=Code.POST, mtype=mtype, uri=f'coap://127.0.0.1:{PORT}/t', payload=payload)
        if noresp:
            req.opt.no_response = 26                # RFC 7967: 26 = khong can bat ky phan hoi nao
        try:
            await asyncio.wait_for(cli.request(req).response, 1.0)
        except Exception as e:
            pass
        await asyncio.sleep(0.5)
        results.append((label, list(cap)))
    global stop; stop = True
    for label, pk in results:
        print(f'--- {label}')
        tot = 0
        for ts, sp, dp, total, up in pk:
            d = 'client->server' if dp == PORT else 'server->client'
            hdr = up[0]; tkl = hdr & 15; typ = (hdr >> 4) & 3
            print(f'  {d}: IP total {total} B = 28 + CoAP {len(up)} B (type={["CON","NON","ACK","RST"][typ]}, tkl={tkl}, code={up[1]>>5}.{up[1]&31:02d})  hex={up.hex()}')
            tot += total
        print(f'  TONG: {tot} B, {len(pk)} goi')

th = threading.Thread(target=sniff); th.start(); time.sleep(0.3)
try:
    asyncio.run(main())
finally:
    stop = True; th.join()