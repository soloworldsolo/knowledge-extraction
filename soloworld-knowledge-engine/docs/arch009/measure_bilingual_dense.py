"""Synthetic bilingual KE comparator timings, no providers or persistent data."""
from hashlib import sha256
import cProfile
import json
from pathlib import Path
import pstats
import statistics
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "src"))
from knowledge_engine.structured_probe_v2 import bilingual_mentions

SIZES = (4, 40, 250)
PROFILES = {}
for count in SIZES:
    text = "\n".join(
        f"Record {i}. Date: 13/03/2021. தேதி: 13/03/2021. Cost: ₹7,234.24. "
        "Current case: Crl. A. No. 83/2024. Previous case: S.C. No. 14/2022. "
        "G.O. No. AB/874 dated 7th July 2024. Section 37(b)."
        for i in range(count)
    )
    binding = ("1" * 64, "2" * 64, 1, sha256(text.encode()).hexdigest())
    page = dict(zip(("document_id", "revision_id", "physical_page", "text_sha256"), binding))
    page.update(text=text, extraction_status="extracted_unverified")
    for _ in range(3):
        bilingual_mentions(page, expected_binding=binding)
    samples = []
    for _ in range(11):
        begin = process_time_ns()
        observations = bilingual_mentions(page, expected_binding=binding)
        samples.append((process_time_ns() - begin) / 1e6)
    canonical = json.dumps(observations, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    stats = {"samples_cpu_ms":samples, "median_cpu_ms":statistics.median(samples),
             "population_sd_cpu_ms":statistics.pstdev(samples), "count":len(observations),
             "sha256":sha256(canonical).hexdigest(), "page_codepoints":len(text)}
    if count == SIZES[-1]:
        profiler = cProfile.Profile()
        profiler.runcall(bilingual_mentions, page, expected_binding=binding)
        sorted_stats = sorted(pstats.Stats(profiler).stats.items(), key=lambda x: -x[1][3])
        stats["profile_top_cumulative"] = [
            [Path(f).name, symbol, line, calls[1], calls[2], calls[3]]
            for (f, line, symbol), calls in sorted_stats[:12]
        ]
    PROFILES[count] = stats

print(json.dumps(PROFILES, ensure_ascii=False, indent=2))
