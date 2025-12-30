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

# 🔁 START FROM THIS EXCEL ROW (1 = header)
START_ROW = 80

# CAPTCHA SELECTORS
CAPTCHA_CANVAS = "#captcahCanvas"
CAPTCHA_INPUT = "input[name='captcha']"
CAPTCHA_SUBMIT = "button.next"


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
    # 1️⃣ LOAD EXCEL & APPLY START ROW LOGIC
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
            slow_mo=300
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

                # ----------------------------------------------
                # YES CONFIRMATION POPUP (IF PRESENT)
                # ----------------------------------------------
                try:
                    await page.wait_for_selector(
                        "text=You are about to proceed",
                        timeout=3000
                    )
                    await page.get_by_role("button", name="Yes").click()
                    print("➡️ Confirmation popup accepted")
                except:
                    print("ℹ️ No confirmation popup")

                project_page = await new_tab.value
                await project_page.bring_to_front()

                # ----------------------------------------------
                # CAPTCHA HANDLING (AUTO RETRY)
                # ----------------------------------------------
                try:
                    await project_page.wait_for_selector(
                        CAPTCHA_CANVAS,
                        timeout=5000
                    )

                    print("🧠 CAPTCHA detected — attempting auto solve")

                    MAX_CAPTCHA_ATTEMPTS = 6
                    captcha_solved = False

                    for attempt in range(1, MAX_CAPTCHA_ATTEMPTS + 1):
                        print(f"🧩 CAPTCHA attempt {attempt}/{MAX_CAPTCHA_ATTEMPTS}")

                        solved = await captcha_solver.solve_and_fill(
                            page=project_page,
                            captcha_selector=CAPTCHA_CANVAS,
                            input_selector=CAPTCHA_INPUT,
                            submit_selector=CAPTCHA_SUBMIT,
                            reg_no=rera_no
                        )

                        if solved:
                            try:
                                await project_page.wait_for_selector(
                                    "div.white-box h5.card-title:has-text('Promoter Details')",
                                    timeout=8000
                                )
                                captcha_solved = True
                                print("✅ CAPTCHA solved successfully")
                                break
                            except:
                                print("❌ CAPTCHA incorrect — retrying")

                        try:
                            await project_page.click("#captchaRefresh")
                        except:
                            pass

                        await project_page.wait_for_timeout(1500)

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

                await project_page.wait_for_timeout(2000)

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
