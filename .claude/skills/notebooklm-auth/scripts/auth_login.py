#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NotebookLM Auto-Login Script

Automates the process of logging into Google NotebookLM and extracting authentication cookies.
This script opens a browser using persistent context, navigates to NotebookLM, waits for user to complete authentication,
then automatically saves cookies to storage_state.json for use by notebooklm-py.

This is the final working version that uses launch_persistent_context() to correctly save all cookie attributes.
"""

import asyncio
import sys
from pathlib import Path


async def main():
    """Main authentication workflow"""
    storage_path = Path.home() / ".notebooklm" / "storage_state.json"
    storage_path.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print("  NotebookLM Auto-Login Tool")
    print("=" * 70)
    print()
    print("This tool will:")
    print("  1. Open a browser")
    print("  2. Navigate to NotebookLM")
    print("  3. Wait for you to complete Google authentication")
    print("  4. Automatically save cookies when you close the browser")
    print()
    print("You only need to:")
    print("  - Log in with your Google account in the browser")
    print("  - Wait for NotebookLM main interface to load")
    print("  - Confirm you see notebook list")
    print("  - Stay on main page for 10-15 seconds")
    print("  - Close the browser window when done")
    print()
    print("The rest is fully automated!")
    print()

    try:
        from playwright.async_api import async_playwright

        print("Launching browser...")

        async with async_playwright() as p:
            # Use persistent context - this correctly saves all cookie attributes
            browser = await p.chromium.launch_persistent_context(
                user_data_dir=str(Path.home() / ".notebooklm" / "browser_profile"),
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-infobars',
                ]
            )

            # Ensure we have at least one page
            if len(browser.contexts) == 0 or len(browser.contexts[0].pages) == 0:
                context = browser
                page = await context.new_page()
            else:
                context = browser.contexts[0]
                page = context.pages[0]

            print("Navigating to NotebookLM...")
            await page.goto("https://notebooklm.google.com", wait_until="networkidle")

            print()
            print("=" * 70)
            print("  Please Complete Login in Browser")
            print("=" * 70)
            print()
            print("In the browser window:")
            print("  1. If you see Google login page, enter your account and password")
            print("  2. Complete 2FA verification if prompted")
            print("  3. Wait for automatic redirect to NotebookLM main interface")
            print("  4. Confirm you see notebook list or 'Create notebook' button")
            print("  5. Stay on main page for 10-15 seconds")
            print()
            print("Then CLOSE the browser window when done")
            print()

            # Wait for browser to close or user to press Ctrl+C
            try:
                # Monitor page, wait for user to complete login
                for i in range(150):  # Wait up to 5 minutes
                    await asyncio.sleep(2)

                    # Check URL
                    current_url = page.url
                    if 'notebooklm.google.com' in current_url and 'accounts.google.com' not in current_url:
                        if i % 10 == 0 and i > 0:
                            print(f"[{i*2}s] On NotebookLM homepage, continuing to wait...")

                    # Check if browser has been closed
                    if len(browser.contexts) == 0:
                        print()
                        print("Browser closed")
                        break

                print()
                print("Saving authentication state...")

            except KeyboardInterrupt:
                print()
                print("User interrupted")

            finally:
                # Save storage state
                try:
                    await context.storage_state(path=storage_path)
                    print(f"[OK] Authentication saved successfully")
                    print(f"    Location: {storage_path}")

                    # Validate critical cookies
                    import json
                    with open(storage_path, 'r', encoding='utf-8') as f:
                        storage_data = json.load(f)

                    cookies = storage_data.get("cookies", [])
                    sid_cookies = [c for c in cookies if c.get("name") == "SID" and ".google.com" in c.get("domain", "")]
                    if sid_cookies:
                        print("[OK] Successfully obtained Google SID cookie")
                    else:
                        print("[!] SID cookie not found - authentication may have failed")

                except Exception as e:
                    print(f"[!] Failed to save state: {e}")

                try:
                    await browser.close()
                except:
                    pass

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
