# AI-14 Playwright Image Collector — GT-011 Pilot

GitHub Actions starter project for collecting publicly visible product images from a 1688 product detail page.

## Run
1. Open Actions → AI-14 GT-011 Image Collection → Run workflow.
2. Keep product number GT-011 and the default URL, or enter another public 1688 product URL.
3. Download the `ai14-gt011-image-collection` artifact after the run.

## Local run
```bash
pip install -r requirements.txt
playwright install chromium
python scripts/collect_images.py --product-no GT-011 --url "https://detail.1688.com/offer/680006417994.html" --out output
```

## Limitations
This collector does not bypass login, CAPTCHA, anti-bot protections, or other access restrictions. If the page blocks automation, it records the reason. Image candidates and downloaded files must be visually checked before catalog use. It records original URLs and downloaded dimensions/bytes where available; it does not assume every image URL is a high-resolution original.
