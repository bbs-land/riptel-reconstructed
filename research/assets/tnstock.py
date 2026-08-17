#!/usr/bin/env python3
"""Baseline on 100% STOCK binaries: does a palette change recolour existing content?

No scaling patch, no windowed patch - stock RIPTEL.EXE + stock Ripscrip.dll. If stock also
requires a redraw, the draw-time rule is inherent to the engine and not an artefact of this
project's canvas pinning / StretchBlt present.
Usage: tnstock.py <port> <outdir>
"""
import socket,sys,os,time,subprocess
PORT=int(sys.argv[1]); OUT=sys.argv[2]; os.makedirs(OUT,exist_ok=True)
SHOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'shot.sh')
SOH=b'\x01'; MEGA='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
def mega(v,w=2):
    s=''
    for _ in range(w): s=MEGA[v%36]+s; v//=36
    return s
def send(c,*x):
    b=b''
    for q in x: b+=SOH+b'|'+(q.encode() if isinstance(q,str) else q)+b'\r\n'
    c.sendall(b)
def shot(n):
    time.sleep(1.2); subprocess.run([SHOT,os.path.join(OUT,n+'.png')],capture_output=True)
    print("   [shot %s]"%n,flush=True)
def scene(c):
    send(c,'J10','n2000','M08','fZKQO')
    send(c,'1b%s%s%s%s0000000000TESTEGA.BMP'%(mega(100,2),mega(100,2),mega(740,2),mega(260,2)))
    cmds=[]
    for i in range(16):
        x0=100+i*40
        cmds+=['c%s'%mega(i,2),'S01%s'%mega(i,2),
               'B%s%s%s%s'%(mega(x0,2),mega(400,2),mega(x0+36,2),mega(560,2))]
    send(c,*cmds)
PAL16=[63,62,61,60,59,58,57,56,20,7,5,4,3,2,1,0]
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('127.0.0.1',PORT)); s.listen(1); print("listening",PORT,flush=True)
c,a=s.accept(); c.sendall(bytes([255,251,1,255,251,3])); time.sleep(16)
c.setblocking(False)
try: c.recv(8192)
except Exception: pass
c.setblocking(True)
send(c,'*'); time.sleep(1.2); scene(c); time.sleep(2.5); shot('S_A_drawn')
send(c,'Q'+''.join(mega(v,2) for v in PAL16)); time.sleep(2.5); shot('S_B_pal_changed')
scene(c); time.sleep(2.5); shot('S_C_redrawn')
print("done",flush=True); time.sleep(2)
