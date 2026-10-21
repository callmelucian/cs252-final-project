# Group 05 - Task Distribution

## 1. General Information

- **Course:** CS252
- **Group:** Group 05
- **Project Topic:** Fair meeting-point planning for student groups
- **Repository:** [https://github.com/callmelucian/cs252-final-project](https://github.com/callmelucian/cs252-final-project)
- **Team Size:** 7 members

---

## 2. Contribution Summary

All 7 members contributed equally to the brainstorming, research, report writing, and presentation preparation for the Project Proposal phase.

| Student ID | Full Name | GitHub Username | Project Role | Primary Responsibilities (Proposal Phase) | Contribution |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 25125027 | Nguyễn Tấn Minh | [callmelucian](https://github.com/callmelucian) | Team Leader | Project coordination, Section 1 (Motivation & tool comparison), final review & submission packaging (`Group05.zip`) | $\approx 14.29\%$ |
| 25125084 | Trần Gia Huy | [FubuGold](https://github.com/FubuGold) | Main System Design | Section 3 (4 Pillars of Computational Thinking) & Section 4.1 (Overall 6-step system pipeline) | $\approx 14.29\%$ |
| 25125050 | Bùi Đỗ Thiên Ân | [Gasmask-Chan](https://github.com/Gasmask-Chan) | Algorithm & Logic Developer | Section 4.3, 4.4 & 4.5 (Candidate filtering $P'$, fairness scoring formula $S(p)$, and baseline comparison) | $\approx 14.29\%$ |
| 25125014 | Nguyễn Đức Huy | [SpheraXX](https://github.com/SpheraXX) | Front-end Developer | Section 2.1–2.4 (Target users, problem statement, I/O specification) & Presentation slide deck design | $\approx 14.29\%$ |
| 25125048 | Lý Trần Thái | [LyTranThai](https://github.com/LyTranThai) | Developer | Section 2.5–2.7 (10 representative use cases, scope/non-goals, success criteria) & PDF/HTML rendering | $\approx 14.29\%$ |
| 25125056 | Trần Đăng Khoa | [trankhoa8581](https://github.com/trankhoa8581) | Backend Developer | Section 4.2 (LLM query understanding & validation rules) & Section 5.2–5.3 (Technical feasibility & evaluation) | $\approx 14.29\%$ |
| 23125054 | Ngô Tấn Đạt | [diamondzone1](https://github.com/diamondzone1) | Security & Data | Section 5.1 & 5.4 (OSM/place data feasibility, risks & mitigations) & compliance docs (`ai_usage_declaration.md`, `task_distribution.md`) | $\approx 14.29\%$ |
| **Total** | | | | | **$100\%$** |

---

## 3. Detailed Breakdown of Tasks

### 3.1. Topic Selection Report (`topic-selection-report.md` & Rendered PDF/HTML)

- **Section 1 – Motivation (Nguyễn Tấn Minh):**
  - Defined the everyday meeting-point problem faced by student groups in Ho Chi Minh City (HCMC).
  - Investigated and tested existing tools (Google Maps, Gemini, social media, and midpoint finders such as *LetsJustMeet*) to identify their limitations regarding group constraints.
  - Articulated the motivation and alignment with Computational Thinking.

- **Section 2 – Problem Definition (Nguyễn Đức Huy & Lý Trần Thái):**
  - *Nguyễn Đức Huy:* Defined the target user persona, formal problem statement (ill-defined to well-defined transition), structured input schema, sample query, and expected output format.
  - *Lý Trần Thái:* Designed the 10 representative use cases (covering normal, edge, and refusal cases), defined project scope vs. non-goals, and established preliminary success criteria.

- **Section 3 – Initial 4 Pillars of Computational Thinking (Trần Gia Huy):**
  - *Decomposition:* Broke the assistant down into 6 modular sub-problems (query understanding, data, travel-time computation, filtering, scoring/ranking, and response).
  - *Pattern Recognition:* Identified spatial clustering near the group centroid, recurring request structure, single-source shortest-path reuse, the $n = 1$ single-user special case, and student habits.
  - *Abstraction:* Modeled the city as a weighted graph, members as origin nodes with constraints, places as structured records, and style tags as quantifiable scores.
  - *Algorithm Design:* Outlined the 3-stage high-level pipeline (spatial bounding/shortlist, scoring, and multi-objective ranking).

- **Section 4 – Planned Solutions (Trần Gia Huy, Trần Đăng Khoa & Bùi Đỗ Thiên Ân):**
  - *Trần Gia Huy (Section 4.1):* Designed the end-to-end processing flow ($\text{Request} \rightarrow \text{Understand} \rightarrow \text{Route} \rightarrow \text{Compute} \rightarrow \text{Rank} \rightarrow \text{Verify} \rightarrow \text{Respond}$).
  - *Trần Đăng Khoa (Section 4.2):* Specified the role of the LLM for structured query extraction and deterministic rule-based validation.
  - *Bùi Đỗ Thiên Ân (Sections 4.3, 4.4 & 4.5):* Formulated hard-constraint filtering $P'$, normalized travel-time metrics $\hat{T}_{\max}(p)$ and $\hat{T}_{\text{avg}}(p)$, style matching $m(p)$ (tag fraction and cosine similarity of embeddings), the combined scoring function $S(p)$, and the Version 1 vs. Version 2 baseline evaluation plan.

- **Section 5 – Feasibility (Ngô Tấn Đạt & Trần Đăng Khoa):**
  - *Ngô Tấn Đạt (Sections 5.1 & 5.4):* Assessed OpenStreetMap road network availability, planned the curated HCMC place dataset strategy, and compiled the risk and mitigation matrix.
  - *Trần Đăng Khoa (Sections 5.2 & 5.3):* Evaluated C++ technical feasibility, shortest-path runtime practicality, and classmate-based benchmark evaluation.

### 3.2. Presentation & Submission Deliverables (`Group05.zip`)

- **Presentation Slides:**
  - *Slide Design & Visuals:* Nguyễn Đức Huy & Lý Trần Thái.
  - *Content Structuring (Ill-defined problem, Well-defined problem, 4 Pillars, Planned Solutions):* All members contributed content corresponding to their report sections.
- **Report Formatting & Rendering (Markdown to PDF/HTML):** Lý Trần Thái & Nguyễn Tấn Minh.
- **AI Usage Declaration & Task Distribution Files:** Ngô Tấn Đạt & Nguyễn Tấn Minh.
- **Quality Assurance & Packaging (`Group05.zip` for Pre- and Post-Presentation):** Nguyễn Tấn Minh.

---

## 4. Shared Team Activities

In addition to individual assignments, all 7 members actively participated in:
1. Brainstorming candidate topics and selecting the fair meeting-point planner.
2. Reviewing and proofreading the complete report to ensure consistency in tone, notation, and scope.
3. Preparing for the live presentation session, Q&A defense, and post-presentation revisions based on feedback.