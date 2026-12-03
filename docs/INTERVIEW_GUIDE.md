# Interview guide: questions you should expect (with honest answers)

## Domain and design
1. **What problem does it solve?** Given LKP, speed, heading, elapsed time and wind, it estimates where the aircraft may be, builds a confidence-based search area, and plans coverage and search patterns.
2. **Why not just speed x time?** Wind changes ground speed and track. In the demo the naive distance is 308.7 km vs 289.8 km real (docs/WORKED_EXAMPLE.md).
3. **Why Monte-Carlo?** Heading, speed, wind and position errors combine non-linearly over time; sampling gets a joint distribution without deriving it analytically. Fixed seed = reproducible.
4. **Why fit a Gaussian and use an ellipse?** The sample cloud is close to elliptical; a Gaussian gives a closed-form confidence ellipse (`k = sqrt(-2 ln(1-p))`). Circle and convex-hull alternatives are offered.
5. **Why an azimuthal-equidistant local frame?** Buffering/clipping need Cartesian geometry; distances from the datum are exact in that projection. Areas are computed on the ellipsoid, not in the projection.
6. **Coverage vs POD vs POS?** Coverage = geometry (how much ground the sweeps touch). POD = chance of detecting the target if it's there (model). POS = POC x POD. They're different numbers and the UI keeps them apart.
7. **Why report effort, unique coverage and overlap?** Effort = length x W counts overlap; unique coverage is the union of corridors. Sector search has large overlap.
8. **How is the deterministic check different?** `E = sqrt(sum of squared error terms)`, `R = 1.1 E`; hand-checkable but ~1-sigma, so smaller than a 95 % region. It's a sanity check, not a replacement.
9. **What does it NOT do?** Sea drift/leeway, terrain, variable winds, validated POD tables, multi-asset optimisation. Listed in README "Limitations".
10. **How would you validate it?** Compare against IAMSAR worked examples and historical cases with SMC input; calibrate uncertainty defaults from flight-recorder data.
11. **Which assumption matters most, and how do you know?** The sensitivity analysis scales each error term to 50 % / 150 % with the seed fixed. In the demo the 3 deg turn-per-segment assumption moves the 95 % area by -26 % / +38 %, with speed error nearly as large (-29 % / +35 %); LKP error barely matters (about 5 % swing). So the area is driven by assumed error terms, not by the inputs, which is why they are editable and why I would calibrate them from real flight data before any operational claim.
12. **Why is the ellipse longest across the track?** Heading bias and turns accumulate sideways (cross-track 1-sigma 44 km) faster than speed error accumulates along the track (19 km). The covariance major axis is therefore roughly perpendicular to the track, so I align sub-area grids to the covariance axis rather than the track.
13. **Why equal-probability sub-areas?** A plain grid put 36.8 % of the probability in one cell and 0.5 % in a corner. Cutting at quantiles of the simulated tracks gives every cell the same share (10.6 % in the demo) so assets can be allocated by likelihood. Cells stay convex so the patterns still fit.
14. **What are the limits of the sensitivity analysis?** One-at-a-time scaling ignores interactions, and it only varies the drivers the model has. It ranks assumptions; it does not validate them.

## Engineering
11. **Why is `core/` separate from Flask?** Testability and reuse; no request context needed to test maths.
12. **What bug did you find and fix?** NaN passed `lo <= v <= hi` checks because every comparison with NaN is false; fixed with `math.isfinite` and a property-based test (Hypothesis) that throws garbage at the validator.
13. **How do you know the maths is right?** Unit tests on known identities (1 deg lat = 110.57 km at the equator, circle area vs pi r^2, wind conventions), a regression pinned to a hand calculation, and geometry invariants (routes stay inside the region).
14. **Security measures?** Input validation, request-size cap, rate limit, JSON-only errors, output escaping in the UI, sub-area state sanitised before storage, non-root Docker user.
15. **What breaks at scale?** CPU-bound endpoint, in-memory limiter, SQLite single writer. Fix: more workers, Redis, Postgres, cache by payload hash.
16. **Why SQLite?** Zero setup for a prototype; the DB layer is 60 lines and swappable.
17. **How do you test the PDF?** Assert it returns `%PDF` for all shapes including degenerate near-zero uncertainty (a past crash).
18. **What would you do next?** Leeway/sea drift, probability-map updating after unsuccessful searches, multi-asset allocation, offline tiles.

## Behavioural
19. **Hardest part?** Keeping geometry honest (projections, clipping, overlap) and labelling model limits without overclaiming.
20. **What did you learn?** Separating pure computation from I/O, writing regression tests from hand calculations, and documenting assumptions.
