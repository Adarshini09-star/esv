# Data request to the Central Water Commission (draft for the project guide)

This is a draft for the team to adapt and send through the project guide and college. TerraSense does not send it.

---

**Subject:** Request for historical river water-level data for academic research (155 INDOFLOODS gauge stations)

Respected Sir/Madam,

We are students at [college], working under the guidance of [guide's name and designation] on a research project. The project studies historical floods at the gauge stations listed in the INDOFLOODS database (Kuntla & Saharia, IIT Delhi, 2025). The data will be used only for academic research and teaching, and will not be redistributed.

**1. Daily water levels (main request).** We request daily river water-level observations for the 155 stations in the attached list, for **1 January 1991 to 31 December 2020**, together with:

- the CWC station code of each station;
- the time of each reading, or how the daily value is defined (for example the 08:00 reading or a daily mean);
- the water level in metres and the gauge datum it refers to, including any datum changes and their dates;
- any data-quality flag or remark recorded with each reading;
- which days have no reading, and the reason where known;
- the warning level and danger level of each station, with the dates of any revision during the period;
- the source and the terms of use of the data.

**2. Hourly monsoon readings (separate question).** We understand that gauges are read hourly during the monsoon. Could historical hourly readings for June–September of the same period be provided for the same stations? If they cannot, the daily data alone is still very valuable to us.

We can receive the data in any format convenient to you. We are happy to follow any data-use agreement. Thank you for considering this request.

Yours faithfully,
[names, roll numbers, contact details]
[guide's name, designation, signature]

Attachment: list of the 155 stations, with the INDOFLOODS gauge number, station name, river, state and coordinates (export from `backend/forecast/artifacts/station_catalog.csv`).

---

**For the team.** The Phase 1 audit (CWC_DOWNLOAD_PRIORITY.md in the Member 1 handover) suggests an order if partial delivery is offered:
1. Krishna (30 gauges)
2. Cauvery (15)
3. Godavari (14)
4. West-flowing rivers from Tadri to Kanyakumari (32)
5. Tapi (7)
6. The rest

Some basins' data may be classified, and 59 further gauges in the INDOFLOODS metadata are marked Restricted. Record the licence exactly as given in `delivery.json`.
