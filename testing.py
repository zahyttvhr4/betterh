"""
Simple BetterHelp login + 2FA helper using Playwright.

Flow:
- Open https://www.betterhelp.com/
- Click on "Login"
- On login page, enter email and password and submit
- On two_factor_auth_client page, click "Text code on Phone" button
- Log in to imssms.org, pull the latest BetterHelp verification SMS via JSON API
- Auto-fill the 5‑digit code on BetterHelp and submit
"""

import asyncio
import datetime
import email
import imaplib
import json
import re
from email.header import decode_header
from urllib.parse import urlencode

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

HOME_URL = "https://www.betterhelp.com/"
LOGIN_EMAIL = "attaullahshah0083@gmail.com"
LOGIN_PASSWORD = "Mudassar1436!!!"

# IMS SMS portal settings
IMS_BASE_URL = "https://imssms.org"
IMS_LOGIN_URL = f"{IMS_BASE_URL}/login"
IMS_STATS_URL = f"{IMS_BASE_URL}/client/SMSCDRStats"

IMS_USERNAME = "oTp9zahid2"
IMS_PASSWORD = "oTp9zahid2"

# Gmail IMAP settings (for email verification code fetching)
GMAIL_EMAIL = "attaullahshah0083@gmail.com"  # Your Gmail address (e.g., "yourname@gmail.com")
GMAIL_APP_PASSWORD = "qhyr tluw rowr yxtm"  # Your 16-character Gmail App Password

# Phone numbers file
NUMBERS_FILE = "numbers2.txt"


async def is_ims_page_valid(ims_page):
    """Check if IMS page is still open and valid (not closed)."""
    try:
        # Check if page is closed
        if ims_page.is_closed():
            return False
        # Try to get URL to verify page is still accessible
        _ = ims_page.url
        return True
    except Exception:
        return False


async def get_or_create_ims_page(context, existing_ims_page=None):
    """Get existing IMS page if valid, or create a new one and login.
    
    Returns: IMS page ready on SMSCDRStats page
    """
    # Check if existing page is still valid
    if existing_ims_page and await is_ims_page_valid(existing_ims_page):
        # Verify we're still on the right page, if not navigate back
        current_url = existing_ims_page.url
        if "/client/SMSCDRStats" not in current_url:
            print("🔄 IMS page still open, navigating back to SMS CDR Stats...")
            try:
                await existing_ims_page.goto(IMS_STATS_URL, wait_until="networkidle", timeout=10000)
                print("✅ IMS page ready (reused existing session)")
            except Exception:
                # If navigation fails, page might be logged out, create new one
                print("⚠️ IMS page session may have expired, creating new login...")
                try:
                    await existing_ims_page.close()
                except:
                    pass
                return await login_to_ims(context)
        else:
            print("✅ Reusing existing IMS page (already on SMS CDR Stats)")
            return existing_ims_page
    else:
        # Page doesn't exist or is closed, create new one
        if existing_ims_page:
            print("🔄 IMS page was closed, creating new login...")
        return await login_to_ims(context)


async def login_to_ims(context):
    """Log in to imssms.org and solve the simple math captcha, return a page ready on SMSCDRStats."""
    ims_page = await context.new_page()
    print("🌐 Opening IMS login page...")
    await ims_page.goto(IMS_LOGIN_URL, wait_until="networkidle")

    # Fill username & password
    print("✏️ Filling IMS username & password...")
    await ims_page.get_by_placeholder("Username").fill(IMS_USERNAME)
    await ims_page.get_by_placeholder("Password").fill(IMS_PASSWORD)

    # Solve math question "What is A + B = ?"
    print("🧮 Solving IMS math question...")
    question_text = await ims_page.get_by_text("What is", exact=False).inner_text()
    match = re.search(r"What is\s+(\d+)\s*\+\s*(\d+)", question_text)
    if not match:
        raise RuntimeError(f"Could not parse math question: {question_text!r}")

    a, b = int(match.group(1)), int(match.group(2))
    answer = str(a + b)

    await ims_page.get_by_placeholder("Answer").fill(answer)

    # Submit login form
    print(f"✅ Logging into IMS (answer = {answer})...")
    await ims_page.get_by_role("button", name="Sign In").click()

    # Wait until we are on a client page (dashboard)
    await ims_page.wait_for_url("**/client/**", timeout=30000)
    print("✅ IMS login successful.")

    # Navigate directly to SMS CDR stats page (so API has the right context)
    print("🌐 Opening IMS SMS CDR Stats page...")
    await ims_page.goto(IMS_STATS_URL, wait_until="networkidle")

    return ims_page


