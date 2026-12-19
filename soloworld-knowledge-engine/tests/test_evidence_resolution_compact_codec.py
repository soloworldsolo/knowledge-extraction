"""Pure codec checks. Every input below is fabricated, non-authoritative data."""
from copy import deepcopy

import pytest

from knowledge_engine import evidence_resolution_compact as codec


def _fixture():
    scope = {key: f"{number:064x}" for number, key in enumerate(codec.SCOPE_FIELDS, 1)}
    obj = {"kind": "fictional", "value": "à β"}
    raw = codec.native_encode({"response": codec.native_encode({"extractions": [obj]}).decode()})
    def native_row(number, eligible):
        return {
            "ordinal": number, "occurrence_id": f"diagnostic-{number:064x}",
            "stock_id": "cand-0123456789abcdef", "page": 1, "group": 1,
            "object_ordinal": 1, "field_name_sha256": "c"*64, "eligible": eligible,
            "codepoints": [0, 1] if eligible else [None, None],
            "utf8": [0, 2, "b"*64] if eligible else None,
        }

    bundle = {"binding": scope | {"purpose": "test"}, "rows": [native_row(1, True), native_row(2, False)],
              "raw_provider_groups": [{"group": 1, "raw": raw.decode(), "sha256": codec.sha(raw)}]}
    dep = _native(bundle)
    rows = []
    for index, row in enumerate(bundle["rows"]):
        optional = {key: row[field] for key, field in codec.DERIVED.items()}
        optional["raw_object_sha256"] = codec.sha(codec.canonical(obj))
        optional["audit"] = {"anchors": [index, False], "tag": "à β"}
        rows.append(optional)
    return bundle, dep, {"metadata": {"rows": rows, "scope": dict(scope)},
                         "source_binding_sha256": codec.sha(codec.canonical(bundle["binding"])),
                         "bundle_sha256": codec.sha(codec.canonical(bundle))}


def _native(bundle):
    return codec.native_encode({"schema": 1, "bundle": bundle})


def _pins(dep, env):
    return {"expected_native_sha256": codec.sha(dep),
            "expected_envelope_sha256": codec.sha(codec.canonical(env))}


def test_compact_codec_exact_order_roundtrip_with_native_dependency():
    bundle, dep, env = _fixture()
    state = {"revisions": {"synthetic": {"status": "INCOMPLETE",
             "occurrence_final": {"private": {"bundle": bundle, "evidence_resolution": env}}}}}
    before = codec.native_encode(state)
    assert codec.derive_dependency(before, expected_workspace_sha256=codec.sha(before)) == dep
    revision = state["revisions"]["synthetic"]
    revision.update(status="REVIEW", candidates={"fictional": None})
    revision["occurrence_final"].update(ack_pending=True)
    revision["occurrence_final"]["private"]["evidence_resolution"] = None
    assert codec.derive_dependency(codec.native_encode(state)) == dep
    with pytest.raises(codec.Held):
        codec.derive_dependency(codec.native_encode(state), expected_workspace_sha256=codec.sha(before))
    packet = codec.pack(env, dep, **_pins(dep, env))
    out = codec.unpack(packet, dep, **_pins(dep, env), expected_package_sha256=codec.sha(packet))
    assert codec.native_encode(out) == codec.native_encode(env)
    assert [r["stock_id"] for r in out["metadata"]["rows"]] == ["cand-0123456789abcdef"]*2
    assert [r["original_utf8"] for r in out["metadata"]["rows"]] == [[0, 2, "b"*64], None]


@pytest.mark.parametrize("field", (*codec.SCOPE_FIELDS, "bundle_sha256", "source_binding_sha256"))
def test_compact_codec_repinned_scope_or_binding_change_is_held(field):
    _, dep, env = _fixture()
    target = env["metadata"]["scope"] if field in codec.SCOPE_FIELDS else env
    target[field] = "f"*64
    with pytest.raises(codec.Held, match="scope mismatch"):
        codec.pack(env, dep, **_pins(dep, env))


@pytest.mark.parametrize("defect", ["duplicate-occurrence", "raw-edit", "ordinal", "utf8-bool", "unknown-object"])
def test_compact_codec_repinned_native_structural_error_is_held(defect):
    bundle, _, _ = _fixture()
    first, second = bundle["rows"]
    if defect == "duplicate-occurrence":
        second["occurrence_id"] = first["occurrence_id"]
    elif defect == "raw-edit":
        bundle["raw_provider_groups"][0]["raw"] += " "
    elif defect == "ordinal":
        first["ordinal"] = True
    elif defect == "utf8-bool":
        first["utf8"][1] = True
    else:
        first["object_ordinal"] = 2
    dep = _native(bundle)
    with pytest.raises(codec.Held):
        codec.native_roster(dep, codec.sha(dep))


@pytest.mark.parametrize("defect", ["residual-order", "unreferenced-shape", "version", "unknown-borrow", "unknown-packet-key"])
def test_compact_codec_repinned_packet_tamper_is_held(defect):
    _, dep, env = _fixture()
    pin = _pins(dep, env)
    packet = codec.pack(env, dep, **pin)
    bad = deepcopy(codec.parse(packet, codec.CAP))
    if defect == "residual-order":
        bad["records"].reverse()
    elif defect == "unreferenced-shape":
        bad["fields"].append(["invented"])
    elif defect == "version":
        bad["v"] = True
    elif defect == "unknown-borrow":
        bad["row_fields"][0][1].append("invented")
    else:
        bad["unknown"] = None
    altered = codec.native_encode(bad)
    assert altered != packet
    with pytest.raises(codec.Held):
        codec.unpack(altered, dep, **pin, expected_package_sha256=codec.sha(altered))


def test_compact_codec_holds_shape_and_serialized_cap_without_truncating():
    _, dep, env = _fixture()
    env["too_many"] = {str(i): i for i in range(codec.MAX_FIELDS + 1)}
    with pytest.raises(codec.Held, match="field bound"):
        codec.pack(env, dep, **_pins(dep, env))
    del env["too_many"]
    env["oversized"] = "🧪" * codec.CAP
    with pytest.raises(codec.Held, match="logical cap"):
        codec.pack(env, dep, **_pins(dep, env))
