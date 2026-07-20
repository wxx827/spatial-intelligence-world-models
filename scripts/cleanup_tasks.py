"""Task 1 (remove cross-domain noise) + Task 2 (fix category drift) applied
directly to the published artifact site/data/papers.json.

Rationale: site/data/papers.json is the curated published corpus (1047 rec,
12 topics) and is intentionally OUT OF SYNC with data/catalog.sqlite (accepted
= 1000, only the 6 config topics). Running `build-site` would overwrite it with
a 6-topic / 1000-record set and drop the video_prediction_generation and
spatial_intelligence topics, so we edit the artifact directly and also record
the rejects in config/manual_overrides.yaml (durable reject list).
"""
import json, pathlib, collections, shutil, datetime

ROOT = pathlib.Path(r"C:\Users\wjx\Desktop\世界模型")
PJ = ROOT / "site" / "data" / "papers.json"

# --- confirmed removals (id -> (title, reason)) ---
REMOVE = {
    "doi:10.1111/j.1751-228x.2010.01089.x": "education/pedagogy (early education, human spatial ability)",
    "doi:10.1080/10095020.2013.772802":     "urban planning (smart cities policy)",
    "doi:10.1007/s10940-010-9126-2":        "criminology (risk-terrain modeling / police resource allocation)",
    "doi:10.1590/1413-81232021265.02312021":"epidemiology / public health (COVID-19 vaccination logistics)",
    "doi:10.1080/10095020.2020.1718001":    "GIS / remote sensing (geo-spatial information science lab overview)",
    "doi:10.3791/53327":                    "neuroscience/psychology (EEG measurement of human spatial-intelligence tasks)",
    "doi:10.17478/jegys.613987":            "education/pedagogy (outdoor learning to improve human spatial intelligence)",
    "doi:10.1145/2820783.2820882":          "GIS / geospatial analytics platform (sensor-web streaming, not AI world model)",
}

pj = json.loads(PJ.read_text(encoding="utf-8"))
papers = pj["papers"]

# backup
stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
backup = PJ.with_suffix(f".json.bak_{stamp}")
shutil.copy2(PJ, backup)
print(f"[backup] {backup.name}")

# ---------- TASK 1 ----------
removed_log = []
deleted_pdfs = []
kept = []
for p in papers:
    sid = p["stable_id"]
    if sid in REMOVE:
        pdf = p.get("pdf_path")
        pdf_deleted = False
        if pdf:
            fp = ROOT / pdf
            if fp.exists():
                fp.unlink()
                pdf_deleted = True
                deleted_pdfs.append(pdf)
        removed_log.append((sid, p["title"], REMOVE[sid], bool(pdf), pdf_deleted))
    else:
        kept.append(p)
papers = kept
pj["papers"] = papers

# prune any edges referencing removed ids (defensive; currently 0)
before_edges = len(pj.get("edges", []))
pj["edges"] = [e for e in pj.get("edges", [])
               if e.get("source_id") not in REMOVE and e.get("target_id") not in REMOVE]
pruned_edges = before_edges - len(pj["edges"])

print("\n=== TASK 1: removed records ===")
for sid, title, reason, had_pdf, pdf_del in removed_log:
    print(f"  - {sid} | pdf={'yes' if had_pdf else 'no'} | pdf_deleted={pdf_del} | {reason}\n      {title}")
print(f"  removed {len(removed_log)} records; deleted {len(deleted_pdfs)} PDF file(s); pruned {pruned_edges} edges")

# ---------- TASK 2 ----------
def folder_of(p):
    pp = p.get("pdf_path")
    if not pp:
        return None
    parts = pp.replace("\\", "/").split("/")
    if len(parts) >= 2 and parts[0] == "papers":
        return parts[1]
    return None

before_cat = collections.Counter(p.get("category") for p in papers)
changed = 0
for p in papers:
    f = folder_of(p)
    if f and p.get("category") != f:
        p["category"] = f
        changed += 1
after_cat = collections.Counter(p.get("category") for p in papers)

# verify
mism = [p for p in papers if p.get("pdf_path") and folder_of(p) != p.get("category")]

pj["papers"] = papers
PJ.write_text(json.dumps(pj, ensure_ascii=False), encoding="utf-8")

print("\n=== TASK 2: category recategorized to pdf folder ===")
print(f"  records recategorized: {changed}")
print(f"  remaining folder/category mismatches (with pdf_path): {len(mism)}")

topics = list(pj["topic_labels"].keys())
print("\n=== per-topic record counts (papers.json category) BEFORE -> AFTER ===")
allcats = sorted(set(before_cat) | set(after_cat) | set(topics))
for c in allcats:
    print(f"  {c:32s} {before_cat.get(c,0):4d} -> {after_cat.get(c,0):4d}")

# save logs for summary
(ROOT/"reports"/"cleanup_removed.log").write_text(
    "removed_id\thad_pdf\tpdf_deleted\treason\ttitle\n" +
    "\n".join(f"{sid}\t{hp}\t{pd}\t{r}\t{t}" for sid,t,r,hp,pd in removed_log),
    encoding="utf-8")
print("\n[log] reports/cleanup_removed.log written")
