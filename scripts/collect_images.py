import argparse, hashlib, json, re, time
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag
import requests
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

EXT = re.compile(r"\.(?:jpe?g|png|webp|gif|bmp|avif)(?:[?#]|$)", re.I)
SKIP = re.compile(r"(logo|icon|avatar|qrcode|sprite|banner|adservice)", re.I)

def normalize(raw, base):
    if not raw or raw.startswith(("data:", "blob:", "javascript:")):
        return None
    url = urljoin(base, raw.strip().strip('"').strip("'"))
    url, _ = urldefrag(url)
    return url if url.startswith(("http://", "https://")) else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--product-no", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", default="output")
    a = ap.parse_args()
    if "1688.com" not in urlparse(a.url).netloc.lower():
        raise SystemExit("Only 1688.com product URLs are accepted.")
    out = Path(a.out); images = out / "images"; images.mkdir(parents=True, exist_ok=True)
    records, seen, hashes = [], set(), set()
    title, final_url, status, blocked = "", a.url, "unknown", None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1100})
        page = context.new_page()
        try:
            response = page.goto(a.url, wait_until="domcontentloaded", timeout=60000)
            if response: status = response.status
            page.wait_for_timeout(5000)
            for y in range(0, 7000, 850):
                page.evaluate("(y) => window.scrollTo(0, y)", y)
                page.wait_for_timeout(800)
            page.evaluate("window.scrollTo(0, 0)")
            title, final_url = page.title(), page.url
            body = (page.locator("body").inner_text(timeout=10000) or "")[:10000]
            login_hosts = ("login.taobao.com", "login.1688.com")
            final_host = urlparse(final_url).netloc.lower()
            denied_page = "punish" in final_url.lower() or re.search(r"(access denied|访问被拒绝|当前访问存在风险)", title + " " + body, re.I)
            if any(host in final_host for host in login_hosts) or re.search(r"(验证码|安全验证|滑动验证|captcha|verify you are human|登录后查看|扫码登录|密码登录)", body, re.I):
                blocked = "1688 redirected to a sign-in or verification page; no bypass attempted. Product images were not collected."
            elif denied_page:
                blocked = "1688 anti-bot/access-denied page detected; no bypass attempted. Product images were not collected."
            else:
                found = page.evaluate("""() => {
                  const a=[]; const add=(u,source,alt='')=>{if(u)a.push({url:u,source,alt})};
                  for(const e of document.querySelectorAll('img')){
                    add(e.currentSrc,'currentSrc',e.alt||''); add(e.src,'src',e.alt||'');
                    for(const k of ['data-src','data-lazy-src','data-original','data-ks-lazyload','data-img']) add(e.getAttribute(k),k,e.alt||'');
                    const ss=e.getAttribute('srcset'); if(ss) for(const x of ss.split(',')) add(x.trim().split(/\s+/)[0],'srcset',e.alt||'');
                  }
                  for(const e of document.querySelectorAll('*')){
                    const bg=getComputedStyle(e).backgroundImage;
                    if(bg&&bg!=='none') for(const m of bg.matchAll(/url\(["']?(.*?)["']?\)/g)) add(m[1],'backgroundImage','');
                  } return a;
                }""")
                for item in found:
                    url = normalize(item.get("url"), final_url)
                    if not url or url in seen or SKIP.search(url + " " + item.get("alt","")): continue
                    seen.add(url)
                    likely = bool(EXT.search(urlparse(url).path) or "img" in url.lower())
                    records.append({"url":url,"source":item.get("source"),"alt":item.get("alt",""),
                                    "likely_image":likely,"download_status":"not_attempted"})
                index = 0
                for rec in [r for r in records if r["likely_image"]][:120]:
                    try:
                        resp = context.request.get(rec["url"], timeout=20000)
                        if not resp.ok:
                            rec["download_status"] = f"http_{resp.status}"; continue
                        data, ctype = resp.body(), (resp.headers.get("content-type") or "").lower()
                        if not (ctype.startswith("image/") or data.startswith((b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF"))):
                            rec["download_status"] = "not_image_response"; continue
                        digest = hashlib.sha256(data).hexdigest()
                        if digest in hashes:
                            rec["download_status"] = "duplicate_content"; continue
                        hashes.add(digest); index += 1
                        ext = ".jpg"
                        if "png" in ctype or data.startswith(b"\x89PNG"): ext = ".png"
                        elif "webp" in ctype or data[8:12] == b"WEBP": ext = ".webp"
                        elif "gif" in ctype or data.startswith(b"GIF8"): ext = ".gif"
                        path = images / f"{a.product_no}_{index:03d}_{digest[:10]}{ext}"
                        path.write_bytes(data)
                        rec.update(download_status="downloaded", file=str(path), bytes=len(data), sha256=digest)
                    except Exception as e:
                        rec.update(download_status="error", error=str(e)[:200])
        except PlaywrightTimeoutError:
            blocked = "Navigation timed out; page may be slow or restrict automation."
        except Exception as e:
            blocked = str(e)[:400]
        finally:
            context.close(); browser.close()
    # Engine B: ordinary public HTTP/HTML parsing. This does not bypass login or anti-bot controls.
    # Also accepts publicly exposed image URLs independently verified from the listing page.
    source_file = Path("sources") / f"{a.product_no}-image-urls.txt"
    fallback_urls = []
    if source_file.exists():
        fallback_urls.extend(line.strip() for line in source_file.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#"))
    try:
        http = requests.get(a.url, headers={"User-Agent":"Mozilla/5.0 (compatible; AI14 product image collector)"}, timeout=25)
        if http.ok and "1688.com" in urlparse(http.url).netloc.lower():
            final_url = http.url
            html = http.text
            # Collect only image-host URLs from public page HTML; skip tiny UI assets.
            for raw in re.findall(r'https?:\\?/\\?/[^\\s\\\"\'<>]+', html):
                raw = raw.replace("\\\\/", "/").rstrip("),;")
                if ("alicdn.com" in raw or "1688.com" in raw) and EXT.search(raw) and not SKIP.search(raw):
                    fallback_urls.append(raw)
        elif http.status_code in (401,403,429):
            blocked = (blocked or "") + f" HTTP fallback returned {http.status_code}; no access-control bypass attempted."
    except Exception as e:
        blocked = (blocked or "") + f" HTTP fallback error: {str(e)[:180]}"

    existing = {r["url"] for r in records}
    for raw in fallback_urls:
        url = normalize(raw, a.url)
        if not url or url in existing or SKIP.search(url):
            continue
        existing.add(url)
        records.append({"url":url,"source":"http_html_or_verified_public_image_url","alt":"",
                        "likely_image":True,"download_status":"not_attempted"})

    # Shared downloader for fallback candidates; browser downloads already collected remain deduplicated.
    next_index = sum(1 for r in records if r.get("download_status") == "downloaded")
    for rec in [r for r in records if r.get("download_status") == "not_attempted" and r.get("likely_image")][:120]:
        try:
            response = requests.get(rec["url"], headers={"User-Agent":"Mozilla/5.0","Referer":a.url}, timeout=25)
            ctype = (response.headers.get("content-type") or "").lower()
            data = response.content
            if response.status_code != 200 or not (ctype.startswith("image/") or data.startswith((b"\\xff\\xd8\\xff",b"\\x89PNG",b"GIF8",b"RIFF"))):
                rec["download_status"] = f"http_{response.status_code}_or_not_image"
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in hashes:
                rec["download_status"] = "duplicate_content"
                continue
            hashes.add(digest); next_index += 1
            ext = ".jpg"
            if "png" in ctype or data.startswith(b"\\x89PNG"): ext = ".png"
            elif "webp" in ctype or data[8:12] == b"WEBP": ext = ".webp"
            elif "gif" in ctype or data.startswith(b"GIF8"): ext = ".gif"
            path = images / f"{a.product_no}_{next_index:03d}_{digest[:10]}{ext}"
            path.write_bytes(data)
            rec.update(download_status="downloaded",file=str(path),bytes=len(data),sha256=digest)
        except Exception as e:
            rec.update(download_status="error",error=str(e)[:200])

    manifest = {"product_no":a.product_no,"requested_url":a.url,"final_url":final_url,
                "page_title":title,"http_status":status,"collected_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
                "blocked_reason":blocked,"image_candidates":len(records),
                "downloaded_images":sum(r["download_status"]=="downloaded" for r in records),"records":records}
    out.mkdir(exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:manifest[k] for k in ("product_no","page_title","http_status","blocked_reason","image_candidates","downloaded_images")},ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
