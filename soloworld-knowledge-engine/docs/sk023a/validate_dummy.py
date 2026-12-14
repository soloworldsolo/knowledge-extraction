import base64, contextlib, io, json, os, pathlib, signal, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
import exit_sample as fix
import raw_receipt as raw
import run
import supervisor_dummy as w

if sys.argv[1:]==['worker']:
    # A cooperative leader survives its short-lived child churn and then exits
    # only after the parent releases the stdin pipe.
    end=time.monotonic()+2.4
    while time.monotonic()<end:
        subprocess.run(['/usr/bin/true'],check=True)
    sys.stdin.buffer.read(1)
    sys.exit(0)

def check_error(f, substring):
    try: f()
    except (w.TelemetryError, ValueError, FileExistsError) as exc:
        assert substring in str(exc),str(exc)
    else: raise AssertionError(substring)

def injected():
    P=w.Proc
    root={1:P(1,0,1,500,'R'),2:P(2,1,2,200,'S'),3:P(3,2,2,0,'?')}
    fresh={1:root[1],2:P(2,1,2,100,'S')}
    call=lambda snapshot,probe=lambda _:True:fix.collect_resolving(1,2,'normal',0,root,0,lambda:.1,snapshot,probe)
    got,handled=call(lambda:(fresh,'normal',0))
    assert handled and got.rss_bytes==700*1024 and len(got.own_processes)==2
    z={**fresh,3:P(3,2,2,0,'Z')}
    assert call(lambda:(z,'normal',0))[1]
    check_error(lambda:call(lambda:(fresh,'normal',0),lambda _:False),'still exists')
    check_error(lambda:call(lambda:(root,'normal',0)),'not confirmed exited')
    check_error(lambda:call(lambda:({**fresh,3:P(3,2,2,900,'R')},'normal',0)),'not confirmed exited')
    check_error(lambda:call(lambda:({**fresh,3:P(3,9,3,0,'Z')},'normal',0)),'not confirmed exited')
    check_error(lambda:call(lambda:(fresh,'normal',1)),'swap changed')
    check_error(lambda:call(lambda:({},'normal',0)),'supervisor RSS missing')
    check_error(lambda:call(lambda:w.read_output(['/usr/bin/false'],time.monotonic()+.2)),'unavailable')
    check_error(lambda:fix.collect_resolving(1,2,'normal',0,root,0,lambda:.51,lambda:(fresh,'normal',0),lambda _:True),'stale')
    check_error(lambda:fix.collect_resolving(1,2,'normal',0,{**root,2:P(2,1,2,0,'S')},0,lambda:.1,lambda:(fresh,'normal',0)),'worker leader')
    check_error(lambda:fix.collect_resolving(1,2,'normal',0,{**root,4:P(4,9,2,15,'S')},0,lambda:.1,lambda:(fresh,'normal',0)),'private group')
    return 12

class Dummy(w.PrivateDummy):
    def __init__(self):
        self.process=subprocess.Popen([sys.executable,'-B',__file__,'worker'],start_new_session=True,stdin=subprocess.PIPE)
        self.pid=self.process.pid;self.owner=os.getpid();self.eligible=False