async def fetch_betterhelp_code(ims_page, target_last4: str):
    """Fetch the latest BetterHelp verification code for the target phone (last 4 digits) from IMS.

    Always looks at the newest rows first and waits up to ~20 seconds for the code to arrive.
    """
    # Build date range for yesterday AND today (to handle timezone/date mismatches)
    today = datetime.datetime.now()
    yesterday = today - datetime.timedelta(days=1)
    fdate1 = f"{yesterday.strftime('%Y-%m-%d')} 00:00:00"
    fdate2 = f"{today.strftime('%Y-%m-%d')} 23:59:59"

    params = {
        "fdate1": fdate1,
        "fdate2": fdate2,
        "frange": "",
        "fnum": "",
        "fcli": "",
        "fgdate": "",
        "fgmonth": "",
        "fgrange": "",
        "fgnumber": "",
        "fgcli": "",
        "fg": "0",
        "sEcho": "1",
        "iColumns": "7",
        "sColumns": ",,,,,,",
        "iDisplayStart": "0",
        "iDisplayLength": "25",
        "mDataProp_0": "0",
        "sSearch_0": "",
        "bRegex_0": "false",
        "bSearchable_0": "true",
        "bSortable_0": "true",
        "mDataProp_1": "1",
        "sSearch_1": "",
        "bRegex_1": "false",
        "bSearchable_1": "true",
        "bSortable_1": "true",
        "mDataProp_2": "2",
        "sSearch_2": "",
        "bRegex_2": "false",
        "bSearchable_2": "true",
        "bSortable_2": "true",
        "mDataProp_3": "3",
        "sSearch_3": "",
        "bRegex_3": "false",
        "bSearchable_3": "true",
        "bSortable_3": "true",
        "mDataProp_4": "4",
        "sSearch_4": "",
        "bRegex_4": "false",
        "bSearchable_4": "true",
        "bSortable_4": "true",
        "mDataProp_5": "5",
        "sSearch_5": "",
        "bRegex_5": "false",
        "bSearchable_5": "true",
        "bSortable_5": "true",
        "mDataProp_6": "6",
        "sSearch_6": "",
        "bRegex_6": "false",
        "bSearchable_6": "true",
        "bSortable_6": "true",
        "sSearch": "",
        "bRegex": "false",
        "iSortCol_0": "0",
        "sSortDir_0": "desc",
        "iSortingCols": "1",
    }

    url = f"{IMS_BASE_URL}/client/res/data_smscdr.php?{urlencode(params)}"

    # Poll every 3 seconds, up to 7 times (~20 seconds total)
    for attempt in range(1, 8):
        print(f"📥 Fetching latest SMS CDR JSON from IMS (attempt {attempt}/7)...")

        # Use window.fetch inside the logged‑in page so all cookies/headers are correct.
        # Add X-Requested-With so the server treats this as an AJAX call.
        try:
            raw_text = await ims_page.evaluate(
                """async (u) => {
                    const resp = await fetch(u, {
                        credentials: 'same-origin',
                        headers: { 'X-Requested-With': 'XMLHttpRequest' }
                    });
                    return await resp.text();
                }""",
                url,
            )
        except Exception as e:
            raise RuntimeError(f"Failed to call IMS SMS JSON endpoint: {e}")

        try:
            data = json.loads(raw_text)
        except Exception as e:
            # Helpful snippet for debugging when the server returns HTML instead of JSON
            snippet = raw_text[:200].replace("\n", " ")
            raise RuntimeError(f"Failed to parse IMS SMS JSON: {e}; first 200 chars: {snippet!r}")

        rows = data.get("aaData", [])

        # Initialize used codes set for this phone if not exists
        if target_last4 not in _used_codes_per_phone:
            _used_codes_per_phone[target_last4] = set()
        
        # Find the first row that matches our phone and contains a BetterHelp verification message.
        # Rows are already returned newest-first, so the first match is the latest.
        for row in rows:
            # row format: [date, range, number, cli, sms, currency, payout]
            if len(row) < 5:
                continue

            date_str = str(row[0])
            number = str(row[2])
            sms_text = str(row[4])

            if not number or len(number) < 4:
                continue

            number_last4 = number[-4:]

            if number_last4 == target_last4 and "BetterHelp verification code" in sms_text:
                match = re.search(r"(\d{5})", sms_text)
                if match:
                    code = match.group(1)
                    
                    # Check if this code has been used before for this phone number
                    if code in _used_codes_per_phone[target_last4]:
                        print(f"⚠️ Code {code} for *{target_last4} was already used before, skipping...")
                        continue  # Skip this code and look for a newer one
                    
                    # Mark this code as used for this phone
                    _used_codes_per_phone[target_last4].add(code)
                    
                    print(
                        f"🔢 Found NEW BetterHelp code in IMS SMS for *{target_last4} (at {date_str}): "
                        f"{sms_text} -> {code}"
                    )
                    return code

        if attempt < 7:
            print("⏳ BetterHelp SMS not found yet in IMS, waiting 3 seconds...")
            await ims_page.wait_for_timeout(3000)

    raise RuntimeError(
        f"Timed out (~20s) waiting for BetterHelp verification code for phone *{target_last4}."
    )


# Track which phone numbers have been tried (marked as used)
_tried_numbers = set()

# Track which verification codes have been used for each phone number
# Format: { "last4digits": set("code1", "code2", ...) }
# Since rows are already sorted newest-first, we use the first code that hasn't been used
_used_codes_per_phone = {}


