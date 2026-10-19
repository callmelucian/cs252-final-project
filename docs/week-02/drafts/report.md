# CS252 Project Proposal: FairPoint
## Optimal Multi-Origin Meeting Location Finder Under Budget & Travel Constraints
**Group 5** | Internal Discussion & Proposal Draft  
**Scope:** Strictly Ho Chi Minh City (HCMC) Urban Region

---

## 1. Problem Definition: Inputs, Outputs & Core Objective

The goal of **FairPoint** is to eliminate the 30-minute manual group-chat argument of *"Where should we meet?"* by automatically computing the fairest, budget-compliant meeting venue for a group starting from different locations across Ho Chi Minh City.

```
┌────────────────────────────────────────────────────────────────────────┐
│                                 INPUTS                                 │
│ 1. HCMC Location Database (POIs):                                      │
│    - Coordinates (lat, lon), Name, Full Address                        │
│    - Venue Category (cafe, restaurant, study space)                    │
│    - Verified Pricing (minimum drink/meal price, average price)        │
│    - Operating Hours per day of week (open_time, close_time)           │
│ 2. Client Group Information:                                           │
│    - N Member starting coordinates: [(lat_1, lon_1)...(lat_N, lon_N)]  │
│    - Transportation mode per member (motorbike, transit, walk)         │
│    * GEOGRAPHIC CONSTRAINT: All coordinates must be within HCMC        │
│      (Bounding Box: Lat [10.37°N - 11.16°N], Lon [106.36°E - 107.03°E])│
│ 3. Client Group Requirements:                                          │
│    - Date & Target Meeting Time Window (e.g., Saturday 14:00 - 18:00)  │
│    - Strict Budget Ceiling (e.g., <= 50,000 VND / person)              │
│    - Requested Venue Category (cafe / restaurant / workspace)          │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
                          [ FairPoint Engine ]
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                                 OUTPUT                                 │
│ Ranked list of the TOP 3 MOST SUITABLE LOCATIONS:                      │
│  - Venue details (Name, address, category, confirmed price range)      │
│  - Individual travel times for each of the N members (via road graph)  │
│  - Fairness metrics: max commute time, travel time disparity (ΔT)      │
│  - Rationale: Why this venue was chosen over others                    │
└────────────────────────────────────────────────────────────────────────┘
```

> **HCMC Geographic Boundary Constraint**: All client inputs and candidate venues are strictly restricted to Ho Chi Minh City. Any query origin outside the HCMC bounding polygon is immediately rejected with a friendly validation error.

---

## 2. Problems with Current Tools

| Tool | Core Problem | Why It Fails for Our Use Case |
| :--- | :--- | :--- |
| **Google Maps** | **Single-Origin Navigation** | • Designed for 1 person navigating $A \to B$ or "search near me".<br>• Cannot take 3+ origins and find an optimal compromise.<br>• Only provides coarse price tiers (`$`, `$$`), cannot filter `< 50,000 VND`.<br>• Finding a midpoint manually across 3 people takes 20–30 mins of trial & error. |
| **Raw LLMs** *(ChatGPT, Claude)* | **Spatial Hallucination & Stale Data** | • LLMs do not possess coordinate geometry; they invent distances and travel times.<br>• Frequently recommend cafes that permanently closed months ago.<br>• Cannot compute shortest paths over road networks or verify real-time menus. |

**Conclusion:** We need a purpose-built search tool combining a **verified local HCMC dataset** with a **deterministic spatial optimization engine**.

---

## 3. The Four Pillars of Computational Thinking

```
                      DECOMPOSITION
    ┌───────────────────────┼──────────────────────┐
    ▼                       ▼                      ▼
[ 1. Data Collection ]  [ 2. Algorithm Design ]  [ 3. Benchmark Eval ]
• OSM Overpass POIs     • Search space bounding • 50 HCMC Scenarios
• HCMC Price Scraping   • Hard constraint filter • Fairness gap (ΔT)
• Amenity tagging       • OSRM travel matrix    • Budget adherence
• Local SQLite store    • Multi-criteria ranking • Latency benchmark
```

### Pillar 1: Decomposition (3 Sub-systems)

