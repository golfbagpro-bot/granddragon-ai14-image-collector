import hashlib, json, re, time
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT=Path("sources")
OUT=Path("cdn_smoke_test")
OUT.mkdir(exist_ok=True)
rows=[]
for f in sorted(ROOT.glob("GT-*-image-urls.txt")):
    sku=f.stem.replace("-image-urls","")
    for raw in f.read_text(encoding="utf-8").splitlines():
        url=raw.strip()
        if not url or url.startswith("#"): continue
        rec={"product_no":sku,"url":url}
        try:
            r=requests.get(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://detail.1688.com/"},timeout=25)
            ctype=r.headers.get("Content-Type","")
            if r.status_code==200 and ctype.startswith("image/") and len(r.content)>2048:
                ext=".webp" if "webp" in ctype else (".png" if "png" in ctype else ".jpg")
                digest=hashlib.sha256(r.content).hexdigest()
                dest=OUT/sku/(digest+ext); dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(r.content)
                rec.update(status="downloaded",bytes=len(r.content),content_type=ctype,sha256=digest,path=str(dest))
            else:
                rec.update(status="failed",http_status=r.status_code,content_type=ctype,bytes=len(r.content))
        except Exception as e: rec.update(status="error",error=str(e))
        rows.append(rec)
        time.sleep(.25)
summary={"tested_urls":len(rows),"downloaded":sum(x["status"]=="downloaded" for x in rows),"failed":sum(x["status"]!="downloaded" for x in rows),"results":rows}
(OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({k:v for k,v in summary.items() if k!="results"},ensure_ascii=False))
