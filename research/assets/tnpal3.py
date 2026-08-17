#!/usr/bin/env python3
"""Focused: is the Drawing Palette reset by the M08 prologue (or by !|*)?

A  draw 256 lines (with prologue)
B  !|D banded palette, redraw WITHOUT re-sending the prologue   -> pure palette effect
C  re-send M08 only, redraw                                     -> does M08 reset it?
D  !|*, redraw with prologue                                    -> does reset restore default?
"""
import socket, sys, os, time, subprocess
PORT=int(sys.argv[1]); OUT=sys.argv[2]; os.makedirs(OUT,exist_ok=True)
SHOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'shot.sh')
SOH=b'\x01'; MEGA='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
ULTRA='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#&'
def mega(v,w=2):
    s=''
    for _ in range(w): s=MEGA[v%36]+s; v//=36
    return s
def ultra(v,w=4):
    s=''
    for _ in range(w): s=ULTRA[v%64]+s; v//=64
    return s
def rgb(r,g,b): return ultra((r<<16)|(g<<8)|b)
def send(c,*cmds):
    b=b''
    for x in cmds: b+=SOH+b'|'+(x.encode() if isinstance(x,str) else x)+b'\r\n'
    c.sendall(b)
def shot(n):
    time.sleep(1.0); subprocess.run([SHOT,os.path.join(OUT,n+'.png')],capture_output=True)
    print("   [shot %s]"%n,flush=True)
def lines_only(c):
    cmds=[]
    for i in range(256):
        x=200+i
        cmds+=['c%s'%mega(i,2),'L%s%s%s%s'%(mega(x,2),mega(300,2),mega(x,2),mega(400,2))]
    send(c,*cmds)
def bands(c):
    cols=[]
    for i in range(256):
        if i<85: cols.append(rgb(min(255,i*3),0,0))
        elif i<170: cols.append(rgb(0,min(255,(i-85)*3),0))
        else: cols.append(rgb(0,0,min(255,(i-170)*3)))
    for st in range(0,256,32):
        send(c,'D%s%s8%s'%(mega(32,2),mega(st,2),''.join(cols[st:st+32]))); time.sleep(0.25)
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('127.0.0.1',PORT)); s.listen(1); print("listening",PORT,flush=True)
c,a=s.accept(); c.sendall(bytes([255,251,1,255,251,3])); time.sleep(14)
c.setblocking(False)
try: c.recv(8192)
except Exception: pass
c.setblocking(True)
send(c,'*'); time.sleep(1.0)
send(c,'J10','n2000','M08','fZKQO'); lines_only(c); time.sleep(1.5); shot('A_default')
bands(c); time.sleep(1.5); shot('B0_pal_set_norepaint')
lines_only(c); time.sleep(2.0); shot('B_redraw_no_prologue')
send(c,'M08'); lines_only(c); time.sleep(2.0); shot('C_redraw_after_M08')
send(c,'*'); time.sleep(1.0); send(c,'J10','n2000','M08','fZKQO'); lines_only(c)
time.sleep(2.0); shot('D_after_reset')
print("done",flush=True); time.sleep(2)
