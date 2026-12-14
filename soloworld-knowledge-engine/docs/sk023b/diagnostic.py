"""One bounded, model-free Mac process-state diagnostic."""
import dataclasses,json,os,subprocess,time
import supervisor_dummy as w
import exit_sample as fix
def probe(pid):
    try: os.kill(pid,0); return 'exists'
    except ProcessLookupError: return 'ESRCH'
def row(pid,budget):
    p=w.process_rows(w.read_output(w.PS_FIELDS,budget)).get(pid)
    return None if p is None else dict(state=p.stat,rss_kib=p.rss_kib,ppid=p.ppid,pgid=p.pgid)
def wait_state(f,end):
    while time.monotonic()<end:
        val=f()
        if val: return val
        time.sleep(.007)
    raise RuntimeError('bounded state not observed')
def classify(cases):
    P=w.Proc
    before={1:P(1,0,1,15,'R'),2:P(2,1,2,15,'S'),3:P(3,2,2,0,'R')}
    base={k:before[k] for k in (1,2)}
    for name,after,exists,expected in [
      ('same_identity_live_missing_rss',{**base,3:P(3,2,2,0,'R')},True,'hold'),
      ('same_identity_live_positive_rss',{**base,3:P(3,2,2,20,'R')},True,'hold'),
      ('same_parent_zombie',{**base,3:P(3,2,2,0,'Z')},True,'resolved'),
      ('changed_parent_zombie',{**base,3:P(3,1,2,0,'Z')},True,'hold'),
      ('changed_parent_live',{**base,3:P(3,1,2,20,'R')},True,'hold'),
      ('gone_but_pid_exists',base,True,'hold'),
      ('confirmed_exit',base,False,'resolved'),
      ('simulated_pid_reuse',{**base,3:P(3,8,8,20,'S')},True,'hold')]:
        try: _,ok=fix.collect_resolving(1,2,'normal',0,before,0,lambda:.1,lambda:(after,'normal',0),lambda p:not exists)
        except w.TelemetryError as e: verdict='hold';detail=str(e)
        else: verdict='resolved' if ok else 'not_exercised';detail='confirmed exit or matching zombie'
        assert verdict==expected,(name,detail)
        cases[name]={'validation':'injected monitor snapshot','result':verdict,'reason':detail}
def main():
    end=time.monotonic()+5;cases={};classify(cases)
    base=w.native_read(None,end)
    r,wfd=os.pipe()
    pid=os.fork()
    if pid==0:
        os.close(r)
        # Start live, then return without allowing the parent to reap.
        os.write(wfd,b'!'); os.close(wfd);time.sleep(.45);os._exit(0)
    os.close(wfd)
    try:
        assert os.read(r,1)==b'!'
        live=row(pid,end);assert live and live['rss_kib']>0 and not live['state'].startswith('Z')
        z=wait_state(lambda:(lambda p:p if p and p['state'].startswith('Z') else None)(row(pid,end)),end)
        assert live['ppid']==z['ppid'] and live['pgid']==z['pgid']
        os.waitpid(pid,0);pid=None
    finally:
        os.close(r)
        if pid is not None: os.waitpid(pid,0)
    # Use another direct child so the original PID does not leak into output.
    p=subprocess.Popen(['/usr/bin/true']); n=p.pid;p.wait(timeout=1)
    gone=row(n,end); signal_result=probe(n);assert gone is None and signal_result=='ESRCH'
    cases['native_lifecycle']={'live_state':live['state'],'live_rss_positive':True,'zombie_state':z['state'],
                          'zombie_rss_kib':z['rss_kib'],'parent_and_group_match':True,
                          'separate_reaped_child':{'row_present':False,'existence_probe':signal_result}}
    after=w.native_read(None,end)
    assert after.swapouts==base.swapouts
    print(json.dumps({'cases':cases,'native_pid_reuse_forced':False,'original_failing_row_available':False,
             'swapouts_before':base.swapouts,'swapouts_after':after.swapouts,'model_requests':0}))
if __name__=='__main__': main()