def churn():
    baseline,_=fix.native_read(None,w.monotonic()+.45)
    d=Dummy();d.attest()
    normal=resolved=0;errors=[]
    try:
        stop=w.monotonic()+2.8
        while w.monotonic()<stop-.1:
            began=w.monotonic()
            budget=min(stop,began+w.MAX_OBSERVATION_S)
            def snapshot():
                out=w.process_rows(w.read_output(w.PS_FIELDS,budget))
                pressure=w.pressure_value(w.read_output(w.PRESSURE,budget))
                swap=w.swap_counter(w.read_output(w.SWAP,budget))
                return out,pressure,swap
            first,pressure,swap=snapshot()
            bad=[p for p in w.descendants(first,d.pid) if first[p].rss_kib<=0 and not first[p].stat.startswith('Z')]
            if bad:
                # Pause the owned dummy leader during confirmation, so another
                # churn child cannot start in the confirmation snapshot.
                os.kill(d.pid,signal.SIGSTOP)
                try:
                    s,handled=fix.collect_resolving(os.getpid(),d.pid,pressure,swap,first,began,w.monotonic,snapshot)
                finally:
                    os.kill(d.pid,signal.SIGCONT)
            else:
                s=w.collect(os.getpid(),d.pid,pressure,swap,first,began,w.monotonic())
                handled=False
            assert s.rss_bytes>0 and s.swapouts==baseline.swapouts
            if handled: resolved+=1
            else: normal+=1
        d.process.stdin.write(b'x');d.process.stdin.flush()
        assert d.process.wait(timeout=.7)==0
        rows=w.process_rows(w.read_output(w.PS_FIELDS,w.monotonic()+.4))
        assert all(q.pgid!=d.pid for q in rows.values())
    except Exception as exc:
        errors.append(str(exc))
        if d.process.returncode is None: d.cleanup(w.monotonic()+2)
    assert not errors,errors
    assert normal>0 and resolved>0,(normal,resolved)
    d=Dummy();d.attest()
    cleanup=d.cleanup(w.monotonic()+2)
    assert cleanup['private_group_absent'] and cleanup['worker_reaped'] and not cleanup['cleanup_errors']
    after,_=fix.native_read(None,w.monotonic()+.45)
    assert after.swapouts==baseline.swapouts
    return {'normal_samples':normal,'confirmed_exit_samples':resolved,'swapouts_start':baseline.swapouts,'swapouts_end':after.swapouts,'normal_exit_group_absent':True,'controlled_shutdown_group_absent':True}

def http_receipts():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            b={'/api/fixture':b'{"done":true,"response":"dummy"}','/api/malformed':b'{broken',
               '/api/large':b'x'*(raw.LIMIT+512)}[self.path]
            self.send_response(200);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
        def log_message(self,*_): pass
    server=HTTPServer(('127.0.0.1',0),Handler)
    prev=run.PORT;run.PORT=server.server_port
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            dest=root/'finished.json'
            assert run.api('fixture',audit_path=dest)['done'] is True
            saved=json.loads(dest.read_text())
            assert base64.b64decode(saved['body_base64'])==b'{"done":true,"response":"dummy"}'
            assert saved['body_complete_within_limit'] and dest.stat().st_mode&0o077==0
            # A failed gate after HTTP completion must not remove the raw receipt.
            check_error(lambda:run.assert_cpu([{'name':run.MODEL,'size_vram':1}]),'CPU-only')
            assert dest.exists()
            check_error(lambda:run.api('fixture',audit_path=dest),'File exists')
            bad=root/'malformed.json'
            check_error(lambda:run.api('malformed',audit_path=bad),'Expecting')
            assert base64.b64decode(json.loads(bad.read_text())['body_base64'])==b'{broken'
            long=root/'large.json'
            check_error(lambda:run.api('large',audit_path=long),'size limit')
            bounded=json.loads(long.read_text())
            assert not bounded['body_complete_within_limit'] and bounded['body_bytes_retained']==raw.LIMIT
            # Actual scorer on an interrupted fake receipt: private raw body exists,
            # but there is no eligible response in the append-only launcher log.
            current=run.D
            panel=(current/'panel.json').read_bytes();gold=(current/'gold.json').read_bytes()
            (root/'panel.json').write_bytes(panel);(root/'gold.json').write_bytes(gold)
            (root/'private-http').mkdir()
            (root/'private-http/a2-A.json').write_bytes(dest.read_bytes())
            (root/'receipts.jsonl').write_text('{"kind":"attempt","sid":"a2","arm":"A"}\n{"kind":"final","reason":"missing rss"}\n')
            run.D=root
            old_read=run.e.read
            run.e.read=lambda name:run.e.parse((root/name).read_text())
            try:
                with contextlib.redirect_stdout(io.StringIO()) as buf: run.score()
                report=json.loads(buf.getvalue())
                assert report['results']['a2/A']=={'status':'private_http_not_scored'}
                assert sum(v['status']=='unexecuted' for v in report['results'].values())==8
                assert report['final']['reason']=='missing rss'
            finally:
                run.D=current;run.e.read=old_read
    finally:
        server.shutdown();server.server_close();thread.join(timeout=1);run.PORT=prev
    return 5
print(json.dumps({'injected_controls':injected(),'native_dummy':churn(),'loopback_receipt_controls':http_receipts(),
                  'model_sessions':0,'model_requests':0}))
