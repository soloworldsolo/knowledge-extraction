import collections, json, os, pathlib, subprocess, sys, time
import supervisor_dummy as w
if sys.argv[1:]==['child']:
    deadline=time.monotonic()+2.5
    while time.monotonic()<deadline:
        p=subprocess.Popen(['/usr/bin/true'])
        p.wait()
    time.sleep(5)
    sys.exit(0)
class Dummy(w.PrivateDummy):
    def __init__(self):
        self.process=subprocess.Popen([sys.executable,'-B',__file__,'child'],start_new_session=True)
        self.pid=self.process.pid;self.owner=os.getpid();self.eligible=False
stop=w.monotonic()+3.4
w.native_read(None,stop)
d=Dummy();d.attest(); observed=collections.Counter(); examples=[]
try:
    while w.monotonic()<stop-.25:
        t=w.monotonic()
        out=w.read_output(w.PS_FIELDS,min(stop,t+.2)); rr=w.process_rows(out)
        try: w.collect(os.getpid(),d.pid,'normal',0,rr,t,w.monotonic())
        except w.TelemetryError as exc:
            observed[str(exc)]+=1
            affected=[p for p in w.descendants(rr,d.pid) if rr[p].rss_kib<=0 and not rr[p].stat.startswith('Z')]
            if affected:
                nxt=w.process_rows(w.read_output(w.PS_FIELDS,min(stop,w.monotonic()+.2)))
                for p in affected:
                    n=nxt.get(p)
                    try: os.kill(p,0); sig='exists'
                    except ProcessLookupError: sig='ESRCH'
                    except PermissionError: sig='EPERM'
                    key=(rr[p].stat,n.stat if n else 'absent',sig)
                    if len(examples)<16: examples.append(key)
        else: observed['valid']+=1
finally:
    cleanup=d.cleanup(w.monotonic()+2)
end=w.native_read(None,w.monotonic()+.45)
print(json.dumps({'counts':observed,'transition_samples':examples,'cleanup':cleanup,'swapouts_after':end.swapouts}))
