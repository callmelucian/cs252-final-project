---
marp: true
theme: default
paginate: true
header: "CS252 - Final Project Proposal | Group 5"
footer: "Optimal Multi-Origin Meeting Point Search System"
style: |
  section {
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    font-size: 1.35rem;
    padding: 40px;
  }
  h1 {
    color: #1a73e8;
  }
  h2 {
    color: #185abc;
    border-bottom: 2px solid #e8eaed;
    padding-bottom: 8px;
  }
  h3 {
    color: #202124;
  }
  code {
    background: #f1f3f4;
    color: #d93025;
  }
  .highlight {
    background-color: #e8f0fe;
    padding: 10px;
    border-left: 5px solid #1a73e8;
    border-radius: 4px;
  }
  .columns {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 1rem;
  }
---

<!-- Slide 1: Title Slide -->
# FairPoint: Multi-Origin Optimal Meeting Search
### Project Proposal Presentation
**Course:** CS252 - Computational Thinking  
**Team:** Group 5  
**Topic:** Intelligent Spatial Multi-Origin Location Search & Recommendation Under Budget & Travel Fairness Constraints  

---

<!-- Slide 2: Agenda -->
## Table of Contents

1. **The Ill-Defined Problem**: Why current tools fail
2. **The Well-Defined Problem**: Mathematical formulation & metrics
3. **The Four Pillars of Computational Thinking**:
   - Decomposition
   - Pattern Recognition
   - Abstraction
   - Algorithm Design
4. **Proposed Solution Architectures & Exploration Directions**
5. **Quality Benchmarks**: "How good does our system need to be?"
6. **Next Steps & Roadmap**

---

<!-- Slide 3: Motivation & Real-world Context -->
## Real-World Motivation: The "Where Should We Meet?" Dilemma

* **Scenario**: 3 to 6 team members or friends located across Ho Chi Minh City want to meet for a 4-hour study session.
* **Requirements**:
  - A quiet coffee shop or workspace.
  - Budget-friendly: drink or entrance fee under **50,000 VND / person**.
  - Must have stable Wi-Fi and power outlets.
  - Fair travel time for everyone (no one should travel 45 mins while others travel 5 mins).
* **The Manual Friction**:
  - Endless back-and-forth messaging in group chats.
  - Manually checking distances on Google Maps one-by-one.
  - Guessing menu prices and parking availability.

---

<!-- Slide 4: The Ill-Defined Problem -->
## 1. The Ill-Defined Problem

### Initial User Statement:
> *"Find a good cafe or workspace for 3 people coming from different places that is cheap (under 50k VND) and fair for everyone to travel to."*

### Why is this Problem "Ill-Defined"?
* **Ambiguous Terms**: What does *"good"*, *"fair"*, or *"cheap"* mean mathematically?
* **Uncertain Commute Modality**: Are users driving motorbikes, walking, taking buses, or booking Grab?
* **Subjective Trade-offs**: Is it better to minimize total team travel time, or minimize the maximum travel time of the unluckiest person?
* **Dynamic & Incomplete Data**: Drink prices, opening hours, seat availability, and noise levels are rarely standardized or indexed in traditional map APIs.

---

<!-- Slide 5: The Ill-Defined Problem - Why Existing Tools Fail -->
## Why Google Maps and LLMs Fall Short

<div class="columns">
<div>

### Google Maps Limitations
* **Single-Origin Bias**: Designed for point $A \to B$ navigation or "near me" radius searches.
* **No Fair Group Optimization**: Cannot compute a fair centroid across $N$ disparate origins.
* **Inflexible Attribute Filtering**: Cannot filter by strict budget threshold (e.g., `< 50,000 VND`) or granular amenities (e.g., quiet, power outlets).

</div>
<div>

### Raw LLM (ChatGPT / Claude) Limitations
* **Spatial Hallucinations**: Fabricates distances, routes, and travel times.
* **Outdated / Missing Local Data**: Lacks up-to-date pricing, menu changes, and opening hours for local Vietnamese cafes.
* **Poor Graph Calculation**: Cannot solve Fermat-Weber / shortest-path graph optimization accurately.

