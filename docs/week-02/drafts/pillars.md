# Decomposition
- Query & Location Extraction: Extract key information from user input (origins, budget, preferences) and convert district or landmark names into reference coordinates.
- Candidate Filtering: Eliminate venues from the dataset that fail strict requirements (e.g., exceeding budget, lacking requested dietary options).
- Travel Fairness Calculation: Evaluate how evenly travel distance is distributed among all members to avoid penalizing members who live far away.
- Multi-Criteria Ranking: Combine distance fairness with other venue factors (price, rating, work-friendly environment) to pick top recommendations.
- Output & Presentation: Display suggested venues on an interactive map alongside a brief explanation of why they were chosen.

# Pattern Recognition
- Center vs. Outlier Trade-off: Notice that choosing a location near the majority often unfairly burdens members coming from distant districts.
- Conflicting Venue Attributes: Identify typical trade-offs in city venues (e.g., central locations are often pricier; budget-friendly places may lack quiet spaces or power outlets).
- Predictable User Requests: Recognize that group meeting queries generally follow common structures: member locations, spending limit, and activity needs.
- Urban Transit Hubs: Observe that cross-district travel in Ho Chi Minh City naturally flows through central connector districts (e.g., District 1, 3, Bình Thạnh) due to natural waterways and bridges.

# Abstraction
- Simplified Venue Profile: Represent each cafe or eatery using only essential attributes: coordinates, price range, rating, and basic tags (e.g., vegetarian, workspace).
- Estimated Travel Distance: Model travel effort using coordinate-based distance formulas rather than querying real-time navigation APIs for every candidate.
- Group Meeting Request: Abstract group inputs into a target coordinate list and a set of shared constraints.
- Fairness Indicator: Represent geographic fairness as a balance between keeping total travel reasonable and minimizing the longest individual journey.

# Algorithm Design
- Step 0 (Hybrid Data Pipeline): Extract base geographic coordinates and venue names from OpenStreetMap (OSM) via Overpass API across target districts, then enrich them with a curated local dataset containing student-centric attributes (budget ranges, dietary options, workspace suitability).
- Step 1 (Input Parsing): Extract origin locations and preference filters from the user's input.
- Step 2 (Filtering): Prune the venue list down to candidates that satisfy mandatory requirements.
- Step 3 (Scoring): Compute a combined score for each remaining venue based on travel fairness, price alignment, and ratings.
- Step 4 (Recommendation): Select and display the top-ranked venues with basic map coordinates and rationale.