import json, pathlib, collections
ROOT=pathlib.Path(r"C:\Users\wjx\Desktop\世界模型")
P=ROOT/"site"/"data"/"papers.json"
# 1. valid JSON + keys
pj=json.loads(P.read_text(encoding="utf-8"))
expected={"papers","supplemental","resources","edges","topic_labels"}
print("valid JSON: True")
print("keys present:", expected.issubset(pj.keys()), "->", sorted(pj.keys()))
papers=pj["papers"]
print("counts: papers",len(papers),"supplemental",len(pj["supplemental"]),
      "resources",len(pj["resources"]),"edges",len(pj["edges"]),
      "topic_labels",len(pj["topic_labels"]))
# 2. mismatches
def folder_of(p):
    pp=p.get("pdf_path")
    if not pp: return None
    parts=pp.replace("\\","/").split("/")
    return parts[1] if len(parts)>=2 and parts[0]=="papers" else None
mism=[p for p in papers if p.get("pdf_path") and folder_of(p)!=p.get("category")]
print("folder/category mismatches (with pdf_path):", len(mism))
# 3. removed ids gone
rm={"doi:10.1111/j.1751-228x.2010.01089.x","doi:10.1080/10095020.2013.772802","doi:10.1007/s10940-010-9126-2","doi:10.1590/1413-81232021265.02312021","doi:10.1080/10095020.2020.1718001","doi:10.3791/53327","doi:10.17478/jegys.613987","doi:10.1145/2820783.2820882"}
still=[p for p in papers if p["stable_id"] in rm]
print("removed ids still present:", len(still))
# 4. topics with disk pdfs must have nonzero records
disk={}
for d in sorted((ROOT/"papers").iterdir()):
    if d.is_dir(): disk[d.name]=len(list(d.glob("*.pdf")))
cat=collections.Counter(p.get("category") for p in papers)
empty=[t for t,n in disk.items() if n>0 and cat.get(t,0)==0]
print("populated-folder topics with ZERO records:", empty)
print("total disk pdfs:", sum(disk.values()))
print("records with pdf_path:", sum(1 for p in papers if p.get("pdf_path")))
# 5. all pdf_path files exist
missing=[p["pdf_path"] for p in papers if p.get("pdf_path") and not (ROOT/p["pdf_path"]).exists()]
print("pdf_path -> missing file:", len(missing))
# 6. report file first lines clean
rep=(ROOT/"reports"/"collection_report.md").read_text(encoding="utf-8").splitlines()
print("\nreport head:")
for l in rep[:9]: print("  "+l)
