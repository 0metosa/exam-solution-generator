from playwright.sync_api import sync_playwright
import time

print("Starting Playwright with system Chrome...")

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=False,
        channel="chrome",
        args=["--disable-blink-features=AutomationControlled"]
    )
    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    
    print("\n=== Step 1: Navigate to zujuan.xkw.com ===")
    try:
        page.goto("https://zujuan.xkw.com/", wait_until="networkidle", timeout=30000)
    except Exception as e:
        print(f"Navigation timeout/error (may be normal): {e}")
    
    time.sleep(3)
    title = page.title()
    print(f"Page title: {title}")
    
    body_text = page.inner_text("body")
    
    if "check" in body_text.lower() and ("parm_0" in body_text or "hash32" in body_text):
        print("BLOCKED: Still getting JS challenge page!")
        print("The JS challenge was detected in the body.")
    elif "组卷" in body_text or "学科网" in body_text or "zujuan" in body_text.lower():
        print("PASSED: Got real page content!")
    else:
        print(f"UNCERTAIN: Unknown page state")
    
    print(f"\nBody preview (first 800 chars):")
    print(body_text[:800])
    
    page.screenshot(path="C:/Users/Lenovo/projects/exam-parser/zujuan_test.png")
    print("\nScreenshot saved.")
    
    # Check for key elements
    login_btn = page.query_selector("text=登录")
    print(f"Login button: {'FOUND' if login_btn else 'NOT FOUND'}")
    
    search_inputs = page.query_selector_all("input")
    print(f"Input elements found: {len(search_inputs)}")
    for inp in search_inputs[:5]:
        ph = inp.get_attribute("placeholder")
        tp = inp.get_attribute("type")
        print(f"  Input: type={tp}, placeholder={ph}")
    
    browser.close()
    print("\nDone.")
