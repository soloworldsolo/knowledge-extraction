"""Narrow SK-023A correction. No application or model dependency."""
import dataclasses
import os
import platform
import supervisor_dummy as w

def exited(pid):
    try:
        os.kill(pid,0)  # existence probe only; no signal is sent
    except ProcessLookupError:
        return True
    except OSError as exc:
        raise w.TelemetryError('exit probe unavailable') from exc
    return False

def collect_resolving(pid,leader,pressure,swap,rows,began,clock,refresh,probe=exited):
    try:
        return w.collect(pid,leader,pressure,swap,rows,began,clock()),False
    except w.TelemetryError as exc:
        if str(exc)!='live process RSS missing' or leader is None:
            raise
    bad={p for p in w.descendants(rows,leader)
         if p in rows and rows[p].rss_kib<=0 and not rows[p].stat.startswith('Z')}
    other={p for p in w.descendants(rows,pid)
           if rows[p].rss_kib<=0 and not rows[p].stat.startswith('Z')}
    if not bad or other!=bad or leader in bad:
        raise w.TelemetryError('unmeasured supervisor or worker leader')
    # A single full refresh under the original sample deadline. Do not retry
    # command failure, invent RSS, or accept a new live row for a suspect PID.
    before_bytes=sum(rows[p].rss_kib*1024 for p in w.descendants(rows,pid)
                     if rows[p].rss_kib>0 and not rows[p].stat.startswith('Z'))
    current,current_pressure,current_swap=refresh()
    if current_pressure!=pressure or current_swap!=swap:
        raise w.TelemetryError('pressure or swap changed during exit confirmation')
    for p in bad:
        n=current.get(p)
        if n is None:
            if not probe(p):
                raise w.TelemetryError('missing RSS process still exists')
        elif (not n.stat.startswith('Z') or (n.ppid,n.pgid)!=(rows[p].ppid,rows[p].pgid)):
            raise w.TelemetryError('missing RSS process not confirmed exited')
    s=w.collect(pid,leader,current_pressure,current_swap,current,began,clock())
    # Fresh full total plus a conservative floor from already-measured RSS.
    return dataclasses.replace(s,rss_bytes=max(before_bytes,s.rss_bytes)),True

def native_read(leader, deadline):
    if platform.system()!='Darwin' or platform.machine()!='arm64':
        raise w.TelemetryError('native telemetry requires Darwin arm64')
    began=w.monotonic(); budget=min(deadline,began+w.MAX_OBSERVATION_S)
    def snapshot():
        press=w.pressure_value(w.read_output(w.PRESSURE,budget))
        swap=w.swap_counter(w.read_output(w.SWAP,budget))
        rows=w.process_rows(w.read_output(w.PS_FIELDS,budget))
        return rows,press,swap
    rows,press,swap=snapshot()
    return collect_resolving(os.getpid(),leader,press,swap,rows,began,w.monotonic,snapshot)