1. **Sub-system A: Data Collection & Preprocessing**
   - **POI Extraction**: Extract cafes, study lounges, and restaurants from OpenStreetMap (OSM) via Overpass API for HCMC.
   - **Price Annotation**: Enrich venues with verified price ranges (`min_price`, `avg_price`) targeting student budgets ($\le 50,000$ VND) using delivery platforms (ShopeeFood/GrabFood) and local surveys.
   - **Attributes & Schedules**: Standardize opening hours and workspace tags (Wi-Fi, power sockets, air conditioning) into a queryable SQLite database.

2. **Sub-system B: Algorithm Design & Search Engine**
   - **Spatial Bounding**: Construct a bounding box around all $N$ member locations to avoid scanning the entire city.
   - **Constraint Filtering**: Drop venues that are closed during meeting hours, exceed the budget cap, or do not match the requested type.
   - **Travel-Time Matrix**: Query a routing engine (OSRM) to calculate true road-network travel duration for all members to all candidate venues ($N \times K$).
   - **Scoring & Selection**: Balance individual travel fairness against overall commute time to select the top 3 spots.

3. **Sub-system C: Benchmark Evaluation Framework**
   - **Automated Test Harness**: Run competing algorithms against a standardized suite of 50 group meeting scenarios across HCMC.
   - **Quantitative Comparison**: Rank algorithms based on fairness disparity reduction ($\Delta T$), worst-case individual commute ($\max T_i$), budget compliance rate, and query response latency.

---

### Pillar 2: Pattern Recognition (Intuitive & Practical)

