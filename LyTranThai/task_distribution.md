# Task Distribution & Git Contribution Log

**Course:** CS252 - Computational Thinking  
**Group:** Group 5  
**Project:** FairPoint - Optimal Multi-Origin Meeting Location Search  

---

## 1. Group Member Information & Responsibilities

| No. | Full Name | Student ID | Role | Key Assigned Deliverables | Planned Contribution |
| :---: | :--- | :---: | :--- | :--- | :---: |
| 1 | *[Member 1 Name]* | *[Student ID 1]* | **Data Lead** | • OpenStreetMap Overpass extraction scripts.<br>• Menu pricing & cafe amenity database schemas.<br>• Data verification and cleaning for HCMC POIs. | 25% |
| 2 | *[Member 2 Name]* | *[Student ID 2]* | **Algorithm Lead** | • Convex hull & spatial bounding logic.<br>• Integration with OSRM Matrix Routing Engine.<br>• Multi-objective scoring and ranking algorithms. | 25% |
| 3 | *[Member 3 Name]* | *[Student ID 3]* | **Benchmark Lead** | • Automated benchmark test suite (50 scenarios).<br>• Implementation of baselines (Centroid & Utilitarian).<br>• Quantitative metrics calculation ($\Delta T$, Gini, latency). | 25% |
| 4 | *[Member 4 Name]* | *[Student ID 4]* | **UI & Lead Writer** | • Map visualizer interface (Leaflet / Streamlit).<br>• Report & presentation slide deck coordination.<br>• AI usage declaration and submission packaging. | 25% |

---

## 2. Workload Breakdown by Pillar (Computational Thinking)

```
Project FairPoint Work Breakdown:
│
├── Pillar 1: Decomposition
│   ├── Sub-system A (Data Collection & POI Verification) -> Member 1
│   ├── Sub-system B (Routing & Multi-Objective Algorithm) -> Member 2
│   └── Sub-system C (Benchmark Evaluation Suite)         -> Member 3
│
├── Pillar 2: Pattern Recognition (Collaborative Group Effort)
│   ├── Geometric Median / Fermat-Weber formulation       -> Member 2
│   └── Facility Location & Isochrone Intersections        -> Member 1, 3
│
├── Pillar 3: Abstraction (Collaborative Group Effort)
│   ├── Graph network cost models & amenity vectors        -> Member 1, 2
│   └── Fairness scalarization (Minimax & Gini index)     -> Member 3
│
└── Pillar 4: Algorithm Design & Evaluation
    ├── Cascading filter pipeline & pseudocode            -> Member 2
    ├── Quantitative metrics testing & comparison         -> Member 3
    └── UI visualization & group presentation             -> Member 4
```

---

## 3. Git Commit Milestones

* `commit -m "Initial commit: repository setup and proposal draft"`
* `commit -m "docs: formalize ill-defined and well-defined problem specifications"`
* `commit -m "feat(data): add Overpass API queries and POI schema"`
* `commit -m "feat(algo): implement bounding box filter and OSRM table client"`
* `commit -m "feat(benchmark): add 50 synthetic test scenarios across HCMC"`
* `commit -m "docs: finalize project report, presentation deck, and AI declaration"`