def get_all_phone_numbers():
    """Read all phone numbers from numbers.txt and return as list of tuples.
    
    Returns: List of (country_code, phone_number, original_line) tuples
    """
    numbers = []
    try:
        with open(NUMBERS_FILE, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                
                # Parse format: country_code-phone_number
                if '-' in line:
                    parts = line.split('-', 1)
                    country_code = parts[0].strip()
                    phone_number = parts[1].strip()
                    
                    # Validate format
                    if country_code.isdigit() and phone_number.replace('-', '').replace(' ', '').isdigit():
                        numbers.append((country_code, phone_number, line))
                    else:
                        print(f"⚠️ Skipping invalid format at line {line_num}: {line}")
                else:
                    print(f"⚠️ Skipping invalid format (no dash) at line {line_num}: {line}")
    except FileNotFoundError:
        raise RuntimeError(f"Numbers file '{NUMBERS_FILE}' not found.")
    except Exception as e:
        raise RuntimeError(f"Error reading numbers file: {e}")
    
    return numbers


def get_next_unused_phone_number():
    """Get the next unused phone number from numbers.txt.
    
    Returns tuple: (country_code, phone_number) or None if all numbers tried
    """
    all_numbers = get_all_phone_numbers()
    
    for country_code, phone_number, original_line in all_numbers:
        # Create a unique key for this number
        number_key = f"{country_code}-{phone_number}"
        if number_key not in _tried_numbers:
            return country_code, phone_number
    
    return None  # All numbers have been tried


def mark_number_as_tried(country_code, phone_number):
    """Mark a phone number as tried (used)."""
    number_key = f"{country_code}-{phone_number}"
    _tried_numbers.add(number_key)
    print(f"📝 Marked phone number +{country_code} {phone_number} as tried")


async def update_phone_number_on_account(page, country_code=None, phone_number=None):
    """Navigate to account page and update phone number.
    
    If country_code and phone_number are provided, use those.
    Otherwise, get next unused number from numbers.txt.
    """
    try:
        # Get phone number (either provided or from file)
        if country_code is None or phone_number is None:
            phone_data = get_next_unused_phone_number()
            if phone_data is None:
                raise RuntimeError("No unused phone numbers available in numbers.txt")
            country_code, phone_number = phone_data
        
        print(f"📱 Updating phone number to +{country_code} {phone_number}...")
        
        # Mark this number as tried
        mark_number_as_tried(country_code, phone_number)
        
        # Wait a moment for any redirect after 2FA
        await page.wait_for_timeout(3000)
        
        # Navigate to account page (use domcontentloaded for faster loading)
        print("🌐 Navigating to BetterHelp account page...")
        try:
            await page.goto("https://www.betterhelp.com/account/", wait_until="domcontentloaded", timeout=60000)
        except Exception:
            # If direct navigation fails, try clicking account link or using current page
            print("⚠️ Direct navigation timed out, trying alternative approach...")
            await page.wait_for_timeout(2000)
            # Try to find and click account/settings link
            account_link = page.locator('a[href*="/account"], a:has-text("Account"), a:has-text("Settings")')
            if await account_link.count() > 0:
                await account_link.first.click()
                await page.wait_for_url("**/account/**", timeout=30000)
            else:
                # Force navigation again
                await page.goto("https://www.betterhelp.com/account/", wait_until="domcontentloaded", timeout=60000)
        
        # Wait for page to load and check if we're actually on account page
        await page.wait_for_timeout(3000)
        
        # Verify we're on account page
        current_url = page.url
        if "/account/" not in current_url:
            print(f"⚠️ Not on account page yet. Current URL: {current_url}")
            # Try to wait for redirect
            try:
                await page.wait_for_url("**/account/**", timeout=10000)
            except:
                print("⚠️ Still not on account page, proceeding anyway...")
        
        # Wait for page content to load (use less strict wait)
        print("⏳ Waiting for account page content to load...")
        try:
            # Try domcontentloaded first (faster, less strict)
            await page.wait_for_load_state("domcontentloaded", timeout=15000)
        except:
            pass  # Continue even if timeout
        
        # Additional wait for dynamic content
        await page.wait_for_timeout(3000)
        
        # Try to wait for any key elements to appear
        try:
            # Wait for body to have some content
            await page.wait_for_selector("body", timeout=5000)
        except:
            pass
        
        # Scroll down to find phone number fields (they might be below the fold)
        print("📜 Scrolling to find phone number fields...")
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(1500)
        # Scroll back up a bit
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
        await page.wait_for_timeout(1500)
        
        # Find country code dropdown - wait for it to exist and be visible
        print("🔍 Locating country code dropdown...")
        
        # Try multiple selectors
        country_selectors = [
            'select#phone-client-country',
            'select[name="phone_country_code"]',
            'select#phone-client-country.form-control',
            'div#phone select',
            'select.form-control[name*="phone"]',
        ]
        
        country_dropdown = None
        for selector in country_selectors:
            try:
                locator = page.locator(selector)
                # First wait for element to exist (attached to DOM) - longer timeout
                await locator.first.wait_for(state="attached", timeout=10000)
                if await locator.count() > 0:
                    # Then check if visible, if not try scrolling
                    is_visible = await locator.first.is_visible()
                    if not is_visible:
                        print(f"⚠️ Dropdown found but not visible, scrolling...")
                        # Scroll page to element location first
                        try:
                            box = await locator.first.bounding_box()
                            if box:
                                await page.evaluate(f"window.scrollTo(0, {box['y'] - 200})")
                                await page.wait_for_timeout(1000)
                        except:
                            pass
                        await locator.first.scroll_into_view_if_needed(timeout=5000)
                        await page.wait_for_timeout(500)
                    country_dropdown = locator.first
                    print(f"✅ Found country dropdown with selector: {selector}")
                    break
            except Exception as e:
                continue
        
        if not country_dropdown:
            # Last attempt: scroll more and try again
            print("⚠️ Country dropdown not found, trying more scrolling...")
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2000)
            await page.evaluate("window.scrollTo(0, 0)")
            await page.wait_for_timeout(1000)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2000)
            
            # Try selectors again with longer timeout
            for selector in country_selectors:
                try:
                    locator = page.locator(selector)
                    await locator.first.wait_for(state="attached", timeout=10000)
                    if await locator.count() > 0:
                        is_visible = await locator.first.is_visible()
                        if not is_visible:
                            try:
                                box = await locator.first.bounding_box()
                                if box:
                                    await page.evaluate(f"window.scrollTo(0, {box['y'] - 200})")
                                    await page.wait_for_timeout(1000)
                            except:
                                pass
                            await locator.first.scroll_into_view_if_needed(timeout=5000)
                            await page.wait_for_timeout(500)
                        country_dropdown = locator.first
                        print(f"✅ Found country dropdown with selector: {selector}")
                        break
                except:
                    continue
        
        if not country_dropdown:
            # Debug: check page content
            page_text = await page.inner_text("body")
            if "phone" in page_text.lower():
                print("⚠️ Page contains 'phone' text but dropdown not found.")
            # Try to get page title/URL for debugging
            print(f"⚠️ Current URL: {page.url}")
            print(f"⚠️ Page title: {await page.title()}")
            # Check if we're logged in
            if "login" in page.url.lower():
                raise RuntimeError("Appears to be redirected to login page. Session may have expired.")
            raise RuntimeError("Could not find country code dropdown on account page. Page might not be fully loaded or structure changed.")
        
        # Scroll dropdown into view before selecting
        try:
            await country_dropdown.scroll_into_view_if_needed(timeout=5000)
        except:
            pass  # Continue even if scroll fails
        
        await page.wait_for_timeout(500)
        
        # Select country code by value
        await country_dropdown.select_option(value=country_code)
        print(f"✅ Selected country code: +{country_code}")
        
        # Small delay to ensure dropdown selection is processed
        await page.wait_for_timeout(500)
        
        # Find phone number input - wait for it to be visible
        print("🔍 Locating phone number input...")
        
        phone_selectors = [
            'input#phone-number',
            'input[name="phone"]',
            'input[name="phone_number"]',
            'input[type="tel"]',
            'div#phone input',
        ]
        
        phone_input = None
        for selector in phone_selectors:
            try:
                locator = page.locator(selector)
                await locator.first.wait_for(state="attached", timeout=10000)
                if await locator.count() > 0:
                    is_visible = await locator.first.is_visible()
                    if not is_visible:
                        try:
                            box = await locator.first.bounding_box()
                            if box:
                                await page.evaluate(f"window.scrollTo(0, {box['y'] - 200})")
                                await page.wait_for_timeout(1000)
                        except:
                            pass
                        await locator.first.scroll_into_view_if_needed(timeout=5000)
                        await page.wait_for_timeout(500)
                    phone_input = locator.first
                    print(f"✅ Found phone input with selector: {selector}")
                    break
            except:
                continue
        
        if not phone_input:
            raise RuntimeError("Could not find phone number input field on account page.")
        
        # Scroll into view
        try:
            await phone_input.scroll_into_view_if_needed(timeout=5000)
        except:
            pass
        await page.wait_for_timeout(500)
        
        # Clear and fill phone number
        await phone_input.clear()
        await phone_input.fill(phone_number)
        print(f"✅ Entered phone number: {phone_number}")
        
        # Small delay before clicking save
        await page.wait_for_timeout(500)
        
        # Find and click Save changes button (scroll into view if needed)
        print("💾 Locating 'Save changes' button...")
        
        # After filling phone number, the save button might need to be enabled
        # Wait a moment for form validation
        await page.wait_for_timeout(1000)
        
        # Try multiple selectors for save button
        save_selectors = [
            'button#save-private-info-btn',
            'button:has-text("Save changes")',
            'button[type="submit"]',
            'form button[type="submit"]',
        ]
        
        save_button = None
        for selector in save_selectors:
            try:
                locator = page.locator(selector)
                await locator.first.wait_for(state="attached", timeout=10000)
                if await locator.count() > 0:
                    save_button = locator.first
                    print(f"✅ Found save button with selector: {selector}")
                    break
            except:
                continue
        
        if not save_button:
            # Try scrolling to bottom to find save button
            print("⚠️ Save button not found, scrolling to bottom...")
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2000)
            
            # Try selectors again
            for selector in save_selectors:
                try:
                    locator = page.locator(selector)
                    await locator.first.wait_for(state="attached", timeout=5000)
                    if await locator.count() > 0:
                        save_button = locator.first
                        print(f"✅ Found save button with selector: {selector}")
                        break
                except:
                    continue
        
        if not save_button:
            raise RuntimeError("Could not find 'Save changes' button on account page.")
        
        # Scroll button into view using bounding box approach
        is_visible = await save_button.is_visible()
        if not is_visible:
            print("⚠️ Save button found but not visible, scrolling...")
            try:
                box = await save_button.bounding_box()
                if box:
                    # Scroll to button position with offset
                    await page.evaluate(f"window.scrollTo(0, {box['y'] - 200})")
                    await page.wait_for_timeout(1000)
            except Exception as e:
                print(f"⚠️ Could not get button position: {e}")
        
        # Try scroll_into_view_if_needed (but don't fail if it times out)
        try:
            await save_button.scroll_into_view_if_needed(timeout=3000)
        except:
            pass  # Continue even if scroll fails
        
        await page.wait_for_timeout(500)
        
        # Check if button is disabled - wait longer for form validation
        is_disabled = await save_button.get_attribute("disabled")
        if is_disabled:
            print("⚠️ Save button is disabled. Waiting for form validation...")
            # Wait up to 10 seconds for button to become enabled
            for attempt in range(10):
                await page.wait_for_timeout(1000)
                is_disabled = await save_button.get_attribute("disabled")
                if not is_disabled:
                    print("✅ Save button is now enabled")
                    break
            
            if is_disabled:
                # Try clicking the phone input again to trigger validation
                print("⚠️ Button still disabled. Clicking phone input to trigger validation...")
                try:
                    phone_input_loc = page.locator('input#phone-number').first
                    await phone_input_loc.click()
                    await page.wait_for_timeout(1000)
                    is_disabled = await save_button.get_attribute("disabled")
                except:
                    pass
            
            if is_disabled:
                print("⚠️ Save button is still disabled after 10 seconds. Trying to click anyway...")
                # Don't raise error - try to click anyway in case the disabled attribute is stale
        
        await save_button.click()
        print("✅ Clicked 'Save changes' button")
        
        # Wait for save to complete
        await page.wait_for_timeout(3000)
        
        # Check if we're still on account page (success) or redirected
        current_url = page.url
        if "/account/" in current_url:
            print("✅ Phone number update completed successfully!")
        else:
            print(f"⚠️ Page redirected to: {current_url}")
        
        # Click logout button after successful update
        print("🚪 Logging out...")
        try:
            # Wait a moment for any success message to appear
            await page.wait_for_timeout(2000)
            
            # Try multiple selectors for logout link/button
            logout_selectors = [
                'a:has-text("Logout")',
                'a[href*="logout"]',
                'button:has-text("Logout")',
                'a.logout',
                'a[class*="logout"]',
            ]
            
            logout_button = None
            for selector in logout_selectors:
                try:
                    locator = page.locator(selector)
                    if await locator.count() > 0:
                        logout_button = locator.first
                        print(f"✅ Found logout button with selector: {selector}")
                        break
                except:
                    continue
            
            if logout_button:
                await logout_button.click()
                print("✅ Logged out successfully")
                await page.wait_for_timeout(2000)
            else:
                print("⚠️ Could not find logout button")
        except Exception as logout_error:
            print(f"⚠️ Could not logout: {logout_error}")
        
        return True
        
    except Exception as e:
        raise RuntimeError(f"Failed to update phone number on account page: {e}")


