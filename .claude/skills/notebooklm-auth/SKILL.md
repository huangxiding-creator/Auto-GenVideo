---
name: notebooklm-auth
description: Auto-login helper for Google NotebookLM. Opens browser using persistent context, navigates to NotebookLM, waits for user to complete Google authentication, then automatically extracts and saves authentication cookies to storage_state.json. Use when user needs to authenticate with NotebookLM API, set up notebooklm-py for the first time, or refresh expired authentication cookies. This version uses launch_persistent_context() to correctly save all cookie attributes including Secure and HttpOnly flags. Supports full automatic workflow including browser launch, page navigation, cookie extraction with context.storage_state(), and file saving.
---

# NotebookLM Auto-Login Tool

Automatic authentication helper for Google NotebookLM API using Playwright browser automation.

## Quick Start

```bash
python scripts/auth_login.py
```

## Workflow

### 1. Launch Browser

The script uses Playwright's `launch_persistent_context()` with optimized settings:

```python
browser = await p.chromium.launch_persistent_context(
    user_data_dir=str(Path.home() / ".notebooklm" / "browser_profile"),
    headless=False,
    args=[
        '--disable-blink-features=AutomationControlled',
        '--disable-infobars',
    ]
)
```

**Key advantage:** Persistent context correctly saves all cookie attributes (Secure, HttpOnly, etc.) which is critical for successful authentication with notebooklm-py.

### 2. Navigate to NotebookLM

```python
await page.goto("https://notebooklm.google.com", wait_until="networkidle")
```

### 3. User Authentication

**User needs to complete:**
1. Enter Google account email and password
2. Complete 2FA (Two-Factor Authentication) if enabled
3. Wait for redirect to NotebookLM main interface
4. Confirm seeing notebook list or "Create notebook" button
5. Wait 10-15 seconds for session establishment
6. **Close the browser window when done**

### 4. Extract Cookies

After browser closes (or user presses Ctrl+C), script automatically saves:

```python
await context.storage_state(path=storage_path)
```

**Extracted information:**
- Cookie name (e.g., SID, HSID, SSID)
- Cookie value
- Domain (e.g., .google.com)
- Path, expiration, **security flags (Secure, HttpOnly)**

**Storage location:**
- Windows: `C:\Users\{username}\.notebooklm\storage_state.json`
- Linux/Mac: `~/.notebooklm/storage_state.json`

## Authentication Validation

The script validates critical cookies after saving:

```python
cookies = storage_data.get("cookies", [])
sid_cookies = [c for c in cookies if c.get("name") == "SID" and ".google.com" in c.get("domain", "")]
if sid_cookies:
    print("[OK] Successfully obtained Google SID cookie")
```

**Critical cookies for NotebookLM:**
- `SID` - Primary Google authentication token
- `HSID` - High security ID
- `SSID` - Security ID
- `APISID` - API session ID
- `SAPISID` - Secure API session ID

## Usage Instructions

### Step 1: Run the Script

```bash
cd C:\Users\huang\.claude\skills\skills\notebooklm-auth
python scripts/auth_login.py
```

### Step 2: Complete Authentication in Browser

The script will display:
1. "Launching browser..." - Browser window opens
2. "Navigating to NotebookLM..." - Auto-navigates to site
3. Detailed instructions for completing login
4. Progress updates while waiting

### Step 3: Close Browser When Done

After completing browser authentication:
1. Stay on NotebookLM main page for 10-15 seconds
2. Close the browser window (or press Ctrl+C in terminal)
3. Script will automatically save cookies

### Step 4: Verify Authentication

```bash
cd d:\AutoNoteBookLM
python run.py --test-auth
```

**Expected output:**
```
[OK] 认证状态: 已认证
```

## Configuration

### Storage Path

Default storage location is automatically detected:

```python
storage_path = Path.home() / ".notebooklm" / "storage_state.json"
```

### Browser Profile

Uses persistent browser profile at:
```
~/.notebooklm/browser_profile/
```

This preserves browser state between sessions and ensures cookies are correctly saved.

### Browser Settings

Browser behavior:
- `headless=False`: Shows browser window for user interaction
- `user_data_dir`: Persistent profile for correct cookie saving
- `disable-blink-features=AutomationControlled`: Prevents automation detection

## Dependencies

```bash
pip install playwright
playwright install chromium
```

**Required:**
- `playwright` - Browser automation
- Chromium browser (auto-installed by Playwright)

## Troubleshooting

### Browser Won't Launch

**Error:** `Executable doesn't exist at ...chromium...`

**Solution:**
```bash
playwright install chromium
```

### Google "Unsafe Browser" Warning

**Issue:** Google shows security warning about automated browser

**Solution:**
- The warning can be safely ignored - login still works
- Or use your regular Chrome browser and manually export cookies

### Authentication Fails

**Possible causes:**
1. User didn't complete login in browser
2. Browser closed too quickly (before session established)
3. Google session expired during login

**Solution:**
- Re-run the script
- Ensure you stay on NotebookLM main page for at least 10 seconds
- Look for notebook list or "Create notebook" button

### SID Cookie Not Found

**Possible causes:**
1. Login page not reached
2. Login failed or was cancelled
3. Redirected to wrong page

**Solution:**
- Watch the browser window carefully
- Ensure you reach NotebookLM main interface
- Look for notebook list or "Create notebook" button

## Output Files

### storage_state.json

Generated authentication file with format:

```json
{
  "cookies": [
    {
      "name": "SID",
      "value": "...",
      "domain": ".google.com",
      "path": "/",
      "expires": 1234567890,
      "httpOnly": false,
      "secure": false,
      "sameSite": "Lax"
    }
  ],
  "origins": []
}
```

This file is used by:
- notebooklm-py Python package
- run.py --test-auth verification
- All NotebookLM API operations

## Session Expiration

**Google cookies typically expire:**
- After 1-2 weeks of inactivity
- When browser cache is cleared
- When security settings change

**Re-authentication:**
- Simply re-run `python scripts/auth_login.py`
- Complete login again
- New cookies will overwrite old ones

## Key Improvements in This Version

1. **Uses `launch_persistent_context()`** instead of `launch()` + `new_context()`
   - Correctly saves all cookie attributes
   - Prevents "Client not initialized" errors

2. **Waits for browser to close** instead of requiring Enter key press
   - More natural user experience
   - Ensures session is fully established

3. **Validates cookies after saving**
   - Confirms SID cookie was captured
   - Provides immediate feedback

## Security Considerations

- `storage_state.json` contains sensitive authentication data
- Never share this file with others
- Never commit to version control
- Add to `.gitignore` if storing in project directory

## Related Tools

- **notebooklm-py**: Python package for NotebookLM API
- **run.py**: Main project script that uses authentication
- **final_login.py**: Project-local version with same functionality

## See Also

- [Playwright Documentation](https://playwright.dev/python/)
- [Google Account Security](https://support.google.com/accounts/answer/6010255)
- [NotebookLM API](https://notebooklm.google.com/)
