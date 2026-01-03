import re


class DataExtracter:
    def __init__(self, page):
        self.page = page

    # --------------------------------------------------
    # Helpers
    # --------------------------------------------------
    def _normalize(self, text: str) -> str:
        return re.sub(r"[^a-z0-9]", "", text.lower())

    def _clean(self, text: str) -> str:
        if not text:
            return ""
        return " ".join(text.split()).strip()

    # --------------------------------------------------
    # ADDRESS READER (row-based)
    # --------------------------------------------------
    async def _read_address_box(self) -> list:
        box = await self.page.query_selector(
            "div.white-box:has(h5.card-title:has-text('Promoter Official Communication Address'))"
        )
        if not box:
            return []

        rows = await box.query_selector_all("div.row")
        pairs = []

        for row in rows:
            label_el = await row.query_selector("label.form-label")
            value_el = await row.query_selector("div.text-font")

            if not label_el or not value_el:
                continue

            label = self._normalize(await label_el.inner_text())
            value = self._clean(await value_el.inner_text())

            if value:
                pairs.append((label, value))

        return pairs

    # --------------------------------------------------
    # PROMOTER READER (wh-based, Angular-safe)
    # --------------------------------------------------
    async def _read_promoter_box(self) -> list:
        box = await self.page.query_selector(
            "div.white-box:has(h5.card-title:has-text('Promoter Details'))"
        )
        if not box:
            return []

        fields = await box.query_selector_all("div.wh")
        pairs = []

        for field in fields:
            label_el = await field.query_selector("label.form-label")
            value_el = await field.query_selector("div.text-font")

            if not label_el or not value_el:
                continue

            label = self._normalize(await label_el.inner_text())
            value = self._clean(await value_el.inner_text())

            if value:
                pairs.append((label, value))

        return pairs

    # --------------------------------------------------
    # MAIN EXTRACTOR
    # --------------------------------------------------
    async def extract_promoter_details(self) -> dict:
        result = {
            # Address
            "Unit Number": "",
            "Block Number": "",
            "Building Name": "",
            "Street Name": "",
            "Locality": "",
            "Landmark": "",
            "State/UT": "",
            "District": "",
            "Taluka": "",
            "Village": "",
            "Pin Code": "",

            # Promoter
            "Promoter Name": "",
            "Promoter Type": "",

            # IDs
            "GSTIN Number": "",
            "CIN Number": "",
        }

        # ==================================================
        # 1️⃣ ADDRESS (FIXED)
        # ==================================================
        address_pairs = await self._read_address_box()

        for label, value in address_pairs:
            if label == "unitnumber":
                result["Unit Number"] = value
            elif label == "blocknumber":
                result["Block Number"] = value
            elif label in ["buildingname", "addressline1"]:
                result["Building Name"] = value
            elif label in ["streetname", "addressline2"]:
                result["Street Name"] = value
            elif label in ["locality", "area"]:
                result["Locality"] = value
            elif label == "landmark":
                result["Landmark"] = value
            elif label == "state":
                result["State/UT"] = value
            elif label == "district":
                result["District"] = value
            elif label == "taluka":
                result["Taluka"] = value
            elif label == "village":
                result["Village"] = value
            elif label == "pincode":
                result["Pin Code"] = value

        # ==================================================
        # 2️⃣ PROMOTER DETAILS (FIXED)
        # ==================================================
        promoter_pairs = await self._read_promoter_box()

        first_name = ""
        last_name = ""

        for label, value in promoter_pairs:
            if label == "firstname":
                first_name = value
            elif label == "lastname":
                last_name = value
            elif label in ["nameofcompany", "nameofpromoter", "nameofpartnership"]:
                result["Promoter Name"] = value
            elif "father" in label:
                continue
            elif "promotertype" in label:
                result["Promoter Type"] = value
            elif "gstin" in label:
                result["GSTIN Number"] = value
            elif "cin" in label:
                result["CIN Number"] = value

        # ==================================================
        # 3️⃣ FINAL NAME RESOLUTION
        # ==================================================
        if not result["Promoter Name"] and first_name and last_name:
            result["Promoter Name"] = f"{first_name} {last_name}"

        return result
