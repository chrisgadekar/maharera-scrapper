import asyncio
import csv
import os
import pandas as pd
from playwright.async_api import async_playwright

from modules.data_extractor import DataExtracter

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------
EXCEL_FILE = "data/input/Promoter office address.xlsx"
OUTPUT_CSV = "data/output/promoter_details.csv"

SEARCH_URL = "https://maharera.maharashtra.gov.in/projects-search-result"
RERA_COLUMN = "RERA No."
START_ROW = 3

SESSION_FILE = "session.json"

CAPTCHA_CANVAS = "#captcahCanvas"
PROMOTER_BOX_SELECTOR = (
    "div.white-box:has(h5.card-title:has-text('Promoter Details'))"
)

# --------------------------------------------------
# CSV APPEND HELPER
# --------------------------------------------------
def append_to_csv(path: str, row: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    file_exists = os.path.isfile(path)

    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=row.keys())
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)

# --------------------------------------------------
async def main():
    # --------------------------------------------------
    # LOAD EXCEL
    # --------------------------------------------------
    df = pd.read_excel(EXCEL_FILE)

    if RERA_COLUMN not in df.columns:
        raise ValueError(f"Missing column '{RERA_COLUMN}'")

    start_index = max(START_ROW - 2, 0)
    rera_numbers = (
        df.loc[start_index:, RERA_COLUMN]
        .dropna()
        .astype(str)
        .str.strip()
        .tolist()
    )

    print(f"✅ Loaded {len(rera_numbers)} RERA numbers")

    # --------------------------------------------------
    # PLAYWRIGHT + SESSION REUSE
    # --------------------------------------------------
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            slow_mo=300
        )

        if os.path.exists(SESSION_FILE):
            print("🔁 Reusing existing session")
            context = await browser.new_context(storage_state=SESSION_FILE)
        else:
            print("🆕 Starting fresh session")
            context = await browser.new_context()

        # --------------------------------------------------
        # PROCESS EACH RERA
        # --------------------------------------------------
        for excel_row, rera_no in enumerate(rera_numbers, start=START_ROW):
            print(f"\n🔎 Excel Row {excel_row} | RERA No: {rera_no}")

            search_page = await context.new_page()

            try:
                # ------------------------------------------
                # SEARCH PAGE
                # ------------------------------------------
                await search_page.goto(
                    SEARCH_URL,
                    wait_until="domcontentloaded"
                )

                await search_page.fill(
                    "input[placeholder='Project Name/ MahaRERA Registration Number']",
                    rera_no
                )

                await search_page.get_by_role("button", name="Search").click()
                await search_page.wait_for_selector("text=View Details", timeout=30000)

                # ------------------------------------------
                # OPEN PROJECT (NEW TAB)
                # ------------------------------------------
                async with context.expect_page() as new_tab:
                    await search_page.get_by_role("link", name="View Details").click()

                project_page = await new_tab.value
                await project_page.bring_to_front()

                # ------------------------------------------
                # YES CONFIRMATION
                # ------------------------------------------
                try:
                    await project_page.locator(
                        ".dialog-inner button",
                        has_text="Yes"
                    ).click(timeout=3000)
                    print("➡️ Confirmation popup accepted")
                except:
                    print("ℹ️ No confirmation popup")

                # ------------------------------------------
                # CAPTCHA (MANUAL)
                # ------------------------------------------
                try:
                    await project_page.wait_for_selector(
                        CAPTCHA_CANVAS,
                        timeout=5000
                    )
                    print("🧠 CAPTCHA detected — solve manually")
                except:
                    print("ℹ️ No CAPTCHA on this record")

                # ------------------------------------------
                # WAIT FOR PROMOTER BOX (ATTACHED)
                # ------------------------------------------
                print("⏳ Waiting for promoter details container...")
                await project_page.wait_for_selector(
                    PROMOTER_BOX_SELECTOR,
                    state="attached",
                    timeout=30000
                )

                # ------------------------------------------
                # FORCE LAZY RENDER (CRITICAL)
                # ------------------------------------------
                promoter_box = project_page.locator(PROMOTER_BOX_SELECTOR)
                await promoter_box.scroll_into_view_if_needed()
                await project_page.wait_for_timeout(1500)

                # ------------------------------------------
                # EXTRACT DATA
                # ------------------------------------------
                extractor = DataExtracter(project_page)
                data = await extractor.extract_promoter_details()

                if not data:
                    raise Exception("Promoter details empty after render")

                data["RERA No."] = rera_no
                append_to_csv(OUTPUT_CSV, data)

                print("✅ Promoter details extracted & saved")

                # ------------------------------------------
                # SAVE SESSION
                # ------------------------------------------
                await context.storage_state(path=SESSION_FILE)

                await project_page.close()

                # ------------------------------------------
                # HUMAN PACING (SESSION PRESERVATION)
                # ------------------------------------------
                await search_page.wait_for_timeout(2000)
                if excel_row % 10 == 0:
                    print("⏸ Human pause to preserve session")
                    await search_page.wait_for_timeout(10000)

            except Exception as e:
                print(f"❌ Error for RERA {rera_no}: {e}")

            finally:
                if not search_page.is_closed():
                    await search_page.close()

        await browser.close()
        print("\n🎉 All records processed successfully")

# --------------------------------------------------
if __name__ == "__main__":
    asyncio.run(main())