Instead of relying on abstract mathematical theorems, we identify three intuitive patterns grounded in real-world human behavior and city travel:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                 PRACTICAL PATTERNS IN GROUP MEETING SEARCH                  │
├──────────────────────────────┬──────────────────────────────────────────────┤
│ 1. The Central Search Zone   │ In urban traffic, travel time correlates     │
│    (Distance ~ Travel Time)  │ directly with road distance. Thus, the best  │
│                              │ meeting point almost always lies near the    │
│                              │ geometric center of the group's locations.   │
├──────────────────────────────┼──────────────────────────────────────────────┤
│ 2. The Fairness Pattern      │ User satisfaction does NOT come from total   │
│    (Minimizing Time Variance)│ commute alone. Satisfaction depends on       │
│                              │ minimizing the travel time difference between│
│                              │ the fastest and slowest member (the gap).    │
├──────────────────────────────┼──────────────────────────────────────────────┤
│ 3. Common Hard Constraints   │ Budget (<= 50k), venue type, and open hours  │
│    (Filter-First Strategy)   │ are shared by everyone. They can be filtered │
│                              │ instantly BEFORE calculating any distances.  │
└──────────────────────────────┴──────────────────────────────────────────────┘
```

#### 1. Pattern 1: Travel Time Correlates with Distance $\to$ Search Near the System's Center
* **Observation**: In Ho Chi Minh City traffic, longer distances consistently take more travel time. If a venue is located on the far edge near Member 1, it will inevitably be far and slow for Member 2 and Member 3.
* **The Pattern**: The optimal compromise location will almost always lie **somewhere near the central area formed by the group members' locations**, rather than near the outskirts.
* **Engineering Impact**: We don't need to search all 2,000+ $\text{km}^2$ of HCMC. We recognize this pattern to immediately draw a bounding box around the group's central territory, safely discarding 90%+ of the city map without missing good candidates.

#### 2. Pattern 2: Travel Time Variance Determines Perceived Fairness
* **Observation**: If Member A travels 5 minutes, Member B travels 8 minutes, and Member C travels 45 minutes:
  - The *average travel time* is only $(5 + 8 + 45)/3 = 19.3$ minutes (looks acceptable on paper).
  - But in reality, **Member C feels cheated and unhappy**. The meeting plan will likely be rejected in the group chat.
* **The Pattern**: Group satisfaction is driven by **fairness**, which means **minimizing the travel time difference (variance)** between the fastest member and the slowest member:
  $$\Delta T = T_{\text{slowest}} - T_{\text{fastest}}$$
* **Engineering Impact**: Our algorithm cannot just minimize total distance. It must explicitly penalize the time gap ($\Delta T$) and the maximum commute time, ensuring everyone travels a reasonably equal amount of time.

#### 3. Pattern 3: Shared Inflexible Requirements Allow "Filter-First" Pruning
* **Observation**: Non-spatial requirements—such as a 50,000 VND budget cap, the meeting being at 14:00 on Saturday, and needing a cafe—are identical for all members in the group.
* **The Pattern**: These attributes do not depend on who lives where.
* **Engineering Impact**: We can apply database filters (SQL) on price, opening hours, and venue type **before** doing any heavy distance or routing calculations. This reduces the number of candidate venues from thousands down to just 20–50 in a few milliseconds.

---

### Pillar 3: Abstraction

To keep the system fast and computable, we strip away real-world noise and retain only decisive features:

* **What We Keep (Decisive):**
  - **Real road network duration**: Shortest-path travel times over actual HCMC streets (bridges, one-way streets, motorbike speeds), not straight-line Euclidean distance.
  - **Hard price threshold**: $P_{\min}(v) \le \text{Budget}$ (e.g., $50,000$ VND).
  - **Operating hour coverage**: Meeting interval $[t_{\text{start}}, t_{\text{end}}] \subseteq [\text{open}, \text{close}]$.
  - **Travel Disparity**: $\Delta T(v) = \max_i T(u_i, v) - \min_i T(u_i, v)$.
* **What We Abstract Away (Noise):**
  - **Complex drink menus**: Reduced to two numbers: `min_price` and `avg_price`.
  - **Micro-traffic lights**: Handled via average road segment speed profiles.
  - **Subjective aesthetics**: Reduced to verified functional tags (Wi-Fi, power outlets, quiet workspace).

---

### Pillar 4: Algorithm Design (Deep Dive)

The FairPoint search algorithm operates as a **cascading 5-stage pipeline** designed to run in under $500\text{ ms}$:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       ALGORITHM EXECUTION PIPELINE                          │
├─────────────────────────────────────────────────────────────────────────────┤
│ Step 1: Input Validation & HCMC Geographic Check                            │
│         - Verify all N coordinates fall inside HCMC bounding box.           │
│         - Check meeting hours and non-negative budget.                      │
├─────────────────────────────────────────────────────────────────────────────┤
│ Step 2: Spatial Bounding & Candidate Window                                 │
│         - Bounding Box: [min_lat - δ, max_lat + δ] x [min_lon - δ, max_lon + δ]│
│         - Buffer δ ≈ 0.025 (~2.8 km) ensures options near outer bridges.    │
├─────────────────────────────────────────────────────────────────────────────┤
│ Step 3: Database Hard Pruning (SQL)                                         │
│         - Spatial query inside Bounding Box.                                │
│         - Filters: category = 'cafe', min_price <= 50,000, is_open = True.  │
│         - Reduces citywide POIs (15,000+) to K ≈ 20 - 50 candidates.        │
├─────────────────────────────────────────────────────────────────────────────┤
│ Step 4: Batched OSRM Travel-Time Matrix Computation                         │
│         - 1 HTTP request to OSRM /table endpoint: Sources = N, Dests = K.   │
│         - Yields matrix T[N x K] of real road-network travel minutes.       │
├─────────────────────────────────────────────────────────────────────────────┤
│ Step 5: Multi-Objective Normalization & Scoring                             │
│         - Normalize MaxTime, AvgTime, Spread ΔT into [0, 1].                │
│         - Score = 0.35*MaxTime + 0.30*AvgTime + 0.25*Spread - 0.10*Rating.  │
│         - Sort ascending; return TOP 3 locations with route explanations.   │
└─────────────────────────────────────────────────────────────────────────────┘
```

#### The Multi-Objective Scoring Formulation:
For each surviving candidate venue $v \in \{v_1 \dots v_K\}$, we extract its travel time vector from the OSRM matrix:
$$\mathbf{T}(v) = [T(u_1, v), T(u_2, v), \dots, T(u_N, v)]$$

We calculate three spatial quantities:
1. **Worst-Case Commute**: $M(v) = \max_{i} T(u_i, v)$
2. **Average Commute**: $A(v) = \frac{1}{N} \sum_{i=1}^N T(u_i, v)$
3. **Disparity Spread**: $S(v) = \max_i T(u_i, v) - \min_i T(u_i, v)$

Because minutes, ratings (1–5 stars), and prices have different units, we apply **Min-Max Normalization** across the $K$ candidates:
$$\widehat{X}(v) = \frac{X(v) - \min_{k} X(v_k)}{\max_k X(v_k) - \min_k X(v_k)}$$