</div>
</div>

---

<!-- Slide 6: The Well-Defined Problem - Formalization -->
## 2. The Well-Defined Problem: Mathematical Formulation

### Given:
1. **Origins**: A set of $N$ user locations $U = \{u_1, u_2, \dots, u_N\}$ where $u_i = (\text{lat}_i, \text{lon}_i)$, with transportation modes $M_i$.
2. **Candidates**: A set of candidate venues $V = \{v_1, v_2, \dots, v_K\}$ within a bounded geographic bounding box.
3. **Venue Metadata**: For each $v_j \in V$, attributes include:
   - Location $(\text{lat}_j, \text{lon}_j)$
   - Price range / min item cost $P(v_j)$
   - Amenities vector $A(v_j) \in \{0, 1\}^m$ (Wi-Fi, outlets, parking fee, noise level)
   - Operating hours $H(v_j)$

---

<!-- Slide 7: The Well-Defined Problem - Objectives & Constraints -->
## Objective Functions & Constraints

### Constraints:
* **Budget Constraint (Hard)**: $\text{MinCost}(v) \le B_{\max}$ (e.g., $\le 50,000\text{ VND}$).
* **Operating Hours (Hard)**: $[t_{\text{start}}, t_{\text{end}}] \subseteq H(v)$.
* **Amenity Filter (Hard/Soft)**: $\text{CosineSimilarity}(A(v), A_{\text{required}}) \ge \tau$.

### Optimization Objectives:
1. **Egalitarian Fairness (Minimax Travel Time)**:
   $$\min_{v \in V} \max_{i \in \{1 \dots N\}} T(u_i, v, M_i)$$
   *(Minimizes the longest travel time among all group members)*
2. **Utilitarian Efficiency (Total Travel Time)**:
   $$\min_{v \in V} \sum_{i=1}^N T(u_i, v, M_i)$$
3. **Composite Scoring Function**:
   $$S(v) = w_1 \cdot \text{FairnessScore}(v) + w_2 \cdot \text{TotalTimeScore}(v) + w_3 \cdot \text{RatingScore}(v)$$

---

<!-- Slide 8: The Four Pillars - Overview -->
## 3. The Four Pillars of Computational Thinking

```
+-------------------------------------------------------------------+
|                     COMPUTATIONAL THINKING                        |
+-------------------+--------------------+--------------------------+
| 1. Decomposition  | Break problem into modular geo & search tasks|
+-------------------+--------------------+--------------------------+
| 2. Pattern Recog. | Fermat-Weber, Isochrones, Multi-Criteria Dec. |
+-------------------+--------------------+--------------------------+
| 3. Abstraction    | Model venues as vectors, roads as travel cost|
+-------------------+--------------------+--------------------------+
| 4. Algorithm Des. | Pruning + Matrix Routing + Ranking Pipeline  |
+-------------------+--------------------+--------------------------+
```

---

<!-- Slide 9: Pillar 1 - Decomposition -->
## Pillar 1: Decomposition

We divide the complex system into 5 independent, manageable modules:

1. **Origin & Preference Ingestion**:
   - Collect user coordinates, travel modes (motorbike/walk/bus), budget bounds, and amenity tags.
2. **Geographic Search Space Delimitation**:
   - Calculate bounding polygons / overlapping travel-time contours (Isochrones) to avoid scanning the entire city.
3. **Venue Extraction & Hard Constraint Filtering**:
   - Query POI database (OSM / Google Places / Local dataset) filtering by opening hours and maximum price $\le 50,000$ VND.
4. **Distance & Travel-Time Matrix Computation**:
   - Compute real travel duration matrix $T[N \times K]$ using routing engines (OSRM / OpenRouteService).
5. **Multi-Criteria Ranking & Fairness Evaluation**:
   - Score candidates based on minimax fairness, average commute, and user reviews.

---

<!-- Slide 10: Pillar 2 - Pattern Recognition -->
## Pillar 2: Pattern Recognition

Identifying known computer science and mathematical patterns:

* **Geometric Median / Fermat-Weber Problem**:
  - Finding a point that minimizes the sum of Euclidean distances to $N$ points.
  - In our case: generalized to road network travel time rather than Euclidean distance.
