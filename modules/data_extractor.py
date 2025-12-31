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

    async def _read_white_box(self, title: str) -> list:
        """
        Returns list of (label, value) tuples
        """
        box = await self.page.query_selector(
            f"div.white-box:has(h5.card-title:has-text('{title}'))"
        )
        if not box:
            return []

        rows = await box.query_selector_all("div.row")
        pairs = []

        for row in rows:
            labels = await row.query_selector_all("label.form-label")
            values = await row.query_selector_all("div.text-font")

            for lbl, val in zip(labels, values):
                label = self._normalize(await lbl.inner_text())
                value = self._clean(await val.inner_text())
                pairs.append((label, value))

        return pairs

    # --------------------------------------------------
    # Main extractor (ADDRESS → PROMOTER)
    # --------------------------------------------------
    async def extract_promoter_details(self) -> dict:
        result = {
            # Address fields first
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

            # Promoter fields
            "Promoter Name": "",
            "Promoter Type": "",

            # Identifiers (END)
            "GSTIN Number": "",
            "CIN Number": "",
        }

        # ==================================================
        # 1️⃣ PROMOTER OFFICIAL COMMUNICATION ADDRESS (FIRST)
        # ==================================================
        address_pairs = await self._read_white_box(
            "Promoter Official Communication Address"
        )

        for label, value in address_pairs:
            if "unitnumber" in label:
                result["Unit Number"] = value
            elif "blocknumber" in label:
                result["Block Number"] = value
            elif "buildingname" in label or "addressline1" in label:
                result["Building Name"] = value
            elif "streetname" in label or "addressline2" in label:
                result["Street Name"] = value
            elif "locality" in label or "area" in label:
                result["Locality"] = value
            elif "landmark" in label:
                result["Landmark"] = value
            elif "state" in label:
                result["State/UT"] = value
            elif "district" in label:
                result["District"] = value
            elif "taluka" in label:
                result["Taluka"] = value
            elif "village" in label:
                result["Village"] = value
            elif "pincode" in label:
                result["Pin Code"] = value

        # ==================================================
        # 2️⃣ PROMOTER DETAILS (SECOND)
        # ==================================================
        promoter_pairs = await self._read_white_box("Promoter Details")

        for label, value in promoter_pairs:
            if "nameofcompany" in label or "nameofpromoter" in label or "nameofpartnership" in label:
                result["Promoter Name"] = value
            elif "promotertype" in label or "promotercategory" in label:
                result["Promoter Type"] = value
            elif "gstin" in label:
                result["GSTIN Number"] = value
            elif "cin" in label:
                result["CIN Number"] = value

        return result
