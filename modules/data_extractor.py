class DataExtracter:
    def __init__(self, page):
        self.page = page

    async def extract_promoter_details(self) -> dict:
        """
        Extract ONLY:
        - Promoter Details
        - Promoter Official Communication Address
        Excludes Project Address Details completely.
        """
        data = {}

        # 1️⃣ Locate the white-box that contains "Promoter Details"
        promoter_box = await self.page.query_selector(
            "div.white-box:has(h5.card-title:has-text('Promoter Details'))"
        )

        if not promoter_box:
            return data

        # 2️⃣ Extract all rows ONLY from this box
        rows = await promoter_box.query_selector_all("div.row")

        for row in rows:
            label_el = await row.query_selector("label.form-label")
            value_el = await row.query_selector("div.col-8 div.text-font")

            if not label_el or not value_el:
                continue

            label = (await label_el.inner_text()).strip()
            value = (await value_el.inner_text()).strip()

            if label and value:
                data[label] = value

        # 3️⃣ Normalize promoter name
        if "Name of Company" in data:
            data["Promoter Name"] = data.pop("Name of Company")
        elif "Name of Partnership" in data:
            data["Promoter Name"] = data.pop("Name of Partnership")

        return data
