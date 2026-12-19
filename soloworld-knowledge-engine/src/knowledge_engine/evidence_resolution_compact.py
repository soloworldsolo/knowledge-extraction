"""Optional diagnostic codec. Explicit research only, no admissions or persistence."""
import base64,hashlib,json,re

SCHEMA=1
CAP=262144
NATIVE_MAX=4*1024*1024
WORKSPACE_MAX=32*1024*1024
SCOPE_FIELDS=("document_id","revision_id","source_sha256","snapshot_sha256",
              "guarded_activation_lineage","guarded_original_id")
PLAIN_MAX=2*1024*1024
MAX_ROWS=5000
MAX_SHAPES=4096
MAX_DEPTH=32
MAX_FIELDS=256
MAX_FIELD_BYTES=256
HEX=re.compile(r"[0-9a-f]{64}\Z")
B64=re.compile(r"[A-Za-z0-9_-]{43}\Z")
DERIVED={"occurrence_id":"occurrence_id","stock_id":"stock_id","physical_page":"page",
         "raw_group":"group","raw_object":"object_ordinal","raw_field_sha256":"field_name_sha256",
         "eligible_unchanged":"eligible","original_codepoints":"codepoints","original_utf8":"utf8"}

class Held(ValueError): pass

def need(ok,message):
    if not ok:raise Held(message)

def native_encode(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()

def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":")).encode()

def spaced(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False).encode()

def sha(b):return hashlib.sha256(b).hexdigest()

def unique(values):
    result=dict(values);need(len(result)==len(values),"Duplicate JSON field");return result

def parse(raw,max_size):
    need(type(raw) is bytes and 0<len(raw)<=max_size,"Standalone codec input bound")
    def reject(_):raise Held("Invalid JSON number")
    try:return json.loads(raw,object_pairs_hook=unique,parse_constant=reject)
    except (TypeError,ValueError,UnicodeError,RecursionError) as e:raise Held("Invalid codec JSON") from e

def digest_pin(raw,expected):
    need(type(expected) is str and HEX.fullmatch(expected) and sha(raw)==expected,"Independent digest mismatch")

def derive_dependency(workspace, *, expected_workspace_sha256=None):
    """Exact existing immutable native-only projection; no status/ACK/optional state."""
    if expected_workspace_sha256 is not None:digest_pin(workspace,expected_workspace_sha256)
    state=parse(workspace,WORKSPACE_MAX)
    try:
        rev,=state["revisions"].values()
        bundle=rev["occurrence_final"]["private"]["bundle"]
    except (ValueError,KeyError,TypeError,AttributeError) as e:raise Held("Missing exact native bundle") from e
    _bundle_scope(bundle)
    native=native_encode({"schema":1,"bundle":bundle})
    need(0<len(native)<=NATIVE_MAX,"Native immutable occurrence projection bound")
    return native

def _bundle_scope(bundle):
    try: bind=bundle["binding"];scope={k:bind[k] for k in SCOPE_FIELDS}
    except (KeyError,TypeError) as e:raise Held("Missing exact native source binding") from e
    need(type(bind) is dict and all(type(v) is str and HEX.fullmatch(v) for v in scope.values()),
         "Invalid native source scope")
    return scope

def native_roster(raw,expected):
    need(type(raw) is bytes and 0<len(raw)<=NATIVE_MAX,"Native frame bound")
    digest_pin(raw,expected)
    native=parse(raw,NATIVE_MAX)
    need(type(native) is dict and native.keys()=={"schema","bundle"} and type(native["schema"]) is int
         and native["schema"]==SCHEMA and native_encode(native)==raw,"Bad immutable projection")
    bundle=native["bundle"]
    scope=_bundle_scope(bundle)
    try:
        rows=bundle["rows"];groups=bundle["raw_provider_groups"]
    except (KeyError,TypeError) as e:raise Held("Missing exact native roster") from e
    need(type(rows) is list and 0<len(rows)<=MAX_ROWS and type(groups) is list and len(groups)<=MAX_ROWS,
         "Native occurrence bound")
    by_obj={}
    for i,g in enumerate(groups,1):
        try:
            need(type(g["group"]) is int and g["group"]==i,"Native provider group order")
            blob=g["raw"].encode()
            digest_pin(blob,g["sha256"])
            outer=parse(blob,NATIVE_MAX)
            objects=parse(outer["response"].encode(),NATIVE_MAX)["extractions"]
            need(type(objects) is list and all(type(o) is dict for o in objects),"Native raw objects")
        except (KeyError,TypeError,AttributeError,UnicodeError) as e:raise Held("Native provider shape") from e
        by_obj.update(((i,j),sha(canonical(obj))) for j,obj in enumerate(objects,1))
    result=[]
    seen=set()
    for i,row in enumerate(rows,1):
        try:
            derived={k:row[v] for k,v in DERIVED.items()}
            key=derived["occurrence_id"]
            stock=derived["stock_id"]; coords=derived["original_codepoints"]; u=derived["original_utf8"]
            need(type(key) is str and re.fullmatch(r"diagnostic-[0-9a-f]{64}",key) and key not in seen
                 and type(stock) is str and re.fullmatch(r"cand-[0-9a-f]{16}",stock)
                 and type(row.get("ordinal")) is int and row["ordinal"]==i,"Native occurrence identity/order")
            need(all(type(derived[k]) is int and derived[k]>0 for k in ("physical_page","raw_group","raw_object"))
                 and type(derived["raw_field_sha256"]) is str and HEX.fullmatch(derived["raw_field_sha256"])
                 and type(derived["eligible_unchanged"]) is bool and type(coords) is list and len(coords)==2
                 and ((coords==[None,None] and u is None) or
                      (all(type(z) is int for z in coords) and 0<=coords[0]<coords[1]
                       and type(u) is list and len(u)==3 and all(type(z) is int for z in u[:2])
                       and 0<=u[0]<u[1] and type(u[2]) is str and HEX.fullmatch(u[2]))),
                 "Invalid native reference types")
            seen.add(key)
            derived["raw_object_sha256"]=by_obj[derived["raw_group"],derived["raw_object"]]
        except (KeyError,TypeError,AttributeError) as e:raise Held("Native occurrence fields") from e
        result.append(derived)
    return result,scope,sha(canonical(bundle["binding"])),sha(canonical(bundle))

