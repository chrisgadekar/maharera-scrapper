import asyncio
import csv
import os
import pandas as pd
from playwright.async_api import async_playwright

from modules.data_extractor import DataExtracter
from modules.captcha_solver import CaptchaSolver

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------
EXCEL_FILE = "data/input/Promoter office address.xlsx"
OUTPUT_CSV = "data/output/promoter_details.csv"

SEARCH_URL = "https://maharera.maharashtra.gov.in/projects-search-result"
RERA_COLUMN = "RERA No."

START_ROW = 2

# CAPTCHA SELECTORS
CAPTCHA_CANVAS = "#captcahCanvas"
CAPTCHA_INPUT = "input[name='captcha']"
CAPTCHA_SUBMIT = "button.next"
CAPTCHA_REFRESH = "#captchaRefresh"

# INVALID CAPTCHA MODAL
INVALID_CAPTCHA_TEXT = "text=Invalid Captcha"
INVALID_CAPTCHA_OK_BTN = "button.btn-primary-messagebox.next"

MAX_CAPTCHA_ATTEMPTS = 6

CSV_COLUMNS = [
    "RERA No.",              # FIRST
    "Promoter Name",
    "Promoter Type",
    "Unit Number",
    "Block Number",
    "Building Name",
    "Street Name",
    "Locality",
    "Landmark",
    "State/UT",
    "District",
    "Taluka",
    "Village",
    "Pin Code",
    "GSTIN Number",
    "CIN Number",            # LAST
]

# --------------------------------------------------
# CSV APPEND HELPER
# --------------------------------------------------
def append_to_csv(path: str, row: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    file_exists = os.path.isfile(path)

    # enforce fixed column order
    ordered_row = {col: row.get(col, "") for col in CSV_COLUMNS}

    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(ordered_row)


# --------------------------------------------------
# INVALID CAPTCHA MODAL HANDLER
# --------------------------------------------------
async def handle_invalid_captcha_modal(page) -> bool:
    """
    Detects 'Invalid Captcha' modal and clicks OK.
    Returns True if modal was found and handled.
    """
    try:
        await page.wait_for_selector(
            INVALID_CAPTCHA_TEXT,
            timeout=2000
        )

        print("⚠️ Invalid Captcha modal detected — clicking OK")

        await page.click(INVALID_CAPTCHA_OK_BTN)

        # Allow Angular to reset form state
        await page.wait_for_timeout(500)

        return True

    except:
        return False


# --------------------------------------------------
async def main():
    # --------------------------------------------------
    # 1️⃣ LOAD EXCEL
    # --------------------------------------------------
    df = pd.read_excel(EXCEL_FILE)

    if RERA_COLUMN not in df.columns:
        raise ValueError(f"❌ Missing column '{RERA_COLUMN}' in Excel")

    start_index = max(START_ROW - 2, 0)

    rera_numbers = (
        df.loc[start_index:, RERA_COLUMN]
        .dropna()
        .astype(str)
        .str.strip()
        .tolist()
    )

    print(
        f"✅ Loaded {len(rera_numbers)} RERA numbers "
        f"(starting from Excel row {START_ROW})"
    )

    # --------------------------------------------------
    # 2️⃣ PLAYWRIGHT SETUP
    # --------------------------------------------------
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            slow_mo=100
        )

        context = await browser.new_context()
        captcha_solver = CaptchaSolver()

        # --------------------------------------------------
        # 3️⃣ PROCESS EACH RERA NUMBER
        # --------------------------------------------------
        for idx, rera_no in enumerate(rera_numbers, start=START_ROW):
            print(f"\n🔎 Processing Excel Row {idx} | RERA No: {rera_no}")
            page = await context.new_page()

            try:
                # ----------------------------------------------
                # SEARCH PAGE
                # ----------------------------------------------
                await page.goto(SEARCH_URL, wait_until="domcontentloaded")

                await page.fill(
                    "input[placeholder='Project Name/ MahaRERA Registration Number']",
                    rera_no
                )

                await page.get_by_role("button", name="Search").click()
                await page.wait_for_selector("text=View Details", timeout=30000)

                # ----------------------------------------------
                # OPEN VIEW DETAILS (NEW TAB)
                # ----------------------------------------------
                async with context.expect_page() as new_tab:
                    await page.get_by_role("link", name="View Details").click()

                project_page = await new_tab.value
                await project_page.bring_to_front()

                # ----------------------------------------------
                # CAPTCHA HANDLING WITH AUTO RETRY
                # ----------------------------------------------
                try:
                    await project_page.wait_for_selector(
                        CAPTCHA_CANVAS,
                        timeout=5000
                    )

                    print("🧠 CAPTCHA detected — starting auto solve")

                    captcha_solved = False

                    for attempt in range(1, MAX_CAPTCHA_ATTEMPTS + 1):
                        print(f"🧩 CAPTCHA attempt {attempt}/{MAX_CAPTCHA_ATTEMPTS}")

                        await captcha_solver.solve_and_fill(
                            page=project_page,
                            captcha_selector=CAPTCHA_CANVAS,
                            input_selector=CAPTCHA_INPUT,
                            submit_selector=CAPTCHA_SUBMIT,
                            reg_no=rera_no
                        )

                        # 🚀 SUCCESS CHECK
                        try:
                            await project_page.wait_for_selector(
                                "div.white-box h5.card-title:has-text('Promoter Details')",
                                timeout=2500
                            )

                            captcha_solved = True
                            print("✅ CAPTCHA solved successfully")
                            break

                        except:
                            print("❌ CAPTCHA failed")

                        # ✅ HANDLE INVALID CAPTCHA MODAL
                        await handle_invalid_captcha_modal(project_page)

                        # 🔄 REFRESH CAPTCHA
                        await project_page.evaluate(
                            "document.querySelector('#captchaRefresh')?.click()"
                        )

                        await project_page.wait_for_timeout(200)

                    if not captcha_solved:
                        print("🛑 Auto CAPTCHA failed after retries")
                        input("👉 Solve CAPTCHA manually, click SUBMIT, then press ENTER")

                except:
                    print("ℹ️ No CAPTCHA on this record")

                # ----------------------------------------------
                # FINAL PROJECT PAGE
                # ----------------------------------------------
                await project_page.wait_for_url(
                    "**/public/project/view/**",
                    timeout=30000
                )

                await project_page.wait_for_selector(
                    "div.white-box h5.card-title:has-text('Promoter Details')",
                    timeout=60000
                )

                await project_page.wait_for_timeout(1500)

                # ----------------------------------------------
                # EXTRACT PROMOTER DETAILS
                # ----------------------------------------------
                extractor = DataExtracter(project_page)
                data = await extractor.extract_promoter_details()
                data["RERA No."] = rera_no

                append_to_csv(OUTPUT_CSV, data)
                print("✅ Promoter details extracted & saved")

                await project_page.close()

            except Exception as e:
                print(f"❌ Error for RERA {rera_no}: {e}")

            finally:
                await page.close()

        await browser.close()
        print("\n🎉 All records processed successfully")


# --------------------------------------------------
if __name__ == "__main__":
    asyncio.run(main())