async def fetch_betterhelp_code_from_gmail():
    """Fetch BetterHelp verification code from Gmail inbox using IMAP.
    
    Polls every 3 seconds, up to 7 times (~20 seconds total).
    """
    if not GMAIL_EMAIL or not GMAIL_APP_PASSWORD:
        raise RuntimeError(
            "Gmail settings not configured. Please set GMAIL_EMAIL and GMAIL_APP_PASSWORD."
        )
    
    print("📧 Connecting to Gmail via IMAP...")
    
    try:
        # Connect to Gmail IMAP server
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(GMAIL_EMAIL, GMAIL_APP_PASSWORD)
        mail.select("INBOX")
        
        # Poll every 3 seconds, up to 7 times (~20 seconds total)
        for attempt in range(1, 8):
            print(f"📥 Checking Gmail inbox for BetterHelp email (attempt {attempt}/7)...")
            
            # Search for unread emails from BetterHelp containing "verification"
            # Using multiple search criteria to catch different email formats
            search_criteria = [
                '(UNSEEN FROM "betterhelp.com" SUBJECT "verification")',
                '(UNSEEN FROM "betterhelp.com" BODY "verification code")',
                '(UNSEEN FROM "noreply@betterhelp.com")',
                '(UNSEEN FROM "no-reply@betterhelp.com")',
            ]
            
            email_ids = []
            for criteria in search_criteria:
                try:
                    status, messages = mail.search(None, criteria)
                    if status == "OK" and messages[0]:
                        email_ids.extend(messages[0].split())
                except Exception:
                    continue
            
            # Remove duplicates and sort (newest first)
            email_ids = list(set(email_ids))
            email_ids.sort(reverse=True)
            
            # Check emails from newest to oldest
            for email_id in email_ids:
                try:
                    status, msg_data = mail.fetch(email_id, "(RFC822)")
                    
                    if status != "OK":
                        continue
                    
                    email_body = msg_data[0][1]
                    email_message = email.message_from_bytes(email_body)
                    
                    # Get email subject
                    subject = ""
                    if email_message["Subject"]:
                        subject_header = decode_header(email_message["Subject"])[0]
                        if isinstance(subject_header[0], bytes):
                            subject = subject_header[0].decode(subject_header[1] or "utf-8", errors="ignore")
                        else:
                            subject = subject_header[0]
                    
                    # Get email body (handle both plain text and HTML)
                    body = ""
                    if email_message.is_multipart():
                        for part in email_message.walk():
                            content_type = part.get_content_type()
                            if content_type == "text/plain":
                                try:
                                    payload = part.get_payload(decode=True)
                                    if payload:
                                        body = payload.decode("utf-8", errors="ignore")
                                        break
                                except Exception:
                                    continue
                            elif content_type == "text/html" and not body:
                                # Fallback to HTML if no plain text found
                                try:
                                    payload = part.get_payload(decode=True)
                                    if payload:
                                        html_body = payload.decode("utf-8", errors="ignore")
                                        # Simple HTML tag removal for code extraction
                                        body = re.sub(r"<[^>]+>", "", html_body)
                                except Exception:
                                    continue
                    else:
                        try:
                            payload = email_message.get_payload(decode=True)
                            if payload:
                                body = payload.decode("utf-8", errors="ignore")
                        except Exception:
                            body = str(email_message.get_payload())
                    
                    # Combine subject and body for searching
                    full_text = f"{subject} {body}".lower()
                    
                    # Look for BetterHelp verification code
                    if "betterhelp" in full_text and "verification" in full_text:
                        # Try multiple patterns to extract the 5-digit code
                        patterns = [
                            r"verification code is\s+(\d{5})",
                            r"code:\s*(\d{5})",
                            r"code\s+is\s+(\d{5})",
                            r"your\s+code\s+is\s+(\d{5})",
                            r"(\d{5})\s+is\s+your\s+verification\s+code",
                            r"\b(\d{5})\b",  # Fallback: any 5-digit number
                        ]
                        
                        for pattern in patterns:
                            match = re.search(pattern, body, re.IGNORECASE)
                            if match:
                                code = match.group(1)
                                # Validate it's exactly 5 digits
                                if len(code) == 5 and code.isdigit():
                                    print(f"🔢 Found BetterHelp code in Gmail: {code}")
                                    mail.close()
                                    mail.logout()
                                    return code
                except Exception as e:
                    # Skip this email and try next one
                    continue
            
            if attempt < 7:
                print("⏳ BetterHelp email not found yet in Gmail, waiting 3 seconds...")
                await asyncio.sleep(3)
        
        mail.close()
        mail.logout()
        raise RuntimeError("Timed out (~20s) waiting for BetterHelp verification email in Gmail.")
        
    except imaplib.IMAP4.error as e:
        raise RuntimeError(f"Gmail IMAP authentication failed: {e}. Please check your Gmail email and App Password.")
    except Exception as e:
        raise RuntimeError(f"Failed to fetch email from Gmail: {e}")