def _digest_text(s):
    return base64.urlsafe_b64encode(bytes.fromhex(s)).decode().rstrip("=")

def _restore_digest(token):
    need(type(token) is str and B64.fullmatch(token),"Bad digest representation")
    try:s=base64.b64decode(token+"=",altchars=b"-_",validate=True).hex()
    except (ValueError,TypeError) as e:raise Held("Bad digest representation") from e
    need(HEX.fullmatch(s) and _digest_text(s)==token,"Noncanonical digest representation")
    return s

def _fields(ks):
    return type(ks) in (list,tuple) and len(ks)<=MAX_FIELDS and all(
        type(k) is str and len(k.encode())<=MAX_FIELD_BYTES for k in ks) and len(ks)==len(set(ks))

def _value_enc(x,shapes,idx,depth=0):
    need(depth<=MAX_DEPTH,"Compact nesting bound")
    if type(x) is dict:
        key=tuple(x)
        need(_fields(key),"Compact field bound")
        if key not in idx:
            need(len(shapes)<MAX_SHAPES,"Shape table bound")
            idx[key]=len(shapes);shapes.append(key)
        return [0,idx[key],*(_value_enc(v,shapes,idx,depth+1) for v in x.values())]
    if type(x) is list:return [1,*(_value_enc(v,shapes,idx) for v in x)]
    if type(x) is str and HEX.fullmatch(x):return [2,_digest_text(x)]
    return x

def _charge(budget,n):
    budget[0]-=n
    need(budget[0]>=0,"Decoded envelope expansion bound")

def _value_dec(x,shapes,budget,depth=0):
    need(depth<=MAX_DEPTH,"Compact nesting bound")
    if type(x) is list:
        need(bool(x) and type(x[0]) is int,"Bad compact type")
        if x[0]==1:
            _charge(budget,len(x)+1)
            return [_value_dec(y,shapes,budget,depth+1) for y in x[1:]]
        if x[0]==2:
            need(len(x)==2,"Bad digest arity")
            _charge(budget,66)
            return _restore_digest(x[1])
        need(x[0]==0 and len(x)>=2 and type(x[1]) is int and 0<=x[1]<len(shapes),"Unknown field shape")
        shape=shapes[x[1]]
        need(len(x)==len(shape)+2,"Field arity")
        _charge(budget,2+sum(len(native_encode(k))+2 for k in shape))
        return {k:_value_dec(v,shapes,budget,depth+1) for k,v in zip(shape,x[2:],strict=True)}
    need(type(x) is not dict,"Unstructured compact value")
    _charge(budget,len(native_encode(x)))
    return x

