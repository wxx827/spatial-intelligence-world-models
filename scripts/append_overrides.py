import yaml, pathlib
ROOT=pathlib.Path(r"C:\Users\wjx\Desktop\世界模型")
f=ROOT/"config"/"manual_overrides.yaml"

NEW=[
 ("doi:10.1111/j.1751-228x.2010.01089.x","education/pedagogy","Early Education for Spatial Intelligence: Why, What, and How","10.1111/j.1751-228x.2010.01089.x"),
 ("doi:10.1080/10095020.2013.772802","urban-planning/smart-city","SMART Cities: The need for spatial intelligence","10.1080/10095020.2013.772802"),
 ("doi:10.1007/s10940-010-9126-2","criminology/risk-terrain","Risk Clusters, Hotspots, and Spatial Intelligence: Risk Terrain Modeling as an Algorithm for Police Resource Allocation Strategies","10.1007/s10940-010-9126-2"),
 ("doi:10.1590/1413-81232021265.02312021","epidemiology/public-health","National COVID-19 vaccination plan: using artificial spatial intelligence to overcome challenges in Brazil.","10.1590/1413-81232021265.02312021"),
 ("doi:10.1080/10095020.2020.1718001","GIS/remote-sensing","Advances of geo-spatial intelligence at LIESMARS","10.1080/10095020.2020.1718001"),
 ("doi:10.3791/53327","neuroscience/psychology (EEG human spatial-intelligence tasks)","Utilizing Electroencephalography Measurements for Comparison of Task-Specific Neural Efficiencies: Spatial Intelligence Tasks.","10.3791/53327"),
 ("doi:10.17478/jegys.613987","education/pedagogy","The Effectiveness of Outdoor Learning in Improving Spatial Intelligence","10.17478/jegys.613987"),
 ("doi:10.1145/2820783.2820882","GIS/geospatial-analytics-platform","PlanetSense: a real-time streaming and spatio-temporal analytics platform for gathering geo-spatial intelligence from open source data","10.1145/2820783.2820882"),
]

# check existing ids to avoid dupes
doc=yaml.safe_load(f.read_text(encoding="utf-8")) or {}
existing={e.get("catalog_id") for e in doc.get("manual_rejects",[]) if isinstance(e,dict)}

def q(s):
    # JSON-style double-quote is valid YAML and safely escapes special chars
    import json
    return json.dumps(s, ensure_ascii=False)

lines=["","# --- title-only 'spatial intelligence' cross-domain false positives (audit 2026-07) ---"]
added=0
for cid,reason,title,doi in NEW:
    if cid in existing:
        print("skip (already present):",cid); continue
    lines.append(f"- catalog_id: {cid}")
    lines.append(f"  reason: {q(reason)}")
    lines.append(f"  title: {q(title)}")
    lines.append(f"  doi: {q(doi)}")
    added+=1

with f.open("a",encoding="utf-8") as h:
    h.write("\n".join(lines)+"\n")

# validate
doc2=yaml.safe_load(f.read_text(encoding="utf-8"))
print(f"appended {added} entries; total manual_rejects now: {len(doc2['manual_rejects'])}")
