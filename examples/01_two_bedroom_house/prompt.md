# Two-bedroom house

Base prompt: “Using the example site and brief, build a one-story two-bedroom house in Revit. Respect the setbacks and landscape the lot.”

For the recorded final design, from the clone root run `python scripts/replay.py`. It builds the base model, plants ten trees, applies green walls, shutters and a picket fence, adds the garage/driveway and privacy fence, then the solar array and pool. Finally the modern preset removes the shutters; the replay keeps the green walls, adds the mailbox and restores the cedar privacy fence. A fresh run writes to `outputs/`. Rebuilds replace demo files; archive prior work first. Never point the workflow at a production document.

## Acceptance by a licensed tester (not covered by offline tests)

- [ ] Both preflight routes pass and the MCP returns the expected Revit version and document.
- [ ] The entire replay exits successfully. Open the RVT; verify the two bedrooms and plan layout against the brief, and measure front, rear and side clearances for the house and additions. Do not interpret element counts as a zoning sign-off.
- [ ] Inspect the green modern exterior, garage and driveway, eight solar panels, pool/deck, mailbox and privacy fence. Check tree clearances and confirm the requested final tree count.
- [ ] Open the PDF, verify sheets A-101 and A-201 are legible, and compare their views to the saved model. Record the checkout revision, software versions and any deviations. Redact personal and project metadata before sharing artifacts.
