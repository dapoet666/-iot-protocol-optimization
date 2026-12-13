#!/usr/bin/env python3
"""Do chi phi DTLS 1.2 (openssl s_server/s_client) tren loopback: so goi, byte, thoi gian bat tay, byte them moi ban ghi."""
import os, socket, struct, subprocess, sys, threading, time, tempfile

PORT = 4433
cap = []; stop = False
def sniff():
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(3)); s.bind(('lo', 0)); s.settimeout(0.2)
    while not stop:
        try: pkt, addr = s.recvfrom(65535)
        except socket.timeout: continue
        if addr[2] != 4: continue
        ip = pkt[14:]
        if len(ip) < 28 or ip[0] >> 4 != 4 or ip[9] != 17: continue
        ihl = (ip[0] & 15) * 4
        sp, dp, ul = struct.unpack('!HHH', ip[ihl:ihl + 6])
        if PORT not in (sp, dp): continue
        cap.append((time.time(), dp == PORT, struct.unpack('!H', ip[2:4])[0], ip[ihl + 8:ihl + ul]))

HS = {1:'ClientHello',2:'ServerHello',3:'HelloVerifyRequest',11:'Certificate',12:'ServerKeyExchange',13:'CertificateRequest',14:'ServerHelloDone',16:'ClientKeyExchange',15:'CertificateVerify',20:'Finished'}
def describe(up):
    out = []; i = 0
    while i + 13 <= len(up):
        ct = up[i]; ln = struct.unpack('!H', up[i+11:i+13])[0]
        name = {22:'Handshake',20:'ChangeCipherSpec',21:'Alert',23:'ApplicationData'}.get(ct, str(ct))
        extra = ''
        if ct == 22 and up[i+3:i+5] == b'\x00\x00' and ln >= 1:   # epoch 0 -> handshake in clear
            extra = ':' + HS.get(up[i+13], str(up[i+13]))
        out.append(f'{name}{extra}(rec={ln})'); i += 13 + ln
    return ' + '.join(out)

def run(label, server_args, client_args, msg):
    cap.clear()
    srv = subprocess.Popen(['openssl','s_server','-dtls1_2','-accept',str(PORT),'-quiet'] + server_args,
                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.6)
    cli = subprocess.Popen(['openssl','s_client','-dtls1_2','-connect',f'127.0.0.1:{PORT}','-quiet'] + client_args,
                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0); cli.stdin.write(msg); cli.stdin.flush(); time.sleep(0.8)
    n_before = len(cap)
    cli.stdin.close(); time.sleep(0.5); cli.terminate(); srv.terminate()
    try: cli.wait(2); srv.wait(2)
    except Exception: pass
    pk = list(cap)
    print(f'=== {label}')
    t0 = pk[0][0]; hs_end = None; app = []
    flights = 0; last_dir = None
    for ts, c2s, total, up in pk:
        d = 'C->S' if c2s else 'S->C'
        if d != last_dir: flights += 1; last_dir = d
        desc = describe(up)
        print(f'  {1000*(ts-t0):7.2f} ms  {d}  IP {total:4d} B  UDP payload {len(up):4d} B  {desc}')
        if 'ApplicationData' in desc and c2s and len(up) < 200 and 'Handshake' not in desc.replace('ApplicationData',''): app.append(len(up))
        if 'Finished' in desc or ('Handshake(rec=' in desc and ts > t0): hs_end = ts
    return pk, app

d = tempfile.mkdtemp(); os.chdir(d)
subprocess.run('openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -keyout k.pem -out c.pem -subj /CN=localhost -days 2',
               shell=True, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
th = threading.Thread(target=sniff); th.start(); time.sleep(0.3)
MSG = b'0123456789abcdefghi'     # 19 byte = kich thuoc thong diep CoAP (4+2+2+1+10)
try:
    pk1, app1 = run('DTLS 1.2, ECDHE-ECDSA-AES128-GCM-SHA256 (chung chi tu cap)',
        ['-cert','c.pem','-key','k.pem','-cipher','ECDHE-ECDSA-AES128-GCM-SHA256'],
        ['-cipher','ECDHE-ECDSA-AES128-GCM-SHA256'], MSG)
    pk2, app2 = run('DTLS 1.2, PSK-AES128-GCM-SHA256 (khoa chia se, kieu CoAP PSK)',
        ['-nocert','-psk','0102030405060708','-psk_identity','dev1','-cipher','PSK-AES128-GCM-SHA256'],
        ['-psk','0102030405060708','-psk_identity','dev1','-cipher','PSK-AES128-GCM-SHA256'], MSG)
finally:
    stop = True; th.join()