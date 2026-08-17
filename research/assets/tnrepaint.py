#!/usr/bin/env python3
"""Decisive: does a REPAINT (no redraw) apply a palette change?

  A draw 16 wide bars
  B change the palette, do NOT redraw          -> expected identical (already known)
  C force a repaint via Alt+Enter (maximize)   -> canvas is re-presented, content NOT redrawn
  D Alt+Enter back

If C/D show the NEW palette, the canvas holds palette indices and resolution happens at
present time -> triggering an invalidate on palette commands is a real, easy fix.
If C/D show the OLD colours, pixels were already resolved to RGB at draw time -> unfixable
without replaying the scene.
Usage: tnrepaint.py <port> <outdir>
"""
import socket,sys,os,time,subprocess
from Xlib import display,X,XK
from Xlib.ext import xtest
PORT=int(sys.argv[1]); OUT=sys.argv[2]; os.makedirs(OUT,exist_ok=True)
SHOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'shot.sh')
SOH=b'\x01'; MEGA='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
d=display.Display(':1'); root=d.screen().root
def mega(v,w=2):
    s=''
    for _ in range(w): s=MEGA[v%36]+s; v//=36
    return s
def send(c,*cmds):
    b=b''
    for x in cmds: b+=SOH+b'|'+(x.encode() if isinstance(x,str) else x)+b'\r\n'
    c.sendall(b)
def shot(n):
    time.sleep(1.0); subprocess.run([SHOT,os.path.join(OUT,n+'.png')],capture_output=True)
    print("   [shot %s]"%n,flush=True)
def findwin(sub):
    out=[]
    def walk(w):
        try:
            nm=w.get_wm_name()
            if nm and sub in nm: out.append(w)
            for ch in w.query_tree().children: walk(ch)
        except Exception: pass
    walk(root); return out[0] if out else None
def altenter(win):
    alt=d.keysym_to_keycode(XK.string_to_keysym('Alt_L'))
    ret=d.keysym_to_keycode(XK.string_to_keysym('Return'))
    g=win.get_geometry(); before=(g.width,g.height)
    for _ in range(30):
        try:
            win.set_input_focus(X.RevertToParent,X.CurrentTime); win.configure(stack_mode=X.Above); d.sync()
        except Exception: pass
        time.sleep(0.15)
        for k in (alt,ret): xtest.fake_input(d,X.KeyPress,k)
        for k in (ret,alt): xtest.fake_input(d,X.KeyRelease,k)
        d.sync()
        for _ in range(10):
            time.sleep(0.1); g=win.get_geometry()
            if (g.width,g.height)!=before:
                time.sleep(1.5); return (g.width,g.height)
    return before
def bars(c):
    cmds=[]
    for i in range(16):
        x0=40+i*70
        cmds+=['c%s'%mega(i,2),'S01%s'%mega(i,2),
               'B%s%s%s%s'%(mega(x0,2),mega(80,2),mega(x0+60,2),mega(300,2))]
    send(c,*cmds)
PAL16=[63,62,61,60,59,58,57,56,20,7,5,4,3,2,1,0]
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('127.0.0.1',PORT)); s.listen(1); print("listening",PORT,flush=True)
c,a=s.accept(); c.sendall(bytes([255,251,1,255,251,3])); time.sleep(14)
c.setblocking(False)
try: c.recv(8192)
except Exception: pass
c.setblocking(True)
win=findwin('RIPtel (')
send(c,'*'); time.sleep(1.0); send(c,'J10','n2000','M08','fZKQO'); bars(c); time.sleep(1.5)
shot('A_drawn')
send(c,'Q'+''.join(mega(v,2) for v in PAL16)); time.sleep(1.5); shot('B_pal_changed')
print("   forcing repaint via Alt+Enter ->",altenter(win),flush=True); shot('C_after_repaint_max')
print("   back ->",altenter(win),flush=True); shot('D_after_repaint_restore')
send(c,'J10','n2000','M08','fZKQO'); bars(c); time.sleep(1.5); shot('E_redrawn')
print("done",flush=True); time.sleep(2)
