import argparse, json, subprocess, sys, time
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--products-file",required=True)
    ap.add_argument("--out",default="batch_output")
    args=ap.parse_args()
    rows=[]
    for line in Path(args.products_file).read_text(encoding="utf-8").splitlines():
        line=line.strip()
        if not line or line.startswith("#"): continue
        parts=line.split("|",1)
        if len(parts)!=2: rows.append({"line":line,"status":"invalid_format"}); continue
        sku,url=parts[0].strip(),parts[1].strip()
        if not sku.startswith("GT-") or "1688.com" not in url.lower():
            rows.append({"product_no":sku,"url":url,"status":"invalid_input"}); continue
        dest=Path(args.out)/sku
        cmd=[sys.executable,"scripts/collect_images.py","--product-no",sku,"--url",url,"--out",str(dest)]
        run=subprocess.run(cmd,text=True,capture_output=True)
        manifest=dest/"manifest.json"
        if manifest.exists():
            data=json.loads(manifest.read_text(encoding="utf-8"))
            rows.append({"product_no":sku,"url":url,"status":"collected" if data.get("downloaded_images",0)>0 else "blocked_or_empty",
                         "downloaded_images":data.get("downloaded_images",0),"image_candidates":data.get("image_candidates",0),
                         "blocked_reason":data.get("blocked_reason"),"page_title":data.get("page_title")})
        else:
            rows.append({"product_no":sku,"url":url,"status":"collector_error","stderr":run.stderr[-1000:]})
        time.sleep(2)
    summary={"products_submitted":len(rows),"products_with_images":sum(x.get("downloaded_images",0)>0 for x in rows),
             "total_downloaded_images":sum(x.get("downloaded_images",0) for x in rows),"results":rows}
    Path(args.out).mkdir(parents=True,exist_ok=True)
    (Path(args.out)/"batch_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
