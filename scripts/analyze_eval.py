import glob
import json
import statistics
import sys

path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob("eval/results/*.json"))[-1]
print("Using", path)
data = json.load(open(path, encoding="utf-8"))
rows = [r for r in data["results"] if not r.get("skipped")]


def top(r):
    scores = [s.get("score") for s in r["retrieved_sources"] if s.get("score") is not None]
    return max(scores) if scores else 0.0


ans = [top(r) for r in rows if r["answerable"]]
una = [top(r) for r in rows if not r["answerable"]]


def summ(name, xs):
    xs = sorted(xs)
    print(f"{name}: n={len(xs)} min={xs[0]:.3f} median={statistics.median(xs):.3f} max={xs[-1]:.3f}")


summ("Answerable top score  ", ans)
summ("Unanswerable top score", una)

print("\nthreshold  false_no_answer  wrong_answer")
for i in range(20, 85, 5):
    t = i / 100
    fna = sum(1 for x in ans if x < t)
    wa = sum(1 for x in una if x >= t)
    print(f"{t:>9.2f}  {fna:>6}/{len(ans)}        {wa:>5}/{len(una)}")

print("\nSource misses:")
for r in rows:
    if r["answerable"] and not r["source_hit"]:
        got = sorted({s.get("source") for s in r["retrieved_sources"]})
        print(f"{r['id']}: {r['question']}\n   expected={r['expected_source']}\n   got={got}")

print("\nLocation misses (source found, page/section not):")
for r in rows:
    if r["answerable"] and r["source_hit"] and not r["location_hit"]:
        locs = [
            str(s.get("section") or s.get("page") or "-")[:45]
            for s in r["retrieved_sources"]
            if s.get("source") == r["expected_source"]
        ]
        print(f"{r['id']} expected={r['expected_page_or_section']!r} got={locs}")