async def run():
    async with async_playwright() as p:
        # Launch visible browser so you can see what's happening
        browser = await p.chromium.launch(headless=False, slow_mo=500)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        # Main loop: Continue indefinitely (cycle through login → SMS → logout → repeat)
        cycle_count = 0
        ims_page = None  # Store IMS page to reuse across cycles
        
        while True:
            cycle_count += 1
            print("\n" + "=" * 60)
            print(f"🔄 CYCLE {cycle_count} - Starting new login attempt...")
            print("=" * 60 + "\n")
            
            try:
                # 1) Open home page
                print("🌐 Opening BetterHelp home page...")
                await page.goto(HOME_URL, wait_until="networkidle")

                # 2) Click "Login" in the top-right
                print("🔐 Clicking Login link...")
                # Use role+name so it is stable even if structure changes slightly
                await page.get_by_role("link", name="Login").click()

                # 3) Wait for login form
                print("📄 Waiting for login form...")
                await page.wait_for_url("**/login/**", timeout=30000)

                # 4) Wait for and fill email + password using robust selectors
                print("✏️ Waiting for email & password inputs...")

                # Wait until at least one email input appears
                await page.wait_for_selector(
                    'input[name="email"], input[type="email"], input[placeholder*="Email"]',
                    timeout=30000,
                )
                await page.wait_for_selector(
                    'input[name="password"], input[type="password"], input[placeholder*="Password"]',
                    timeout=30000,
                )

                email_input = page.locator(
                    'input[name="email"], input[type="email"], input[placeholder*="Email"]'
                ).first
                password_input = page.locator(
                    'input[name="password"], input[type="password"], input[placeholder*="Password"]'
                ).first

                print("✏️ Filling email and password...")
                await email_input.fill(LOGIN_EMAIL)
                await password_input.fill(LOGIN_PASSWORD)

                # 5) Click Login button
                print("✅ Submitting login form...")
                await page.get_by_role("button", name="Login").click()

                # 6) Wait for two-factor page
                print("⏳ Waiting for two-factor auth page...")
                await page.wait_for_url("**/two_factor_auth_client/**", timeout=60000)

                # 7) Read the phone last 4 digits and click "Text code to phone"
                print("📱 Locating 'Text code to phone' button...")
                phone_button = page.locator('button[data-testid="text-code-to-phone"]')
                if await phone_button.count() == 0:
                    raise RuntimeError("Could not find 'Text code to phone' button on BetterHelp.")

                button_text = await phone_button.inner_text()
                # Example text: "Text code to phone\nnumber ending in 1907"
                m = re.search(r"ending in\s*(\d{4})", button_text)
                if not m:
                    raise RuntimeError(f"Could not extract last 4 digits from button text: {button_text!r}")

                target_last4 = m.group(1)
                print(f"📞 BetterHelp is sending SMS to phone ending in *{target_last4}.")

                await phone_button.click()

                # 8) Get or create IMS page (reuse if still open) and fetch latest BetterHelp verification code
                ims_page = await get_or_create_ims_page(context, ims_page)
                sms_code_received = False
                try:
                    code = await fetch_betterhelp_code(ims_page, target_last4)
                    sms_code_received = True  # SMS succeeded!
                    print("✅ SMS code received successfully!")
                except Exception as e:
                    print(f"⚠️ Could not obtain SMS code from IMS: {e}")
                    print("➡️ Falling back to 'Send code by email' on BetterHelp.")
                    # Keep IMS page open for next cycle (no need to close)
                    # Try multiple possible button text variants for email fallback
                    email_button = None
                    for text_variant in ["Send code by email instead", "Send code to email", "Send code by email"]:
                        try:
                            email_button = page.get_by_role("button", name=text_variant)
                            if await email_button.count() > 0:
                                break
                        except:
                            continue
                    # Fallback: look for button containing "email" in text
                    if not email_button or await email_button.count() == 0:
                        all_buttons = page.get_by_role("button")
                        count = await all_buttons.count()
                        for i in range(count):
                            btn_text = await all_buttons.nth(i).inner_text()
                            if "email" in btn_text.lower():
                                email_button = all_buttons.nth(i)
                                break
                    if email_button and await email_button.count() > 0:
                        await email_button.click()
                        print("📧 Email verification triggered. Fetching code from Gmail...")
                        
                        # Wait a moment for email to be sent
                        await page.wait_for_timeout(2000)
                        
                        # Fetch verification code from Gmail
                        try:
                            code = await fetch_betterhelp_code_from_gmail()
                            
                            # Fill the verification code on BetterHelp and submit
                            print("✏️ Entering verification code from Gmail on BetterHelp...")
                            code_input = page.locator(
                                'input[name="code"], input#code, input[data-testid="verification-code-input"]'
                            ).first
                            await code_input.fill(code)
                            
                            print("✅ Submitting verification code...")
                            await page.get_by_role("button", name="Submit").click()
                            
                            print("🎉 2FA completed – BetterHelp login flow finished via EMAIL.")
                            
                            # Wait for redirect after successful 2FA (wait for URL to change away from 2FA page)
                            print("⏳ Waiting for redirect after successful 2FA...")
                            try:
                                # Wait up to 15 seconds for URL to change (no longer on 2FA page)
                                for _ in range(15):
                                    await page.wait_for_timeout(1000)
                                    if "/two_factor_auth_client/" not in page.url:
                                        break
                            except:
                                pass
                            await page.wait_for_timeout(2000)
                            
                            # Update phone number to NEXT unused number from list
                            print("📱 Updating to next phone number from list...")
                            try:
                                await update_phone_number_on_account(page)  # Will get next unused number
                                # Logout is handled inside update_phone_number_on_account
                            except RuntimeError as update_error:
                                # Check if error is due to no unused phone numbers
                                if "No unused phone numbers" in str(update_error):
                                    print("\n" + "=" * 60)
                                    print("🛑 All phone numbers have been tried!")
                                    print("📋 No unused phone numbers available in numbers.txt")
                                    print("=" * 60 + "\n")
                                    # Try to logout before exiting
                                    try:
                                        logout_link = page.locator('a:has-text("Logout"), a[href*="logout"]').first
                                        if await logout_link.count() > 0:
                                            await logout_link.click()
                                            await page.wait_for_timeout(2000)
                                    except:
                                        pass
                                    # Close IMS page if open
                                    if ims_page:
                                        try:
                                            await ims_page.close()
                                        except:
                                            pass
                                    # Close browser and exit
                                    await browser.close()
                                    print("👋 Script stopped. All phone numbers exhausted.")
                                    return
                                else:
                                    print(f"⚠️ Could not update phone number: {update_error}")
                                    # Still try to logout
                                    try:
                                        logout_link = page.locator('a:has-text("Logout"), a[href*="logout"]').first
                                        if await logout_link.count() > 0:
                                            await logout_link.click()
                                            await page.wait_for_timeout(2000)
                                    except:
                                        pass
                            except Exception as update_error:
                                print(f"⚠️ Could not update phone number: {update_error}")
                                # Still try to logout
                                try:
                                    logout_link = page.locator('a:has-text("Logout"), a[href*="logout"]').first
                                    if await logout_link.count() > 0:
                                        await logout_link.click()
                                        await page.wait_for_timeout(2000)
                                except:
                                    pass
                            
                            # Wait a bit, then continue loop (SMS failed, will try again with new number)
                            await page.wait_for_timeout(3000)
                            print("🔄 SMS failed, looping back to try with next phone number...\n")
                            continue  # Continue loop to try again
                            
                        except Exception as email_error:
                            print(f"⚠️ Could not fetch code from Gmail: {email_error}")
                            print("📧 Please manually check your Gmail and enter the code.")
                            await page.wait_for_timeout(30000)  # Give user time to manually enter code
                            return
                    else:
                        print("⚠️ Could not find email fallback button. Please manually select email verification.")
                        await page.wait_for_timeout(10000)
                        return
                else:
                    # IMS page will be reused in next cycle (keep it open)
                    pass

                # 9) Fill the verification code on BetterHelp and submit
                print("✏️ Entering verification code on BetterHelp...")
                code_input = page.locator(
                    'input[name="code"], input#code, input[data-testid="verification-code-input"]'
                ).first
                await code_input.fill(code)

                print("✅ Submitting verification code...")
                await page.get_by_role("button", name="Submit").click()

                print("🎉 2FA completed – BetterHelp login flow finished via SMS.")
                
                # Wait for redirect after successful 2FA (wait for URL to change away from 2FA page)
                print("⏳ Waiting for redirect after successful 2FA...")
                try:
                    # Wait up to 15 seconds for URL to change (no longer on 2FA page)
                    for _ in range(15):
                        await page.wait_for_timeout(1000)
                        if "/two_factor_auth_client/" not in page.url:
                            break
                except:
                    pass
                await page.wait_for_timeout(2000)
                
                # Code has already been marked as used in fetch_betterhelp_code()
                # No timestamp tracking needed - we use code-based deduplication instead
                
                # SMS succeeded - no phone update needed, just logout and continue cycle
                print("✅ SMS OTP received successfully! Logging out...")
                
                # After 2FA, page might redirect to /next/ or other onboarding pages
                current_url = page.url
                print(f"📍 Current page: {current_url}")
                
                # Try to find and click logout button
                logout_success = False
                
                # Try multiple logout selectors
                logout_selectors = [
                    'button[data-testid="logout"]',
                    'a[data-testid="logout"]',
                    'a:has-text("Logout")',
                    'a[href*="logout"]',
                    'button:has-text("Logout")',
                ]
                
                # First, try to find logout directly (might be visible)
                for selector in logout_selectors:
                    try:
                        locator = page.locator(selector)
                        if await locator.count() > 0:
                            is_visible = await locator.first.is_visible()
                            if is_visible:
                                await locator.first.click()
                                print(f"✅ Logged out successfully (selector: {selector})")
                                logout_success = True
                                await page.wait_for_timeout(2000)
                                break
                    except:
                        continue
                
                # If logout not visible, try opening menu/navigation first
                if not logout_success:
                    print("⚠️ Logout button not visible, trying to open menu...")
                    
                    # Try to click menu toggle buttons
                    menu_toggle_selectors = [
                        'button[data-testid="mobilemenu-toggle"]',
                        'button[aria-label*="menu"]',
                        'button[class*="menu"]',
                        'button[class*="hamburger"]',
                        'button.mobile-menu',
                        'nav button',
                    ]
                    
                    for menu_selector in menu_toggle_selectors:
                        try:
                            menu_button = page.locator(menu_selector).first
                            if await menu_button.count() > 0 and await menu_button.is_visible():
                                print(f"🍔 Clicking menu toggle: {menu_selector}")
                                await menu_button.click()
                                await page.wait_for_timeout(1000)
                                
                                # Now try logout selectors again
                                for selector in logout_selectors:
                                    try:
                                        locator = page.locator(selector)
                                        if await locator.count() > 0:
                                            # Wait for element to become visible after menu opens
                                            await locator.first.wait_for(state="visible", timeout=3000)
                                            await locator.first.click()
                                            print(f"✅ Logged out successfully (selector: {selector})")
                                            logout_success = True
                                            await page.wait_for_timeout(2000)
                                            break
                                    except:
                                        continue
                                
                                if logout_success:
                                    break
                        except:
                            continue
                
                if not logout_success:
                    print("⚠️ Could not find or click logout button")

                # Wait a bit before continuing to next cycle
                await page.wait_for_timeout(3000)
                print("\n" + "=" * 60)
                print("🎉 SUCCESS! SMS OTP received. Continuing cycle...")
                print("=" * 60 + "\n")
                # Continue loop - will start new login cycle

            except PlaywrightTimeoutError as e:
                print(f"❌ Timeout waiting for page/element: {e}")
                # On timeout, try to logout and continue loop
                try:
                    logout_link = page.locator('a:has-text("Logout"), a[href*="logout"]').first
                    if await logout_link.count() > 0:
                        await logout_link.click()
                        await page.wait_for_timeout(2000)
                except:
                    pass
                print("🔄 Error occurred, looping back to retry...\n")
                await page.wait_for_timeout(3000)
                continue
            except Exception as e:
                print(f"❌ Unexpected error: {e}")
                # On error, try to logout and continue loop
                try:
                    logout_link = page.locator('a:has-text("Logout"), a[href*="logout"]').first
                    if await logout_link.count() > 0:
                        await logout_link.click()
                        await page.wait_for_timeout(2000)
                except:
                    pass
                print("🔄 Error occurred, looping back to retry...\n")
                await page.wait_for_timeout(3000)
                continue
        
        # Note: Loop runs until all phone numbers are exhausted, or press Ctrl+C to stop manually.


if __name__ == "__main__":
    asyncio.run(run())



