# 3-minute demo script (placement interview / viva)

**0:00 - Problem (20 s).** "Airports Authority of India asked for a tool that estimates the search area for a missing aircraft from its
last known position. I built a planner that does dead reckoning, models uncertainty, and produces a search plan."

**0:20 - Input (20 s).** Click *Load synthetic demo*. Point at units: "Every field has explicit units, and errors are readable:" type
latitude 120 or `nan` to show the message.

**0:40 - The key insight (40 s).** Open the calculation log. "Speed x time says 309 km; with a 25 kt crosswind the real ground track is
245 degrees at 235 kt, so 290 km. Ignoring wind is 19 km off before any uncertainty." (Numbers are in docs/WORKED_EXAMPLE.md.)

**1:20 - Uncertainty (40 s).** Show heatmap + 50/90/99 % contours. "5,000 Monte-Carlo tracks vary heading, speed, wind, turns and LKP error.
The 95 % ellipse comes from a Gaussian fit. I also show a hand-checkable deterministic radius beside it, and explain why they differ."

**2:00 - Search plan (30 s).** Switch pattern: parallel -> sector. "Notice *overlap %*: sector search re-covers the datum, so effort overstates
coverage. I compute unique coverage from the union of swept corridors. And coverage is not POD; POD is a separate, labelled approximation."

**2:30 - Which assumptions matter? (20 s).** Open *Search Area Calculator* -> sensitivity chart. "Turn and speed error move the area about a third either way;
LKP error barely matters. So I made them editable." Then *Search Sub-Areas*: switch layout north-up -> equal-probability: "36.8 % in one cell becomes 10.6 % in each."

**2:45 - Search updating (15 s).** In *Search Sub-Areas* tick the centre cell Done with POD 70 %: "We searched it and found nothing, so its probability drops and the rest rises; the tool ranks the next cell per km2."

**2:50 - Engineering (10 s).** Export PDF. "Pure `core/` package, a large test suite (run `pytest` and quote the real count) incl. property-based and a regression pinned to a worked example,
CI, Docker, rate limiting. It's a prototype, not validated against IAMSAR, and the README says so."

**Backup plans:** no internet -> run `make vendor` beforehand (map tiles still need internet; say so). Laptop dies -> keep the PDF and screenshots.
