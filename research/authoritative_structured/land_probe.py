"""Optional development-only structural probe using the already installed PDF tool."""
import argparse,json,resource,time,sys
from contextlib import redirect_stdout
from pathlib import Path
from engine import digest
from registry import LAND

def probe(path):
    import fitz
    started=time.monotonic()
    src=Path(path).read_bytes()
    if digest(src)!=LAND.authority_sha256:raise ValueError("wrong Gazette edition")
    with fitz.open(stream=src,filetype="pdf") as doc:
        p=doc[7]
        with redirect_stdout(sys.stderr):tables=p.find_tables().tables
        if len(tables)!=1:raise ValueError("expected sole development grid")
        t=tables[0]; rows=t.extract()
        if t.col_count!=9 or rows[2]!=[f"({k})" for k in range(1,10)]:
            raise ValueError("unmatched authority number row")
        cells=rows[3:]
        return {"physical_page":8,"source_edition_identified_by_exact_digest":True,
                "grids":len(tables),"populated_rows":len(cells),"columns":t.col_count,
                "non_null_slots":sum(x is not None for row in cells for x in row),
                "nonempty_slots":sum(isinstance(x,str) and bool(x.strip()) for row in cells for x in row),
                "raw_candidate_boxes":sum(box is not None for row in t.rows[3:] for box in row.cells),
                "canonical_offsets_verified":0,"qualified_observations":0,
                "runtime_seconds":round(time.monotonic()-started,4),
                "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "physical_ownership_scored":False,"development_only":True}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("gazette_pdf")
    print(json.dumps(probe(p.parse_args().gazette_pdf),indent=2))