* **Facility Location Problem (FLP) & Minimax Centroid**:
  - Classic Operations Research problem: Placing a service center such that maximum distance to clients is minimized.
* **Isochrone Intersection (Overlapping Reachability)**:
  - Identifying venues situated in the intersection of $T$-minute travel contours from all $N$ origins.
* **Pareto Frontier / Skyline Query**:
  - Identifying venues where no other venue is simultaneously closer, cheaper, and higher-rated.

---

<!-- Slide 11: Pillar 3 - Abstraction -->
## Pillar 3: Abstraction

Deciding what real-world complexity to keep and what to simplify:

<div class="columns">
<div>

### What We Abstract AWAY (Ignore)
* Exact micro-traffic delays at individual traffic lights (modeled via average road segment speeds).
* Complex architectural nuances of cafes (abstracted into categorized amenity tags).
* Non-linear beverage menu items (abstracted into a single `min_price` and `avg_price`).

</div>
<div>

### What We RETAIN (Crucial Data)
* **Real road network distance & travel time** (not straight-line Euclidean distance).
* **Hard budget cut-off** ($\le 50,000$ VND).
* **Fairness gap**: $\Delta t = \max(t_i) - \min(t_i)$.
* **Operational state**: Is it open during the target meeting slot?

</div>
</div>

---

<!-- Slide 12: Pillar 4 - Algorithm Design -->
## Pillar 4: Algorithm Design - The Multi-Stage Pipeline

```
[ N User Origins ]
       |
       v
[ Step 1: Geometric Bounding & Seed Centroid ] ---> (Bounding Box / Convex Hull)
       |
       v
[ Step 2: POI Spatial Query with Hard Filters ] --> (Budget <= 50k, Open, Workspace)
       |
       v
[ Step 3: N x K Travel-Time Matrix (OSRM) ] ------> (Real motorbike/transit travel minutes)
       |
       v
[ Step 4: Fairness & Multi-Objective Scoring ] ---> (Minimax + Gini + Rating)
       |
       v
[ Top-K Ranked Venues with Route Explanations ]
```

---

<!-- Slide 13: Pillar 4 - Algorithm Detail -->
## Detailed Ranking & Pruning Algorithm

```python
def rank_meeting_points(origins, candidates, budget_limit, weights):
    valid_venues = []
    
    # Phase 1: Hard Pruning
    for v in candidates:
        if v.min_price <= budget_limit and v.is_open(target_time):
            valid_venues.append(v)
            
    # Phase 2: Compute Cost Matrix via OSRM/Routing Engine
    # matrix[i][j] = travel time from user i to venue j
    time_matrix = compute_travel_matrix(origins, valid_venues)
    
    # Phase 3: Multi-Objective Evaluation
    ranked_results = []
    for j, v in enumerate(valid_venues):
        times = [time_matrix[i][j] for i in range(len(origins))]
        max_t = max(times)
        avg_t = sum(times) / len(times)
        time_spread = max_t - min(times) # Fairness disparity
        
        # Lower composite cost is better
        score = (weights.w_max * max_t) + \
                (weights.w_avg * avg_t) + \
                (weights.w_fair * time_spread) - \
                (weights.w_rating * v.rating)
                
        ranked_results.append((v, score, times))
        
    return sorted(ranked_results, key=lambda x: x[1])
```

---

<!-- Slide 14: Several Solutions & Directions -->
## 4. Proposed Solutions & Directions to Explore

We will explore and compare **three distinct technical approaches**:

<div class="columns">
<div>

### Approach A: Deterministic Geo-Spatial Engine (Baseline)
* **Tech Stack**: PostGIS + OpenStreetMap (OSM) + OSRM routing.
* **Mechanism**: Bounding polygon $\to$ SQL spatial filter $\to$ Isochrone intersection $\to$ TOPSIS scoring.
* **Pros**: 100% deterministic, zero hallucination, fast ($< 200\text{ ms}$).
* **Cons**: Requires maintained POI database with accurate prices.

</div>
<div>