def measure(envelope,native_frame,*,expected_native_sha256,expected_envelope_sha256):
    """Size-sensitive research observation only. Does not assert the optional cap fits."""
    data=native_encode(envelope)
    need(len(data)<=PLAIN_MAX,"Original envelope research bound")
    digest_pin(canonical(envelope),expected_envelope_sha256)
    roster,scope,scope_sha,bundle_sha=native_roster(native_frame,expected_native_sha256)
    try:
        meta=envelope["metadata"]; rows=meta["rows"]
        need(envelope["source_binding_sha256"]==scope_sha and envelope["bundle_sha256"]==bundle_sha
             and meta["scope"]==scope,"Optional envelope/native scope mismatch")
        need(type(rows) is list and len(rows)==len(roster),"Named native roster count")
    except (KeyError,TypeError) as e:raise Held("Missing optional rows") from e
    head=dict(envelope); header=dict(meta);header["rows"]=None;head["metadata"]=header
    shapes=[];idx={};row_shape=[];row_idx={};records=[]
    for row,der in zip(rows,roster,strict=True):
        need(type(row) is dict and row.get("occurrence_id")==der["occurrence_id"]
             and row.get("stock_id")==der["stock_id"],"Optional/native occurrence mismatch")
        fields=tuple(row)
        need(_fields(fields),"Optional row field bound")
        # Every omitted field must compare exactly, including JSON type.
        borrowed=tuple(k for k in fields if k in der and native_encode(row[k])==native_encode(der[k]))
        descriptor=(fields,borrowed)
        if descriptor not in row_idx:
            need(len(row_shape)<MAX_SHAPES,"Row shape table bound")
            row_idx[descriptor]=len(row_shape);row_shape.append(descriptor)
        records.append([row_idx[descriptor],*(_value_enc(row[k],shapes,idx) for k in fields if k not in borrowed)])
    output={"v":SCHEMA,"n":expected_native_sha256,"e":expected_envelope_sha256,
            "wire_sha256":sha(data),"fields":shapes,"row_fields":row_shape,
            "head":_value_enc(head,shapes,idx),"records":records}
    # All rows remain in exact order. Reference tables and pins count in full.
    return output

def pack(envelope,native_frame,*,expected_native_sha256,expected_envelope_sha256):
    out=measure(envelope,native_frame,expected_native_sha256=expected_native_sha256,
                expected_envelope_sha256=expected_envelope_sha256)
    raw=native_encode(out)
    need(len(raw)<=CAP and len(spaced(out))<=CAP,"Optional compact candidate exceeds logical cap")
    # A published package must pass the same expansion/depth/reference checks
    # as a fresh reader; no success for an un-decodable near-bound payload.
    unpack(raw,native_frame,expected_native_sha256=expected_native_sha256,
           expected_envelope_sha256=expected_envelope_sha256,expected_package_sha256=sha(raw))
    return raw

def unpack(blob,native_frame,*,expected_native_sha256,expected_envelope_sha256,expected_package_sha256):
    need(type(blob) is bytes and 0<len(blob)<=CAP,"Optional compact candidate exceeds logical cap")
    digest_pin(blob,expected_package_sha256)
    packet=parse(blob,CAP)
    need(type(packet) is dict and packet.keys()=={"v","n","e","wire_sha256","fields","row_fields","head","records"}
         and type(packet["v"]) is int and packet["v"]==SCHEMA
         and packet["n"]==expected_native_sha256 and packet["e"]==expected_envelope_sha256
         and native_encode(packet)==blob and len(spaced(packet))<=CAP,"Wrong codec package")
    roster,scope,scope_sha,bundle_sha=native_roster(native_frame,expected_native_sha256)
    def fields(ks):
        return type(ks) is list and _fields(ks)
    shapes,descriptors,records=packet["fields"],packet["row_fields"],packet["records"]
    need(type(shapes) is list and len(shapes)<=MAX_SHAPES and all(fields(ks) for ks in shapes)
         and len({tuple(ks) for ks in shapes})==len(shapes)
         and type(descriptors) is list and len(descriptors)<=MAX_SHAPES
         and type(records) is list and len(records)==len(roster),"Bad field/record roster")
    for d in descriptors:
        need(type(d) is list and len(d)==2 and fields(d[0]) and fields(d[1]) and set(d[1])<=set(d[0]),"Bad row archetype")
    budget=[PLAIN_MAX]
    out=_value_dec(packet["head"],shapes,budget)
    need(type(out) is dict and type(out.get("metadata")) is dict and out["metadata"].get("rows","missing") is None,"Bad head")
    need(out.get("source_binding_sha256")==scope_sha and out.get("bundle_sha256")==bundle_sha
         and out["metadata"].get("scope")==scope,"Optional envelope/native scope mismatch")
    rows=[]
    for values,known in zip(records,roster,strict=True):
        need(type(values) is list and bool(values) and type(values[0]) is int and 0<=values[0]<len(descriptors),"Unknown row archetype")
        keys,borrowed=descriptors[values[0]]
        need(len(values)==1+len(keys)-len(borrowed) and set(borrowed)<=set(known),"Bad native references")
        args=iter(values[1:])
        _charge(budget,3+sum(len(native_encode(k))+2 for k in keys)
                +sum(len(native_encode(known[k])) for k in borrowed))
        row={k:known[k] if k in borrowed else _value_dec(next(args),shapes,budget) for k in keys}
        need(row.get("occurrence_id")==known["occurrence_id"] and row.get("stock_id")==known["stock_id"],"Wrong row identity")
        rows.append(row)
    out["metadata"]["rows"]=rows
    digest_pin(canonical(out),expected_envelope_sha256)
    digest_pin(native_encode(out),packet["wire_sha256"])
    # Reject unused/alternate tables, encodings, and noncanonical borrowing.
    verified=measure(out,native_frame,expected_native_sha256=expected_native_sha256,
                     expected_envelope_sha256=expected_envelope_sha256)
    need(native_encode(verified)==blob,"Noncanonical package or references")
    return out
