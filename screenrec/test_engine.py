import time, glob, shutil, os, numpy as np, av
from recorder import Recorder
W,H=640,360
n=[0]
def grab():
    n[0]+=1
    a=np.zeros((H,W,3),np.uint8); a[:,:,0]=(n[0]*3)%256; a[:,(n[0]*5)%W:(n[0]*5)%W+20,:]=255
    return a
ph=[0]
def mic(k):
    t=(np.arange(k)+ph[0])/48000; ph[0]+=k
    return (np.sin(2*np.pi*440*t)*8000).astype(np.int16)
out='/tmp/claude-1001/-home-jovyan-work/b6dc450f-d9a1-416e-8654-d197665d73fb/scratchpad/rec_test'
shutil.rmtree(out,ignore_errors=True)
r=Recorder(grab,(W,H),out,fps=30,seg_seconds=3,mic_source=mic)
r.start(); time.sleep(4); r.toggle_pause(); time.sleep(2); r.toggle_pause(); r.toggle_mute(); time.sleep(4); files=r.stop()
print("err",r.error)
tv=ta=0
for f in sorted(files):
    c=av.open(f); v=c.streams.video[0]; a=c.streams.audio[0]
    nv=sum(1 for p in c.demux(v) if p.size and p.dts is not None) ; c.close()
    c=av.open(f); na=0
    for fr in c.decode(audio=0): na+=fr.samples
    c.close()
    print(os.path.basename(f), "video frames",nv,"audio sec %.3f"%(na/48000))
