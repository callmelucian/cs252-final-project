# CS252 - Computational Thinking: Final Project Proposal Report
# Project FairPoint: Intelligent Multi-Origin Meeting Location Search Under Budget and Travel Fairness Constraints

**Course:** CS252 – Computational Thinking  
**Group:** Group 5  
**Academic Year:** 2026 – 2027  
**Date:** October 2026  
**Document Status:** Working Draft for Internal Team Discussion & Class Submission  

---

## Table of Contents
1. [Executive Summary](#1-executive-summary)
2. [The Ill-Defined Problem](#2-the-ill-defined-problem)
   - 2.1 [The Real-World Dilemma](#21-the-real-world-dilemma)
   - 2.2 [Why Mainstream Map Engines (Google Maps) Fail](#22-why-mainstream-map-engines-google-maps-fail)
   - 2.3 [Why Pure Large Language Models (LLMs) Fail](#23-why-pure-large-language-models-llms-fail)
   - 2.4 [Dissecting the Ambiguities](#24-dissecting-the-ambiguities)
3. [The Well-Defined Problem](#3-the-well-defined-problem)
   - 3.1 [Formal Mathematical Representation](#31-formal-mathematical-representation)
   - 3.2 [Constraint Classification (Hard vs. Soft)](#32-constraint-classification-hard-vs-soft)
   - 3.3 [Objective Functions: Balancing Efficiency and Fairness](#33-objective-functions-balancing-efficiency-and-fairness)
   - 3.4 [System Input and Output Specifications](#34-system-input-and-output-specifications)
4. [The Four Pillars of Computational Thinking](#4-the-four-pillars-of-computational-thinking)
   - 4.1 [Pillar 1: Decomposition](#41-pillar-1-decomposition)
     - 4.1.1 [Module A: Data Collection & Venue Preprocessing](#411-module-a-data-collection--venue-preprocessing)
     - 4.1.2 [Module B: Algorithm Design & Multi-Objective Search Engine](#412-module-b-algorithm-design--multi-objective-search-engine)
     - 4.1.3 [Module C: Benchmark Evaluation Framework for Ranking Algorithms](#413-module-c-benchmark-evaluation-framework-for-ranking-algorithms)
   - 4.2 [Pillar 2: Pattern Recognition](#42-pillar-2-pattern-recognition)
     - 4.2.1 [The Fermat-Weber Problem & Geometric Median](#421-the-fermat-weber-problem--geometric-median)
     - 4.2.2 [1-Center Facility Location Problem (Minimax Centroid)](#422-1-center-facility-location-problem-minimax-centroid)
     - 4.2.3 [Isochrone Contours and Reachability Polygon Intersections](#423-isochrone-contours-and-reachability-polygon-intersections)
     - 4.2.4 [Skyline Queries and Pareto-Dominance in Multi-Criteria Decision Making](#424-skyline-queries-and-pareto-dominance-in-multi-criteria-decision-making)
   - 4.3 [Pillar 3: Abstraction](#43-pillar-3-abstraction)
     - 4.3.1 [Urban Road Network as a Cost-Weighted Directed Graph](#431-urban-road-network-as-a-cost-weighted-directed-graph)
     - 4.3.2 [Venue Representation as Structured Attribute Vectors](#432-venue-representation-as-structured-attribute-vectors)
     - 4.3.3 [Noise Filtering: What to Ignore vs. What to Preserve](#433-noise-filtering-what-to-ignore-vs-what-to-preserve)
     - 4.3.4 [Fairness as a Computable Statistical Scalar](#434-fairness-as-a-computable-statistical-scalar)
   - 4.4 [Pillar 4: Algorithm Design](#44-pillar-4-algorithm-design)
     - 4.4.1 [End-to-End Algorithmic Pipeline](#441-end-to-end-algorithmic-pipeline)
     - 4.4.2 [Spatial Pruning & Candidate Generation](#442-spatial-pruning--candidate-generation)
     - 4.4.3 [Travel-Time Matrix Calculation](#443-travel-time-matrix-calculation)
     - 4.4.4 [Multi-Objective Scoring & Ranking Algorithm](#444-multi-objective-scoring--ranking-algorithm)
     - 4.4.5 [Pseudocode and Asymptotic Complexity Analysis](#445-pseudocode-and-asymptotic-complexity-analysis)
5. [Exploration of Candidate Technical Solutions](#5-exploration-of-candidate-technical-solutions)
   - 5.1 [Approach 1: Deterministic Spatial Database Engine (PostGIS + OSRM)](#51-approach-1-deterministic-spatial-database-engine-postgis--osrm)
   - 5.2 [Approach 2: Hybrid Deterministic Solver with LLM Tool-Calling Agent](#52-approach-2-hybrid-deterministic-solver-with-llm-tool-calling-agent)
   - 5.3 [Approach 3: Multi-Objective Evolutionary Algorithm (NSGA-II)](#53-approach-3-multi-objective-evolutionary-algorithm-nsga-ii)
6. [Benchmark Evaluation & Quality Criteria: "How Good Must It Be?"](#6-benchmark-evaluation--quality-criteria-how-good-must-it-be)
   - 6.1 [Quantitative Evaluation Metrics](#61-quantitative-evaluation-metrics)
   - 6.2 [Baseline Algorithms for Comparison](#62-baseline-algorithms-for-comparison)
   - 6.3 [Test Scenarios and Empirical Datasets](#63-test-scenarios-and-empirical-datasets)
   - 6.4 [Acceptance Thresholds & Product Definition of "Better"](#64-acceptance-thresholds--product-definition-of-better)
7. [Team Workload Distribution & Implementation Roadmap](#7-team-workload-distribution--implementation-roadmap)
8. [Points for Team Discussion](#8-points-for-team-discussion)
9. [References](#9-references)

---

## 1. Executive Summary

Organizing in-person meetings for groups whose members are geographically scattered across an urban area is a notoriously frustrating recurring task. While modern mapping platforms (such as Google Maps) excel at single-origin point-to-point routing, they are structurally incapable of resolving multi-origin group consensus queries involving non-spatial constraints (such as strict budget caps, specific study amenities, and commute fairness). Simultaneously, modern generative AI tools (LLMs) hallucinate distances, lack real-time price awareness, and fail at continuous spatial optimization.

This report proposes **FairPoint**, an intelligent, multi-origin spatial search and recommendation engine designed from the principles of **Computational Thinking**. We transform an ill-defined human query into a constrained multi-objective optimization problem. 

In particular, this proposal decomposes the engineering effort into three tightly-coupled pillars:
1. **Data Collection & Preprocessing**: Establishing a reliable, localized Point of Interest (POI) database with verified price tags, amenities, and spatial bounds for Ho Chi Minh City.
2. **Algorithm Design**: Developing geometric pruning, routing matrix calculations, and multi-objective scoring models (balancing egalitarian minimax fairness and utilitarian travel time).
3. **Benchmark Evaluation**: Building a standardized experimental harness to benchmark competing algorithms against quantitative metrics (fairness gain, budget adherence, latency, and recommendation consensus).

---

## 2. The Ill-Defined Problem

### 2.1 The Real-World Dilemma
Consider a group of university students or hybrid colleagues preparing for an offline collaborative session in Ho Chi Minh City:
* **Member 1** is in Thu Duc City (near National University).
* **Member 2** is in District 10 (near University of Science).
* **Member 3** is in Binh Tan District.

They require a meeting spot—such as a cafe, study lounge, or co-working space—with the following casual constraints:
- *"Somewhere in the middle so no one travels too far."*
- *"Affordable drinks, definitely under 50,000 VND / person."*
- *"Quiet enough to focus, with Wi-Fi and power outlets for laptops."*
- *"Open during our free slot from 13:00 to 17:00."*

Currently, resolving this query takes upwards of 30 minutes of manual group chat deliberation, exchanging Google Maps links, estimating travel times across different transport modes, checking social media for menu prices, and frequently settling on a suboptimal spot that leaves at least one member traveling for over an hour.

### 2.2 Why Mainstream Map Engines (Google Maps) Fail
Google Maps is the industry standard for consumer mapping, but its foundational architecture is optimized for **individual** navigation and local discovery:
1. **Single-Origin Architectural Bias**: Google Maps assumes queries originate from a single coordinate $\mathbf{x}_{\text{user}}$. It supports *"search along route"*, but has no primitive for simultaneous origin set $U = \{u_1, u_2, \dots, u_N\}$.
2. **Lack of Group Fairness Logic**: Users often try to approximate a midpoint by visually picking a central district (e.g., District 3). However, geographical centroids ignore actual urban topography, traffic flow, one-way streets, bridge bottlenecks, and river barriers (e.g., Saigon River).
3. **Absence of Strict Price Filtering**: Google Maps provides coarse price tiers (`$`, `$$`, `$$$`), which are crowd-sourced, uncalibrated, and relative. A user cannot enforce a strict condition such as `item_price <= 50,000 VND`.
4. **Weak Workspace Attribute Granularity**: Basic tags like "dine-in" or "takeaway" do not distinguish between noisy social bubble tea shops and work-friendly cafes with ample electrical sockets and ergonomic seating.

### 2.3 Why Pure Large Language Models (LLMs) Fail
When prompted with: *"Suggest a cafe under 50,000 VND with sockets midway between Thu Duc, District 10, and Binh Tan,"* state-of-the-art LLMs (GPT-4, Claude, Gemini) fail critically:
1. **Spatial Hallucination**: LLMs do not possess native coordinate geometry. They frequently recommend a venue in District 1 as "midway" for people in District 7 and Binh Chanh, hallucinating travel times without checking real road distances.
2. **Stale and Non-Existent Menu Data**: Beverage prices in Vietnam change rapidly; venues open and close frequently. LLMs routinely invent drink prices or recommend cafes that permanently closed months ago.
3. **Inability to Solve Routing Graphs**: Computing true travel time requires querying an underlying graph $G=(V, E)$ via shortest-path algorithms ($A^*$ or Dijkstra) over millions of road segments. LLMs cannot execute graph algorithms internally within token autoregression.

### 2.4 Dissecting the Ambiguities
To transition from an informal desire to an engineering specification, we unpack the hidden ambiguities:
* **What does "midway" or "fair" mean?** Does it mean minimizing total travel time (utilitarianism) or ensuring no single person commutes for longer than 30 minutes (egalitarianism)?
* **What is "affordable"?** Is 50,000 VND the minimum ticket price (a basic black coffee) or the average spend (including food/specialty drinks)?
* **What transportation mode is assumed?** In HCMC, travel time from Thu Duc to District 10 varies drastically between a motorbike (30 mins), a bus (60 mins), and walking (impossible).

---

## 3. The Well-Defined Problem

### 3.1 Formal Mathematical Representation

Let the meeting scenario be formalized as a tuple $\mathcal{P} = \langle U, V, G, \mathcal{C}, \mathcal{F} \rangle$:

1. **Origins Set**:
   $$U = \{u_1, u_2, \dots, u_N\}, \quad N \ge 2$$
   Each user $u_i = (\mathbf{x}_i, M_i)$ consists of coordinates $\mathbf{x}_i = (\text{lat}_i, \text{lon}_i) \in \mathbb{R}^2$ and transportation mode $M_i \in \{\text{motorbike}, \text{transit}, \text{car}, \text{walk}\}$.

2. **Candidate Venues Set**:
   $$V = \{v_1, v_2, \dots, v_K\}$$
   Each venue $v_j$ is characterized by a tuple:
   $$v_j = \left( \mathbf{y}_j, \text{name}_j, P_{\min}(v_j), P_{\text{avg}}(v_j), \mathbf{A}(v_j), H(v_j), R(v_j) \right)$$
   where:
   - $\mathbf{y}_j = (\text{lat}_j, \text{lon}_j)$ is the spatial location.
   - $P_{\min}(v_j) \in \mathbb{R}^+$ is the lowest drink/entry fee in VND.
   - $P_{\text{avg}}(v_j) \in \mathbb{R}^+$ is the mean catalog price.
   - $\mathbf{A}(v_j) \in \{0, 1\}^m$ is a binary feature vector of $m$ amenities (Wi-Fi quality, power outlets, quiet ambience, air conditioning, free parking).
   - $H(v_j) = [t_{\text{open}}, t_{\text{close}}]$ is the operating schedule.
   - $R(v_j) \in [1.0, 5.0]$ is the normalized aggregate rating.

3. **Road Graph Network**:
   $$G = (\mathcal{V}_{\text{road}}, \mathcal{E}_{\text{road}}, W)$$
   A directed graph with dynamic edge weight function $W(e, M)$ representing the travel duration across street segment $e$ given transport mode $M$.
   Let $T(u_i, v_j)$ denote the shortest-path travel time from origin $u_i$ to venue $v_j$ over $G$:
   $$T(u_i, v_j) = \text{Dist}_{G, M_i}(\mathbf{x}_i, \mathbf{y}_j) \quad [\text{minutes}]$$

### 3.2 Constraint Classification (Hard vs. Soft)

#### Hard Constraints (Feasibility Gate):
A candidate venue $v \in V$ is feasible if and only if it satisfies all of the following conditions:
1. **Budget Cap**:
   $$P_{\min}(v) \le B_{\max} \quad (\text{e.g., } B_{\max} = 50,000\text{ VND})$$
2. **Operating Hours Coverage**:
   $$[t_{\text{meeting\_start}}, t_{\text{meeting\_end}}] \subseteq H(v)$$
3. **Mandatory Amenities**:
   $$A_k(v) = 1 \quad \forall k \in \mathcal{K}_{\text{mandatory}} \quad (\text{e.g., Wi-Fi, Outlets})$$
4. **Commute Feasibility Ceiling**:
   $$\max_{i \in \{1 \dots N\}} T(u_i, v) \le T_{\text{absolute\_max}} \quad (\text{e.g., no one travels }> 60\text{ mins})$$

Let $V_{\text{feasible}} \subseteq V$ denote the set of candidate venues satisfying all hard constraints.

#### Soft Constraints (Optimization Objectives):
- Venues with higher average ratings $R(v)$ are preferred.
- Venues with lower average drink prices $P_{\text{avg}}(v)$ are preferred.
- Venues with smaller travel time disparities among participants are preferred.

### 3.3 Objective Functions: Balancing Efficiency and Fairness

For any feasible venue $v \in V_{\text{feasible}}$, the vector of participant travel durations is:
$$\mathbf{T}(v) = \left[ T(u_1, v), T(u_2, v), \dots, T(u_N, v) \right]$$

We evaluate each candidate across two competing spatial criteria:

#### 1. Egalitarian Fairness (Minimax Regret):
Minimizes the burden placed on the most disadvantaged group member:
$$f_{\text{fair}}(v) = \max_{i \in \{1 \dots N\}} T(u_i, v)$$
Alternatively, measured via travel time disparity:
$$\Delta T(v) = \max_{i} T(u_i, v) - \min_{i} T(u_i, v)$$

#### 2. Utilitarian Efficiency (Total Group Travel Time):
Minimizes total social cost (collective energy/time expended):
$$f_{\text{util}}(v) = \sum_{i=1}^N T(u_i, v)$$

#### 3. Composite Scalarized Scoring Function:
To generate an ordered ranking of top-$K$ recommendations, we normalize each component into $[0, 1]$ and compute:
$$\text{Score}(v) = w_1 \cdot \widehat{f_{\text{fair}}}(v) + w_2 \cdot \widehat{f_{\text{util}}}(v) + w_3 \cdot \widehat{\Delta T}(v) - w_4 \cdot \widehat{R}(v) + w_5 \cdot \widehat{P_{\text{avg}}}(v)$$
where $\sum w_i = 1$, and hat notation $\widehat{X}$ denotes min-max feature normalization over $V_{\text{feasible}}$. A lower score indicates a more optimal meeting point.

### 3.4 System Input and Output Specifications

* **Inputs**:
  - Array of user locations: $[(\text{lat}_1, \text{lon}_1), \dots, (\text{lat}_N, \text{lon}_N)]$
  - Array of travel modes: $[M_1, \dots, M_N]$
  - Budget cap: $B_{\max}$ (default: $50,000$ VND)
  - Desired time slot: $(t_{\text{start}}, t_{\text{end}})$
  - Mandatory amenity checkboxes (Outlets, AirCon, Quiet, Free Parking)
  - Priority slider: Egalitarian (Strict Equality) vs. Utilitarian (Fastest Overall)

* **Outputs**:
  - An ordered list of Top-$K$ (e.g., $K=5$) optimal venues.
  - For each venue:
    - Name, address, verified price range, confirmed amenities.
    - Individual travel breakdown: Table of travel times $[T_1, T_2, \dots, T_N]$ and recommended routes.
    - Objective metrics: Maximum commute time, group average commute time, fairness gap $\Delta T$.
    - Map visualization: Geospatial overlay showing participant origins, paths, and venue coordinates.

---

## 4. The Four Pillars of Computational Thinking

```
===================================================================================
                       COMPUTATIONAL THINKING SYSTEM ARCHITECTURE
===================================================================================
 1. DECOMPOSITION
    ├── Module A: Data Collection & POI Preprocessing (OSM, Pricing, Amenities)
    ├── Module B: Algorithmic Routing & Multi-Objective Search Engine
    └── Module C: Quantitative Benchmark Evaluation Harness
-----------------------------------------------------------------------------------
 2. PATTERN RECOGNITION
    ├── Fermat-Weber Problem & Geometric Median (Continuous space centroid)
    ├── 1-Center Minimax Facility Location Problem (Egalitarian fairness)
    ├── Overlapping Isochrones (Multi-origin reachable polygon intersection)
    └── Skyline / Pareto-Dominance Queries (Multi-attribute pruning)
-----------------------------------------------------------------------------------
 3. ABSTRACTION
    ├── Road Network Graph G = (V_road, E_road, W) instead of physical obstacles
    ├── Structured Attribute Feature Vector v_j = (y_j, P_min, A_vector, H)
    ├── Filtering noise: Ignoring micro-traffic fluctuations, multi-page drink menus
    └── Fairness abstracted as scalar metric: Minimax time and Gini coefficient
-----------------------------------------------------------------------------------
 4. ALGORITHM DESIGN
    ├── Stage 1: Spatial Bounding & Convex Hull Centroid Seeding
    ├── Stage 2: Database Hard-Constraint Spatial Filtering (PostGIS SQL)
    ├── Stage 3: N x K Travel Time Matrix Computation (OSRM Engine)
    └── Stage 4: Multi-Objective Ranking (TOPSIS / Weighted Minimax Scoring)
===================================================================================
```

---

### 4.1 Pillar 1: Decomposition

To systematically build, test, and validate this project, we decompose the entire problem into three core modules:
1. **Data Collection & Venue Preprocessing**
2. **Algorithm Design & Multi-Objective Search**
3. **Benchmark Evaluation Framework**

```
+-----------------------------------------------------------------------------------+
|                            THREE-TIER DECOMPOSITION                               |
+--------------------------+------------------------------+-------------------------+
| Module A: Data Engine    | Module B: Algorithmic Search | Module C: Benchmark     |
+--------------------------+------------------------------+-------------------------+
| - OSM Overpass Queries   | - Convex Bounding Space      | - Fairness Gain Ratio   |
| - Price Scrapers/Surveys | - Hard Pruning Filters       | - Budget Adherence Rate |
| - Amenity Normalization  | - OSRM Routing Matrix Engine | - Computational Latency |
| - GeoJSON / SQLite DB    | - TOPSIS / Minimax Ranking   | - Synthetic Test Scenarios|
+--------------------------+------------------------------+-------------------------+
```

#### 4.1.1 Module A: Data Collection & Venue Preprocessing
Without verified, localized ground-truth data, no algorithm can produce valid recommendations. Module A is responsible for acquiring and standardizing venue data for Ho Chi Minh City:

1. **Geographic POI Extraction**:
   - Query **OpenStreetMap (OSM)** via the Overpass API for nodes with tags:
     - `amenity=cafe`, `amenity=coworking_space`, `amenity=library`.
   - Extract raw attributes: coordinates $(\text{lat}, \text{lon})$, name, brand, opening hours, street address.
2. **Pricing & Budget Scraping / Annotation**:
   - Modern map APIs do not index itemized menu prices. Module A enriches OSM nodes by:
     - Cross-referencing cafe names with public delivery/menu platforms (ShopeeFood, GrabFood, Google Places metadata).
     - Targeting popular student chains in HCMC (e.g., Highlands, Phúc Long, The Coffee House, Katinat, Trung Nguyên E-Coffee, Passio, and independent study cafes near university hubs).
     - Extracting `min_price` and `avg_price` fields, validating whether items $\le 50,000$ VND exist.
3. **Amenity Vector Construction**:
   - Normalizing unstructured reviews and descriptions into a fixed binary vector:
     $$\mathbf{A}(v) = [\text{has\_wifi}, \text{has\_sockets}, \text{has\_aircon}, \text{quiet\_workspace}, \text{free\_parking}]$$
4. **Data Persistence**:
   - Store processed records in a lightweight spatial database (SpatiaLite / SQLite with RTrees or PostgreSQL / PostGIS).

#### 4.1.2 Module B: Algorithm Design & Multi-Objective Search Engine
This module contains the computational intelligence that processes an incoming group query:

1. **Search Space Reduction**:
   - Computes a bounding polygon or convex hull enclosing origins $U$, expanded by a spatial buffer $\delta$, preventing search across the entire province.
2. **Hard-Constraint Filtering**:
   - Executes spatial SQL queries to eliminate venues exceeding budget $B_{\max}$, closed during $(t_{\text{start}}, t_{\text{end}})$, or lacking mandatory amenities.
3. **Multi-Origin Routing Matrix Engine**:
   - Queries an open routing engine (e.g., OSRM / OpenRouteService) to obtain an $N \times K'$ matrix of real-world road network travel times.
4. **Scoring & Ranking Engine**:
   - Evaluates egalitarian fairness, utilitarian travel efficiency, and venue quality, outputting a sorted list of top candidate venues with route explanations.

#### 4.1.3 Module C: Benchmark Evaluation Framework for Ranking Algorithms
To assess whether our search tool is objectively "better", we isolate evaluation into an automated testing harness:

1. **Algorithm Competitor Harness**:
   - Implements baseline algorithms alongside our proposed algorithms:
     - *Baseline 1: Geographic Midpoint (Euclidean Centroid)*.
     - *Baseline 2: Utilitarian Minimizer (Sum of travel times only)*.
     - *Baseline 3: Pure LLM prompt recommendations*.
     - *Proposed: Minimax FairPoint Engine*.
     - *Proposed: NSGA-II Pareto Frontier Optimizer*.
2. **Test Scenario Generator**:
   - Simulates 50 realistic group configurations across Ho Chi Minh City:
     - Clustered groups (all in neighboring districts).
     - Bipolar groups (half in Thu Duc, half in District 7).
     - Dispersed perimeter groups (outskirts: Hoc Mon, Binh Tan, Nha Be).
3. **Metrics Calculation**:
   - Computes statistical disparity $\Delta T$, maximum commute $T_{\max}$, budget violation rate, and execution runtime for each algorithm on every scenario.

---

### 4.2 Pillar 2: Pattern Recognition

By recognizing deep structural symmetries between our problem and classical computer science problems, we avoid reinventing existing algorithms:

#### 4.2.1 The Fermat-Weber Problem & Geometric Median
* **The Pattern**: In continuous spatial optimization, the Fermat-Weber problem seeks a point $\mathbf{x}^* \in \mathbb{R}^2$ that minimizes the sum of Euclidean distances to $N$ target points:
  $$\mathbf{x}^* = \arg\min_{\mathbf{x}} \sum_{i=1}^N \|\mathbf{x} - \mathbf{x}_i\|_2$$
  This point is known as the **Geometric Median**. Unlike the arithmetic mean (which is sensitive to outliers and does not minimize distance), the geometric median gives the optimal utilitarian spatial center.
* **Our Application**: We use the geometric median as an initial geometric seed to center our database spatial query window.

#### 4.2.2 1-Center Facility Location Problem (Minimax Centroid)
* **The Pattern**: In operations research, the 1-Center problem places a hospital or fire station such that the maximum distance to any customer is minimized:
  $$\mathbf{x}^*_{\text{minimax}} = \arg\min_{\mathbf{x}} \max_{i} d(\mathbf{x}, \mathbf{x}_i)$$
* **Our Application**: This matches our **Egalitarian Fairness** criterion. We recognize that meeting location search is an instance of the *Discrete 1-Center Facility Location Problem* over a road graph with pre-existing candidate facilities (venues).

#### 4.2.3 Isochrone Contours and Reachability Polygon Intersections
* **The Pattern**: An **Isochrone** is a polygon representing the area reachable from a point within a threshold time $t$. 
* **Our Application**: If all $N$ users agree that no one should travel longer than $T_{\text{max\_allowed}}$ (e.g., 30 minutes), the set of feasible meeting venues must lie strictly within the **intersection of the $N$ isochrone polygons**:
  $$\text{Feasible Area} = \mathcal{I}(u_1, t) \cap \mathcal{I}(u_2, t) \cap \dots \cap \mathcal{I}(u_N, t)$$
  Recognizing this pattern allows us to discard 90%+ of candidate venues before computing individual route matrices.

#### 4.2.4 Skyline Queries and Pareto-Dominance in Multi-Criteria Decision Making
* **The Pattern**: In database theory, a **Skyline Query** returns all objects that are not strictly dominated by any other object across multiple dimensions (e.g., cheaper, closer, and higher rated).
* **Our Application**: A candidate venue $v_A$ dominates $v_B$ if:
  $$\forall i \in \{1 \dots N\}, \; T(u_i, v_A) \le T(u_i, v_B) \quad \text{and} \quad P(v_A) \le P(v_B) \quad \text{and} \quad R(v_A) \ge R(v_B)$$
  with at least one strict inequality. By pruning Pareto-dominated venues, we narrow the decision set down to candidates representing true compromises.

---

### 4.3 Pillar 3: Abstraction

To keep the computational model tractable, fast, and robust, we deliberately abstract away low-level real-world details while preserving primary constraints:

#### 4.3.1 Urban Road Network as a Cost-Weighted Directed Graph
* **Ignored Details**: We do not simulate exact physical motor dynamics, individual traffic light countdown timers, or pothole avoidance.
* **Preserved Abstraction**: We model the transportation network as a directed graph $G = (\mathcal{V}_{\text{road}}, \mathcal{E}_{\text{road}}, W)$, where edges represent road segments weighted by average historical travel speed per vehicle type $M$. One-way streets, bridges, and highway restrictions are preserved.

#### 4.3.2 Venue Representation as Structured Attribute Vectors
* **Ignored Details**: Interior decoration themes, full 50-item menus, exact staff greeting quality, and background music playlists.
* **Preserved Abstraction**: Each venue is abstracted to:
  $$v_j = \left( \mathbf{y}_j, P_{\min}, P_{\text{avg}}, \mathbf{A}_{\text{binary}}, H_{\text{hours}}, R_{\text{rating}} \right)$$
  Price is abstracted to a binary test against $B_{\max}$ alongside a normalized score for average drink cost.

#### 4.3.3 Noise Filtering: What to Ignore vs. What to Preserve
| Dimension | Real-World Complexity (Abstracted Away / Ignored) | Essential Feature (Preserved) |
| :--- | :--- | :--- |
| **Geography** | Micro-elevation, alleyway widths $< 1$m | Coordinate tuples $(\text{lat}, \text{lon})$, road connectivity |
| **Pricing** | Seasonal discounts, combo deals, toppings pricing | Lower-bound item cost $P_{\min}$, average cost $P_{\text{avg}}$ |
| **Routing** | Pedestrian jaywalking, illegal turns | Lawful shortest path duration $T(u_i, v)$ |
| **Amenities** | Specific chair models, electrical plug voltages | Binary tags: Wi-Fi, Outlets, Air Conditioning |
| **Time** | Exact minute-by-minute congestion peaks | Average travel time duration buckets (rush vs off-peak) |

#### 4.3.4 Fairness as a Computable Statistical Scalar
Fairness is philosophically subjective. To compute it, we abstract it into two well-defined mathematical quantities:
1. **Range Disparity**: $\Delta T = \max_i T(u_i, v) - \min_i T(u_i, v)$
2. **Gini Coefficient of Travel Times**:
   $$G(v) = \frac{\sum_{i=1}^N \sum_{j=1}^N |T(u_i, v) - T(u_j, v)|}{2 N \sum_{i=1}^N T(u_i, v)}$$
   $G(v) \in [0, 1]$, where $0$ represents perfect equality (everyone travels the exact same time).

---

### 4.4 Pillar 4: Algorithm Design

We design a multi-stage, cascading filter and scoring pipeline that ensures sub-second query performance while optimizing both fairness and efficiency.

```
+-----------------------------------------------------------------------------------+
|                        ALGORITHM PIPELINE FLOWCHART                               |
+-----------------------------------------------------------------------------------+
  [ Inputs: Origins U = {u_1...u_N}, Budget B_max <= 50k, Timeslot, Amenities ]
                                       │
                                       ▼
  [ Stage 1: Spatial Bounding ]
    - Compute Convex Hull of U
    - Expand by buffer radius δ (e.g. 2.5 km)
                                       │
                                       ▼
  [ Stage 2: Database Hard Pruning (SQL) ]
    - Location within Bounding Box
    - MinPrice <= B_max (50,000 VND)
    - Open during [t_start, t_end]
    - Amenity mask bitwise match
    ===> Candidate pool reduced from 10,000+ to K' ≈ 30 - 80 venues
                                       │
                                       ▼
  [ Stage 3: Routing Matrix Computation ]
    - Dispatch 1 batched HTTP request to OSRM Table API
    - Generate Matrix T of dimensions [N x K'] (travel durations in minutes)
                                       │
                                       ▼
  [ Stage 4: Multi-Objective Scoring & Ranking ]
    - For each candidate venue v_j:
        * Compute max_t, avg_t, spread = (max_t - min_t)
        * Calculate normalized Composite Score:
          Score = w_fair*max_t + w_util*avg_t + w_spread*spread - w_rate*R
    - Sort candidate list in ascending order of Score
                                       │
                                       ▼
  [ Output: Top-5 Recommendations with Map Visualization & Commute Breakdown ]
+-----------------------------------------------------------------------------------+
```

#### 4.4.1 End-to-End Algorithmic Pipeline
1. **Stage 1 (Bounding)**: Construct a minimum bounding box / convex hull containing all origins $\{u_1, \dots, u_N\}$. Expand this boundary by a margin $\delta$ (determined by maximum allowable commute distance).
2. **Stage 2 (Database Filtering)**: Execute an indexed spatial SQL query against the local SQLite/PostGIS database. Filter by bounding box, budget cap ($P_{\min} \le 50,000$), operational hours, and required amenities. This trims thousands of city-wide venues down to $K' \approx 30 \text{ to } 80$ candidates.
3. **Stage 3 (Routing Matrix Engine)**: Call the OSRM `/table/v1/` endpoint with $N$ coordinates as sources and $K'$ candidate coordinates as destinations. This generates an $N \times K'$ matrix in a single round-trip.
4. **Stage 4 (Multi-Objective Ranking)**: Evaluate each candidate venue using our composite fairness-efficiency scoring function. Extract the top-$K$ scoring venues and their route polylines.

#### 4.4.2 Concrete Algorithm Pseudocode

```python
import numpy as np

def fairpoint_search(origins, budget_max, time_slot, required_amenities, weights, K_top=5):
    """
    Finds top-K fair and budget-compliant meeting venues for N participants.
    
    Parameters:
      origins: List of dicts [{'lat': float, 'lon': float, 'mode': str}, ...]
      budget_max: float (e.g., 50000.0 VND)
      time_slot: tuple (start_hour, end_hour)
      required_amenities: list of str ['wifi', 'sockets']
      weights: dict {'w_fair': 0.35, 'w_util': 0.35, 'w_spread': 0.20, 'w_rating': 0.10}
      K_top: int (default 5)
    """
    N = len(origins)
    
    # --- STAGE 1: SPATIAL BOUNDING ---
    lats = [u['lat'] for u in origins]
    lons = [u['lon'] for u in origins]
    delta = 0.03  # ~3.3 km buffer in latitude/longitude
    bbox = {
        'min_lat': min(lats) - delta, 'max_lat': max(lats) + delta,
        'min_lon': min(lons) - delta, 'max_lon': max(lons) + delta
    }
    
    # --- STAGE 2: DATABASE FILTERING (Hard Constraints) ---
    # Executes spatial SQL query against local indexed database
    candidate_venues = query_database(
        bbox=bbox,
        max_price=budget_max,
        time_slot=time_slot,
        amenities=required_amenities
    )
    
    if not candidate_venues:
        # Fallback: expand spatial buffer delta by 50%
        bbox['min_lat'] -= delta * 0.5
        bbox['max_lat'] += delta * 0.5
        bbox['min_lon'] -= delta * 0.5
        bbox['max_lon'] += delta * 0.5
        candidate_venues = query_database(bbox=bbox, max_price=budget_max, 
                                          time_slot=time_slot, amenities=required_amenities)
        if not candidate_venues:
            return []  # No feasible venue found

    K_prime = len(candidate_venues)
    
    # --- STAGE 3: BATCHED TRAVEL-TIME MATRIX (OSRM) ---
    # Source: N origins; Destinations: K_prime venues
    # Returns matrix T of shape (N, K_prime) with values in minutes
    T_matrix = compute_osrm_table(sources=origins, destinations=candidate_venues)
    
    # --- STAGE 4: MULTI-OBJECTIVE SCORING ---
    scored_candidates = []
    
    raw_max_times = []
    raw_avg_times = []
    raw_spreads = []
    raw_ratings = []
    
    for j in range(K_prime):
        travel_times = T_matrix[:, j]  # Vector of travel times for all N users to venue j
        max_t = np.max(travel_times)
        avg_t = np.mean(travel_times)
        spread_t = max_t - np.min(travel_times)
        rating = candidate_venues[j]['rating']
        
        raw_max_times.append(max_t)
        raw_avg_times.append(avg_t)
        raw_spreads.append(spread_t)
        raw_ratings.append(rating)
        
    # Min-Max Normalization to bring all metrics into [0, 1] range
    def normalize(arr, invert=False):
        a = np.array(arr)
        rng = a.max() - a.min()
        if rng == 0:
            return np.zeros_like(a)
        norm = (a - a.min()) / rng
        return 1.0 - norm if invert else norm

    norm_max = normalize(raw_max_times)
    norm_avg = normalize(raw_avg_times)
    norm_spread = normalize(raw_spreads)
    norm_rating = normalize(raw_ratings, invert=True) # Higher rating -> lower penalty
    
    for j in range(K_prime):
        composite_score = (
            weights['w_fair'] * norm_max[j] +
            weights['w_util'] * norm_avg[j] +
            weights['w_spread'] * norm_spread[j] +
            weights['w_rating'] * norm_rating[j]
        )
        scored_candidates.append({
            'venue': candidate_venues[j],
            'score': composite_score,
            'travel_times': T_matrix[:, j].tolist(),
            'max_time': raw_max_times[j],
            'avg_time': raw_avg_times[j],
            'time_spread': raw_spreads[j]
        })
        
    # Sort ascending by composite score (lowest penalty is best)
    scored_candidates.sort(key=lambda item: item['score'])
    
    return scored_candidates[:K_top]
```

#### 4.4.3 Asymptotic Complexity Analysis
1. **Stage 1 (Bounding)**: Finding min/max coordinates takes $O(N)$ operations.
2. **Stage 2 (Spatial Index Query)**: Using an R-Tree index over spatial coordinates and B-Tree indexes over price and opening times, retrieval runs in $O(\log M + K')$, where $M$ is total venues in DB and $K'$ is candidates in the bounding box ($K' \ll M$).
3. **Stage 3 (OSRM Matrix Calculation)**: The contraction hierarchy or multi-target Dijkstra over the road graph computes $N \times K'$ shortest-path durations in $O(N \cdot |\mathcal{E}| + N \cdot K')$. In practice, using an OSRM Table API call for $N \le 10, K' \le 100$ takes $\approx 50 - 150 \text{ ms}$.
4. **Stage 4 (Normalization & Ranking)**: Scanning and normalizing $K'$ items takes $O(K')$, and sorting takes $O(K' \log K')$.
* **Total Time Complexity**: 
  $$\mathcal{O}(N + \log M + K' \log K' + \text{Cost}_{\text{OSRM}}(N, K'))$$
  For $N \le 10$ and $K' \le 100$, total execution time is bounded under **$500\text{ ms}$**, enabling real-time interactive search.

---

## 5. Exploration of Candidate Technical Solutions

We evaluate and contrast three architectural alternatives:

### 5.1 Approach 1: Deterministic Spatial Database Engine (PostGIS + OSRM)
* **Architecture**: A pure algorithmic pipeline. A FastAPI backend connects to a PostgreSQL/PostGIS database containing cleaned OSM and web-scraped POIs. Route durations are computed directly via a self-hosted OSRM or OpenRouteService instance.
* **Pros**: 
  - 100% deterministic, transparent, and reproducible.
  - Zero hallucination risk.
  - Sub-second latency ($< 250\text{ ms}$).
  - Fully offline or deployable on low-cost servers.
* **Cons**:
  - Rigid schema: Cannot easily answer subjective/fuzzy queries like *"a cafe with a quiet vintage aesthetic"*.
  - Relies completely on pre-structured database completeness.

### 5.2 Approach 2: Hybrid Deterministic Solver with LLM Tool-Calling Agent
* **Architecture**: An LLM agent (via Gemini / GPT Function Calling) acts as the conversational user interface. When the user asks for a meeting spot, the LLM parses the constraints, triggers the deterministic `fairpoint_search()` tool, inspects the returned top-10 candidates, and synthesizes a friendly natural language response explaining why each venue was chosen.
* **Pros**:
  - Combines the natural language understanding of LLMs with the mathematical rigor of graph routing engines.
  - Handles messy user inputs (e.g., *"I'm on a bus from Suoi Tien, Bao is riding a Wave Alpha from Tan Binh"*).
* **Cons**:
  - Dependent on external LLM API availability and latency ($1.5 - 3.0\text{ seconds}$).
  - Incurs API token costs.

### 5.3 Approach 3: Multi-Objective Evolutionary Algorithm (NSGA-II)
* **Architecture**: Instead of collapsing fairness and efficiency into a fixed scalar weighted sum, we treat the problem as a true multi-objective Pareto optimization problem using **NSGA-II** (Non-dominated Sorting Genetic Algorithm II).
* **Objective Dimensions**:
  $$\text{Minimize } f_1(v) = \max_i T(u_i, v) \quad (\text{Fairness})$$
  $$\text{Minimize } f_2(v) = \sum_i T(u_i, v) \quad (\text{Total commute})$$
  $$\text{Minimize } f_3(v) = P_{\text{avg}}(v) \quad (\text{Cost})$$
* **Pros**:
  - Generates the complete **Pareto Optimal Frontier**.
  - Enables an interactive UI slider where the group can visually inspect trade-offs (e.g., *"If Member 3 agrees to travel 6 minutes more, everyone else saves 15 minutes and drinks are 15,000 VND cheaper"*).
* **Cons**:
  - Higher computational overhead than deterministic sorting.
  - For small candidate pools ($K' < 100$), a brute-force Pareto filter is faster than an evolutionary loop.

---

## 6. Benchmark Evaluation & Quality Criteria: "How Good Must It Be?"

To answer the prompt's critical question—**"How do we define how good our product needs to be specifically?"**—we establish an empirical evaluation framework.

```
===================================================================================
                   BENCHMARK EVALUATION HARNESS PIPELINE
===================================================================================
 [ Synthetic / Real Group Coordinates (50 Test Scenarios across HCMC) ]
                               │
               ┌───────────────┼───────────────┐
               ▼                               ▼
    [ Baseline 1: Geometric Centroid ]    [ Proposed: FairPoint Multi-Objective ]
    [ Baseline 2: Pure Utilitarian   ]    [ Proposed: NSGA-II Pareto Frontier    ]
    [ Baseline 3: Raw LLM Output     ]
               │                               │
               └───────────────┬───────────────┘
                               ▼
        [ Automated Metrics Evaluation & Statistical Comparison ]
         ├── 1. Fairness Disparity: ΔT = max(T_i) - min(T_i)
         ├── 2. Maximum Travel Duration: max(T_i)
         ├── 3. Budget Violation Rate: Count(P_min > 50,000) / Total
         ├── 4. Spatial Feasibility (Actual road route vs straight-line)
         └── 5. End-to-End Computational Latency (ms)
===================================================================================
```

### 6.1 Quantitative Evaluation Metrics

We establish five quantifiable metrics to evaluate any candidate algorithm $\mathcal{A}$:

1. **Max Travel Disparity (Fairness Gap) $\Delta T$**:
   $$\Delta T = \max_{i \in \{1 \dots N\}} T(u_i, v^*) - \min_{i \in \{1 \dots N\}} T(u_i, v^*)$$
   *Target*: $\Delta T$ should be reduced by at least **$35\%$** compared to the baseline geometric centroid.

2. **Maximum Individual Commute Time $T_{\max}$**:
   $$T_{\max} = \max_{i \in \{1 \dots N\}} T(u_i, v^*)$$
   *Target*: Minimizing the commute of the most burdened member. In dense HCMC scenarios, $T_{\max} \le 35\text{ minutes}$.

3. **Budget Adherence Compliance Rate**:
   $$\text{Compliance} = \frac{1}{|\mathcal{S}|} \sum_{s \in \mathcal{S}} \mathbb{I}\left( P_{\min}(v^*_s) \le B_{\max} \right)$$
   *Target*: **$100\%$**. Zero tolerance for recommending venues whose lowest item price exceeds the stated budget constraint.

4. **Recommendation Latency**:
   $$\text{Latency} = t_{\text{response\_received}} - t_{\text{query\_sent}}$$
   *Target*: **$< 1.5\text{ seconds}$** for the deterministic engine; **$< 4.0\text{ seconds}$** for the hybrid LLM tool agent.

5. **Group Consensus / Preference Score (A/B User Study)**:
   A double-blind test where 20 student test groups are shown 3 candidate venues: one picked by Google Maps manual search, one by ChatGPT, and one by FairPoint.
   *Target*: FairPoint chosen by $\ge 70\%$ of test groups.

### 6.2 Baseline Algorithms for Comparison

To prove superiority, we will benchmark against three specific baselines:
1. **Baseline 1 (Naive Geometric Centroid)**:
   Computes the arithmetic mean coordinate $\mathbf{x}_{\text{mean}} = \frac{1}{N} \sum \mathbf{x}_i$ and queries the nearest cafe on Google Maps. (Simulates what typical groups currently do manually).
2. **Baseline 2 (Pure Utilitarian Minimizer)**:
   Finds the venue minimizing $\sum_{i=1}^N T(u_i, v)$ with no fairness penalty.
3. **Baseline 3 (Unassisted Raw LLM)**:
   Prompts GPT-4o / Claude 3.5 Sonnet directly with the group coordinates and budget constraint.

### 6.3 Test Scenarios and Empirical Datasets

We will construct a benchmark dataset of **50 realistic meeting scenarios in HCMC**:
* **Scenario Set A (Collegiate Hubs)**: 20 scenarios with origins distributed around VNU Thu Duc, HCMUS District 5, Bach Khoa District 10, and RMIT District 7.
* **Scenario Set B (Extreme Outlier Asymmetry)**: 15 scenarios where 3 members are within 2 km of each other, but 1 member is 15 km away (tests whether the algorithm protects the outlier or forces a compromise).
* **Scenario Set C (Cross-River Routing)**: 15 scenarios spanning District 2 / Thu Thiem, Binh Thanh, and District 4 to stress-test real road network bridges vs straight-line illusions.

### 6.4 Acceptance Thresholds & Product Definition of "Better"

| Dimension | Baseline 1 (Midpoint) | Baseline 3 (Raw LLM) | FairPoint Target (Success Gate) |
| :--- | :--- | :--- | :--- |
| **Budget Constraint Accuracy** | ~50% (unfiltered) | 35% (frequent hallucinations) | **100% Strict Feasibility** |
| **Average Commute Disparity $\Delta T$**| 24.5 minutes | 28.0 minutes | **$\le 12.0$ minutes** ($\ge 50\%$ improvement) |
| **Worst-case Travel Time $T_{\max}$** | 42.0 minutes | 48.0 minutes | **$\le 28.0$ minutes** |
| **Route Feasibility on Road Graph** | 100% | ~40% (hallucinates paths) | **100% Real Graph Routes** |
| **Query Latency** | Manual (15-30 mins) | 4 - 8 seconds | **$< 1.5$ seconds** |

---

## 7. Team Workload Distribution & Implementation Roadmap

### 7.1 Division of Responsibilities (Group 5 - 4 Members)

| Member | Primary Ownership | Specific Sub-Tasks & Deliverables |
| :--- | :--- | :--- |
| **Member 1 (Data Lead)** | Module A: Data Collection & Preprocessing | • Overpass OSM POI extraction for HCMC cafes/workspaces.<br>• Menu price scraping & manual verification of top 100 student cafes.<br>• SQLite / SpatiaLite spatial schema setup and indexing. |
| **Member 2 (Algorithm Lead)** | Module B: Core Algorithmic Search Engine | • Implementation of spatial bounding & hard constraint pruning.<br>• Integration with OSRM / OpenRouteService Routing Table API.<br>• Implementation of the multi-objective ranking and scoring function. |
| **Member 3 (Benchmark Lead)** | Module C: Benchmark & Evaluation Suite | • Constructing 50 test scenarios across HCMC.<br>• Implementing Baseline 1 (Centroid) and Baseline 2 (Utilitarian).<br>• Writing automated evaluation scripts to compute $\Delta T$, Gini, latency, and budget compliance tables. |
| **Member 4 (Interface & Report Lead)** | Frontend Visualizer & Documentation | • Interactive Leaflet / Streamlit web interface to display origins, routes, and venue recommendations.<br>• Formatting final project report, slides, and AI usage declaration.<br>• Coordinating weekly Git commits and integration tests. |

### 7.2 Implementation Roadmap

```
Week 1 - 2: Foundation & Data Pipeline
[x] Define ill-defined & well-defined problem formulations.
[ ] Build Overpass API extraction script for HCMC POIs.
[ ] Clean and annotate initial dataset of 200+ cafes with price ranges and amenities.
[ ] Set up GitHub repository structure and unit testing framework.

Week 3 - 4: Core Engine & Routing Integration
[ ] Deploy local OSRM instance or configure OpenRouteService API key.
[ ] Implement Bounding Box + Hard Constraint pruning in Python/SQLite.
[ ] Implement Stage 4 multi-objective scoring function and TOPSIS ranking.
[ ] Build simple CLI to test end-to-end queries with 3 mock user coordinates.

Week 5: Benchmarking & Web Interface
[ ] Implement automated benchmark harness on the 50 test scenarios.
[ ] Generate comparative tables and box-plots (FairPoint vs Baseline 1 vs Baseline 3).
[ ] Build lightweight web dashboard (Streamlit / Leaflet) showing visual map routes.
[ ] Conduct A/B user satisfaction evaluation.

Week 6: Final Submission & Presentation
[ ] Finalize comprehensive project report in Markdown and render to PDF/HTML.
[ ] Rehearse final presentation slide deck.
[ ] Package deliverables into GroupID.zip with git logs and AI declaration.
```

---

## 8. Points for Team Discussion

Before finalizing the codebase, the team should discuss and reach consensus on these open design decisions:
1. **Self-Hosted vs. Cloud Routing API**:
   - *Option A*: Self-host an OSRM Docker container with Vietnam OSM data (free, unlimited queries, sub-10ms response time, but requires ~4GB RAM on someone's machine).
   - *Option B*: Use OpenRouteService free public API (simpler setup, limited to 40 requests/min and 2000 requests/day).
2. **Data Collection Scope**:
   - Do we limit our pilot dataset to central university districts (District 1, 3, 5, 10, Thu Duc) to ensure high data quality and 100% verified prices, or attempt automated city-wide coverage?
   - *(Recommendation)*: Focus on a high-density zone covering the 5 major university clusters first.
3. **Weight Calibration for the Scoring Function**:
   - What should be default weights between Egalitarian Fairness ($w_{\text{fair}}$) and Utilitarian Commute ($w_{\text{util}}$)? Should we provide an interactive slider for users to choose their priority?

---

## 9. References

1. Drezner, Z., & Hamacher, H. W. (Eds.). (2002). *Facility Location: Applications and Theory*. Springer Science & Business Media.
2. Kuhn, H. W. (1973). "A note on Fermat's problem". *Mathematical Programming*, 4(1), 98-107.
3. Luxen, D., & Vetter, C. (2011). "Real-time routing with OpenStreetMap data". In *Proceedings of the 19th ACM SIGSPATIAL International Conference on Advances in Geographic Information Systems* (pp. 513-516).
4. Deb, K., Pratap, A., Agarwal, S., & Meyarivan, T. (2002). "A fast and elitist multiobjective genetic algorithm: NSGA-II". *IEEE Transactions on Evolutionary Computation*, 6(2), 182-197.
5. OpenStreetMap Contributors. (2026). *Planet dump retrieved from https://planet.openstreetmap.org*.