The final penalty score is:
$$\text{Score}(v) = 0.35 \cdot \widehat{M}(v) + 0.30 \cdot \widehat{A}(v) + 0.25 \cdot \widehat{S}(v) - 0.10 \cdot \widehat{R}(v)$$

* **Why this weighting?**
  - $0.35 \cdot \widehat{M}$ ensures no single member travels an unreasonable time (Egalitarian fairness).
  - $0.30 \cdot \widehat{A}$ prevents picking a venue where everyone travels 40 minutes just to be equal (Utilitarian efficiency).
  - $0.25 \cdot \widehat{S}$ minimizes the gap so all members feel treated fairly.
  - $-0.10 \cdot \widehat{R}$ acts as a tie-breaker favoring higher-rated venues.
* **The output:** Venues with the **lowest 3 scores** are selected.

#### Fallback Handling (Zero-Results Strategy):
If Step 3 yields 0 candidates (e.g., meeting at 23:00 with a strict 30,000 VND budget):
- The algorithm relaxes constraints in order: (1) expand spatial buffer $\delta \to 1.5\delta$, (2) relax budget by $+15,000$ VND.
- The system returns the top candidates alongside an explicit explanation: *"No cafes found under 30k VND open after 22:00 in this area; expanded search to 45k VND to find these 3 options."*

---

## 4. Candidate Solutions to Explore & Compare

We propose **four distinct solution approaches** to implement and benchmark:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       CANDIDATE SOLUTION DIRECTIONS                         │
├──────────────────────────────┬──────────────────────────────────────────────┤
│ Solution 1: Deterministic    │ • PostGIS / SQLite + OSRM Matrix API         │
│ Database + Scoring Engine    │ • Pros: Ultra fast (<200ms), 100% reliable   │
│ (Our Primary Baseline)       │ • Cons: Relies on structured database schema │
├──────────────────────────────┼──────────────────────────────────────────────┤
│ Solution 2: Isochrone        │ • Generates travel-time polygons per user,   │
│ Polygon Intersection         │   finds overlapping area, queries inside     │
│                              │ • Pros: Highly visual, reduces search space  │
│                              │ • Cons: Polygons can be disjoint if group far│
├──────────────────────────────┼──────────────────────────────────────────────┤
│ Solution 3: Multi-Objective  │ • Evaluates a full Pareto Frontier           │
│ Evolutionary (NSGA-II)       │   (Option A: Fairest; Option B: Cheapest)    │
│                              │ • Pros: Gives users meaningful trade-offs    │
│                              │ • Cons: Higher computation overhead          │
├──────────────────────────────┼──────────────────────────────────────────────┤
│ Solution 4: Hybrid Spatial   │ • Spatial engine calculates valid candidates │
│ Engine + LLM Agent           │ • LLM parses fuzzy prompt & writes rationale │
│                              │ • Pros: Conversational UI, explains choices  │
│                              │ • Cons: Slower (2–4s), external API cost     │
└──────────────────────────────┴──────────────────────────────────────────────┘
```

---

## 5. Definition of "Better" (Evaluation Benchmarks)

| Metric | Current Status Quo (Google Maps / Manual) | Target for FairPoint (Our Benchmark) |
| :--- | :--- | :--- |
| **Budget Compliance** | Unchecked (~50% fail budget) | **100% of Top 3 have drinks $\le 50,000$ VND** |
| **Fairness Disparity** ($\Delta T$) | 20 – 35 minutes gap | **$\le 10$ minutes gap** ($\ge 50\%$ improvement) |
| **Search Time** | 15 – 30 minutes of group debate | **$< 1.5$ seconds automated response** |
| **Geographic Scope** | Global (unbounded) | **Strictly validated within HCMC** |
| **Route Feasibility** | Often ignores river bridges/traffic | **100% verified on road graph (OSRM)** |

---

## 6. Action Items for Team Discussion

1. **Dataset Scope**: Confirm restricting data collection to HCMC's university clusters (D1, D3, D5, D10, Thu Duc).
2. **Routing Setup**: Decide between local OSRM Docker container (offline, instant) vs OpenRouteService API.
3. **Weight Calibration**: Confirm default weights ($0.35$ max time, $0.30$ avg time, $0.25$ spread, $0.10$ rating) or add an interactive slider in the UI.
