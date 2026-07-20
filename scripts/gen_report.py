"""Regenerate reports/collection_report.md so its numbers reflect the CURRENT
published corpus (site/data/papers.json, post-cleanup) plus the actual PDF
files on disk.

We do NOT run `world-paper-miner report` because that command describes the
whole 8718-record catalog DB (which is intentionally out of sync with the
curated 1039-record papers.json) and would not reflect the Task-1/Task-2
cleanup applied to the artifact.
"""
import json, pathlib, collections, datetime

ROOT = pathlib.Path(r"C:\Users\wjx\Desktop\世界模型")
pj = json.loads((ROOT/"site"/"data"/"papers.json").read_text(encoding="utf-8"))
papers = pj["papers"]
supp = pj["supplemental"]
topic_labels = pj["topic_labels"]

# disk pdf inventory
papers_dir = ROOT/"papers"
disk_counts = {}
total_disk = 0
for d in sorted(papers_dir.iterdir()):
    if d.is_dir():
        n = len(list(d.glob("*.pdf")))
        disk_counts[d.name] = n
        total_disk += n

with_pdf = [p for p in papers if p.get("pdf_path")]
no_pdf = [p for p in papers if not p.get("pdf_path")]
cat = collections.Counter(p.get("category") for p in papers)
status = collections.Counter(p.get("status") for p in papers)
years = collections.Counter(str(p.get("year") or "unknown") for p in papers)
sources = collections.Counter(p.get("source") for p in papers)
hashes = {p.get("pdf_sha256") for p in with_pdf if p.get("pdf_sha256")}

def bullets(counter, limit=None):
    return "\n".join(f"- {k}: {v}" for k,v in counter.most_common(limit)) or "- none"

# per-topic table: json record count vs disk pdf count
topic_lines = []
for t in topic_labels:
    topic_lines.append(f"- {t}: records {cat.get(t,0)} | disk PDFs {disk_counts.get(t,0)}")
# any disk folders not in topic_labels
for t in disk_counts:
    if t not in topic_labels:
        topic_lines.append(f"- {t} (not in topic_labels): records {cat.get(t,0)} | disk PDFs {disk_counts.get(t,0)}")

today = datetime.date.today().isoformat()
content = f"""# World-model paper collection report

*Regenerated {today} from `site/data/papers.json` (published corpus) and the PDF
files on disk after the cross-domain cleanup (Task 1) and folder-based
recategorization (Task 2). Numbers describe the published/website corpus, not
the full discovery catalog in `data/catalog.sqlite`.*

## Summary
- Published records (papers.json): {len(papers)}
- Accepted: {status.get("accepted", 0)}
- Records with local PDF: {len(with_pdf)}
- Metadata-only records (no PDF): {len(no_pdf)}
- PDF files on disk (papers/**/*.pdf): {total_disk}
- Unique PDF sha256 hashes: {len(hashes)}
- Recent important papers with metadata-only links (supplemental): {len(supp)}

## Records and PDFs per topic
{chr(10).join(topic_lines)}

## Categories (papers.json record counts)
{bullets(cat)}

## Status
{bullets(status)}

## Sources
{bullets(sources)}

## Publication years
{bullets(years, 20)}

## Notes
- `category` is aligned to the folder each PDF physically lives in
  (`papers/<topic>/`); 0 folder/category mismatches remain for records with a PDF.
- 8 cross-domain "spatial intelligence" false positives were removed in this pass
  (education, urban planning, criminology, epidemiology, GIS/remote sensing,
  neuroscience); they are recorded in `config/manual_overrides.yaml`. 1 had a
  local PDF, which was deleted; see `reports/cleanup_removed.log`.
- Metadata-only records keep their existing category (no PDF to anchor a folder).
- The collector never attempts to bypass authentication, paywalls, or access controls.
"""
out = ROOT/"reports"/"collection_report.md"
out.write_text(content, encoding="utf-8")
print(content)
print("total records:", len(papers), "| disk pdfs:", total_disk, "| with_pdf:", len(with_pdf))