### Approach B: Hybrid Geo-Solver + LLM Agent (AI-Assisted)
* **Tech Stack**: Deterministic routing engine + LLM with Function Calling (Tools).
* **Mechanism**: Geo engine computes top 15 candidate points; LLM interprets fuzzy user prompts ("cozy", "quiet for coding") & extracts unstructured menu prices.
* **Pros**: Natural user interaction + factual spatial guarantees.

</div>
</div>

---

<!-- Slide 15: Exploratory Direction C & Innovation -->
## Approach C: Multi-Objective Evolutionary Algorithm (MOEA)

* When group size grows ($N > 6$) or diverse travel modes exist (1 person walks, 2 take Grab, 2 ride motorbikes):
  * **NSGA-II (Non-dominated Sorting Genetic Algorithm)** to generate a **Pareto Frontier** of recommendations.
  * Allows users to dynamically choose between:
    - *Option 1 (Strict Fairness)*: Everyone travels exactly 22 minutes.
    - *Option 2 (Lowest Total Commute)*: 4 people travel 10 mins, 1 person travels 30 mins.
    - *Option 3 (Budget Optimizer)*: Extremely cheap venue (free water/workspace), slightly longer commute.

---

<!-- Slide 16: Quality Benchmarks - "How Good Must It Be?" -->
## 5. Defining Product Success: "How Good Must It Be?"

To ensure our search tool is objectively "better", we define strict quantitative metrics:

| Metric Dimension | Target Benchmark | How We Measure It |
| :--- | :--- | :--- |
| **Budget Compliance** | **100%** | Recommended venues strictly have items $\le 50,000$ VND. |
| **Travel Fairness Gain** | **$\ge 35\%$ reduction** in max travel disparity compared to naive centroid. | $\Delta t_{\text{fair}} \text{ vs } \Delta t_{\text{midpoint}}$ |
| **Query Latency** | **$< 1.5$ seconds** for $N \le 5$ users | End-to-end API response time benchmark. |
| **Route Feasibility** | **100% valid routes** | Tested against actual road networks (no straight-line paths over rivers/obstacles). |
| **Recommendation Acceptance** | **$\ge 80\%$ group consensus** | User study comparing top-3 picks vs manual group choices. |

---

<!-- Slide 17: Project Roadmap & Implementation Plan -->
## 6. Implementation Roadmap & Milestones

* **Phase 1 (Week 1 - 2): Problem Formalization & Data Collection**
  - Finalize mathematical problem definition.
  - Collect & annotate local POI dataset for HCMC (cafes, workspaces, price ranges, Wi-Fi tags).
* **Phase 2 (Week 3 - 4): Core Engine & Routing Integration**
  - Integrate OSRM / OpenRouteService matrix API.
  - Implement Minimax and Multi-Objective scoring algorithms.
* **Phase 3 (Week 5): Hybrid Interface / Evaluation**
  - Build interactive frontend (web map visualization showing origin routes & recommended nodes).
  - Run benchmark experiments against baseline Google Maps centroid.
* **Phase 4 (Week 6): Final Report & Presentation Submission**

---

<!-- Slide 18: Summary & Key Takeaways -->
## Summary & Conclusion

* **The Problem**: Finding a group meeting point is a complex constrained multi-objective problem that Google Maps and LLMs cannot solve directly.
* **Computational Thinking Approach**:
  - **Decomposition**: Splitting spatial bounding, graph routing, and multi-criteria ranking.
  - **Pattern Recognition**: Applying Fermat-Weber and Minimax Facility Location concepts.
  - **Abstraction**: Isolating road travel duration, price caps, and core amenities.
  - **Algorithm**: Multi-stage pruning + real-time isochrone travel-time matrix ranking.
* **Expected Outcome**: A demonstrable, fair, budget-aware meeting search engine with measurable $\ge 35\%$ fairness improvement over status quo.

---

<!-- Slide 19: Q&A Slide -->
# Thank You!
### Group 5 - CS252 Final Project Proposal

**Questions & Feedback from Instructor and Classmates are welcome!**

*Repository:* `https://github.com/CS_Comp/Final_Project`
