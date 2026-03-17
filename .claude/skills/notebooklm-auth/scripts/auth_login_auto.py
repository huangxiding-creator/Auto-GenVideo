#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NotebookLM Auto-Login Script - Non-interactive Version
Uses signal file instead of input() for automation.
"""

import asyncio
import sys
import json
from pathlib import Path


async def main():
    """Main authentication workflow"""
    print("=" * 70)
    print("  NotebookLM Auto-Login Tool")
    print("=" * 70)
    print()
    print("This tool will:")
    print("  1. Open a browser")
    print("  2. Navigate to NotebookLM")
    print("  3. Wait for you to complete Google authentication")
    print("  4. Automatically save cookies")
    print()
    print("INSTRUCTIONS:")
    print("  1. Enter your Google account and password in the browser")
    print("  2. Wait for NotebookLM main interface to load")
    print("  3. Confirm you see notebook list")
    print("  4. Stay on main page for 5-10 seconds")
    print("  5. Create a file: C:\\Users\\huang\\done.txt (empty file)")
    print()

    # Signal file path
    signal_file = Path("C:/Users/huang/done.txt")

    # Remove old signal file if exists
    if signal_file.exists():
        signal_file.unlink()

    try:
        from playwright.async_api import async_playwright

        # Determine storage path
        storage_path = Path.home() / ".notebooklm" / "storage_state.json"
        storage_path.parent.mkdir(parents=True, exist_ok=True)

        print("Launching browser...")

        async with async_playwright() as p:
            # Launch browser with optimized settings
            browser = await p.chromium.launch(
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-infobars',
                    '--no-first-run',
                    '--no-default-browser-check',
                    '--disable-dev-shm-usage',
                ]
            )

            # Create context
            context = await browser.new_context(
                viewport={'width': 1280, 'height': 720},
                locale='zh-CN',
            )

            # Create page and navigate
            page = await context.new_page()

            print("Navigating to NotebookLM...")
            await page.goto("https://notebooklm.google.com", wait_until="domcontentloaded", timeout=30000)

            print()
            print("=" * 70)
            print("  Browser is OPEN - Please Complete Login")
            print("=" * 70)
            print()
            print("WAITING for you to complete login...")
            print(f"When done, create this file: {signal_file}")
            print()

            # Wait for signal file (max 5 minutes)
            timeout = 300
            elapsed = 0
            while not signal_file.exists() and elapsed < timeout:
                await asyncio.sleep(2)
                elapsed += 2
                if elapsed % 30 == 0:
                    print(f"Waiting... ({elapsed}s elapsed)")

            if signal_file.exists():
                print()
                print("Signal detected! Saving cookies...")

                # Extract all cookies
                cookies = await context.cookies()

                # Save to storage_state.json
                storage_data = {
                    "cookies": cookies,
                    "origins": []
                }

                with open(storage_path, "w", encoding="utf-8") as f:
                    json.dump(storage_data, f, indent=2, ensure_ascii=False)

                print(f"[OK] Automatically saved {len(cookies)} cookies")
                print(f"    Location: {storage_path}")

                # Validate critical cookies
                sid_cookies = [c for c in cookies if c.get("name") == "SID" and ".google.com" in c.get("domain", "")]
                if sid_cookies:
                    print("[OK] Successfully obtained Google SID cookie")
                else:
                    print("[!] SID cookie not found - authentication may have failed")

                # Remove signal file
                signal_file.unlink()

                # Cleanup
                await context.close()
                await browser.close()

                print()
                print("=" * 70)
                print("  Complete!")
                print("=" * 70)
                print()
                print("Authentication information has been saved!")
                print()
                print("Next steps:")
                print("  1. Verify authentication: python run.py --test-auth")
                print("  2. Run your project: python run.py")
                print()
            else:
                print()
                print("[!] Timeout - no signal detected")
                print("    Please run the script again")
                await context.close()
                await browser.close()
                return 1

    except ImportError:
        print()
        print("[X] Error: Playwright not installed")
        print()
        print("Please run the following commands:")
        print("  pip install playwright")
        print("  playwright install chromium")
        print()
        return 1

    except Exception as e:
        print()
        print(f"[X] Error: {e}")
        print()
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\nUser interrupted")
        sys.exit(130)
