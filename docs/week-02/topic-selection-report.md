# Group 05 Topic Selection Report: Fair meeting-point planning for student groups

## 1. Motivation

### 1.1. The everyday problem

Student groups meet all the time: project teams, study groups, clubs, contest teams. Every meeting starts with the same question: *where should we meet?* When members live in different parts of Ho Chi Minh City (HCMC), the answer is rarely obvious. One person may come from District 5, another from Thủ Đức, another from Gò Vấp, and each has their own budget, diet, and idea of a good place.

A typical student request illustrates the challenge:
> *"Find a venue where none of the members travels more than 10 km (with travel distance distributed fairly), each member spends no more than 50,000 VND, and the space is suitable for a 5-hour study session."*

Today, groups usually solve this by hand (guessing a geometric "middle" area on the map and browsing nearby places) or asking Gemini. The group then argues in a chat until someone gives in. The result is often **unfair** (one person travels much longer than everyone else) or **ignores a constraint** (the place is too expensive, crowded, or lacks vegetarian options).

### 1.2. Limitations of existing tools

- **Map tools (Google Maps, including its Gemini features)** are strong at finding places around *one* location and filtering by price, rating, or category. However, they are designed around a single origin. As far as we know, they do not take several starting points and look for a place that is fair for everyone.
- **Social media** (Facebook groups, TikTok, food review pages) is very good for discovering places by *style* (quiet, aesthetic, good for studying). However, reviews are scattered across posts and are hard to search by location, so they do not help with the "fair for everyone" part at all.
- **Midpoint-finder websites and apps** do exist. For example, *LetsJustMeet* lets the user enter several locations and pick a travel mode (drive, cycle, or walk). It shows each person's travel time to the midpoint, lets each person set a travel-time limit, and lists places of a chosen category (such as cafés) near the midpoint. So it does balance travel time. However, in our test the only filter on places was the category: we found no way to set a spending budget, dietary needs, or opening hours, or to ask for a place suited to studying. It is also a general-purpose tool, not tailored to HCMC students.
- **Manual midpoint guessing** works for two people but breaks down quickly with more members, because the geometric midpoint ignores roads, rivers, bridges, and travel time.

To our knowledge, no common tool combines *multiple origins* and *travel time* with *group preferences* (budget, diet, style) in a single search. Midpoint finders such as *LetsJustMeet* come closest, but they cover only the travel side.

### 1.3. Why we chose this topic

- **Real and recurring need.** Our own teams have run into this problem. For example, one member's ICPC team has struggled to agree on meeting places, and searching with Google Maps or Gemini did not help much.
- **Clear target users.** A concern raised in class was whether a project like this would attract enough users. We think a focused scope answers this: university students meet in groups every week, so the need never goes away.
- **A good Computational Thinking problem.** The task naturally mixes vague human language ("somewhere cheap and quiet") with precise computation (shortest paths, constraint checks, ranking). This fits the course goal of turning an ambiguous need into a reliable computational process.

## 2. Problem definition

### 2.1. Target users

University students in HCMC who need to choose a meeting place for a small group (roughly 2 to 8 people) for studying, project work, or eating together.

### 2.2. Problem statement

Given the starting locations of all group members and the group's constraints and preferences, recommend a short, ranked list of meeting places that are **feasible** (they satisfy every hard constraint) and **fair** (no member has to travel unreasonably longer than the others).

The first version will cover a limited area of HCMC. The design should allow the area and the place dataset to grow later.

### 2.3. Input

The user can describe the request in free text, or fill in a simple form. In both cases, the system extracts the same structured information:

| Field | Example | Required? |
| :--- | :--- | :--- |
| Members' starting locations | District 5, Thủ Đức, Gò Vấp | Yes |
| Group size | 5 people | Yes (can be inferred) |
| Budget per person | around 50,000 VND | Optional |
| Dietary needs | one vegetarian | Optional |
| Meeting time | Saturday, 2 PM | Optional |
| Purpose / style | quiet, good for studying | Optional |

Sample query:

> *"5 of us, coming from District 5, Thủ Đức and Gò Vấp, budget around 50k each, one vegetarian. Where should we meet?"*

### 2.4. Output

A ranked list of a few candidate places (for example, the top 3 to 5). For each place, the system shows:

- the name, address, and category of the place;
- the estimated travel time for each member;
- why the place was chosen (for example, "the longest trip is 25 minutes, within budget, has vegetarian options").

If no place satisfies all constraints, the system says so clearly and suggests which constraint to relax.

### 2.5. Representative use cases

| # | Use case | Example request | Expected behavior |
| :--- | :--- | :--- | :--- |
| 1 | Basic meeting | "3 of us from District 1, District 3, and Bình Thạnh." | Return places with balanced travel times. |
| 2 | Budget limit | "5 people, max 50k each." | Only return places within the budget. |
| 3 | Dietary need | "One of us is vegetarian." | Only return places with vegetarian options. |
| 4 | Style preference | "A quiet café where we can study for 3 hours." | Prefer places tagged as quiet / study-friendly. |
| 5 | Meeting time | "Friday at 9 PM." | Exclude places that are closed at that time. |
| 6 | One far-away member | "Two of us in District 1, one in Thủ Đức." | Avoid placing the meeting right next to the two close members. |
| 7 | Missing information | "Find somewhere near us." | Ask the user for the starting locations. |
| 8 | Impossible constraints | "Under 10k, vegetarian, open at 3 AM." | Report no result and suggest relaxing a constraint. |
| 9 | Outside coverage | "One of us is coming from Vũng Tàu." | Explain that the location is outside the supported area. |
| 10 | Off-topic request | "Book a table for us." | Explain that booking is not supported. |

### 2.6. Scope and non-goals

**In scope for the first version:**

- Road network of HCMC for travel-time estimation.
- A small, curated set of places (cafés and eateries) in a few selected districts.
- Hard constraints: budget, dietary needs, opening hours.
- Soft preferences: style tags such as quiet, spacious, or study-friendly.

**Non-goals (for now):**

- Real-time traffic and weather.
- Booking, payment, or messaging group members.
- Covering every place in HCMC or areas outside the city.
- Public transport routing (we assume motorbike travel, the most common mode for students in HCMC).

**Future upgrades (incorporating instructor feedback):**

During our proposal presentation, the instructor suggested extending the project to cover two practical features:

- **User history and profile caching:** A local cache of members' usual starting locations, default budgets, and dietary needs. For recurring groups (such as project teams that meet weekly), this saves time by avoiding repetitive input, and helps the system suggest new spots instead of repeating the same venue.
- **Real-time group-chat agent:** Adding the assistant directly into a group chat (such as Messenger or Telegram). Instead of filling out a form, the group discusses naturally in the chat. The bot follows the conversation, picks up starting locations and preferences as members send messages (*"I'm at District 5"*, *"budget around 50k"*, *"need somewhere quiet to study"*), and automatically updates its recommended places as new preferences come in.

### 2.7. Preliminary success criteria

These targets are early estimates. We will refine them once we have a test set.

- **Constraint correctness:** 100% of recommended places satisfy all hard constraints.
- **Query understanding:** the structured fields extracted from free text match the expected fields in at least 90% of test queries.
- **Fairness:** the top recommendation's longest travel time is close to the best value available in our dataset.
- **Responsiveness:** a result is returned within a few seconds.
- **Usefulness:** in a small trial with real student groups, most groups find at least one recommendation acceptable.

## 3. Initial 4 pillars of Computational Thinking

This section records our first, rough application of the four pillars. We expect to revise it as the project progresses.

### 3.1. Decomposition

We break the assistant down into three modular architectural subsystems encompassing 6 distinct sub-problems that can be built and tested separately:

1. **Resources collection & data management:**
   - a street-map graph of HCMC with an estimate of travel time on each road;
   - a curated dataset of places with location coordinates, price range, dietary options, opening hours, and style tags;
   - spatial query mechanisms to index places efficiently.
2. **Solution phases (core algorithmic pipeline):**
   - **Query understanding:** turn a free-text request into structured fields (origins, budget, diet, time, style);
   - **Travel-time computation:** estimate how long each member needs to reach each candidate place;
   - **Filtering:** remove places that break a hard constraint;
   - **Scoring and ranking:** compare the remaining places across several criteria (fairness, travel time, style match) and order them.
3. **Architecture & user interaction:**
   - turn free text into structured queries via validated schemas;
   - present results with travel-time breakdowns and explanatory justifications, or ask for clarification when information is missing.

### 3.2. Pattern recognition

- **Good candidates cluster near the "center" of the group.** Because travel time grows with distance on a road network, good meeting places usually lie somewhere around the geometric centroid of the members' locations. This is only a heuristic: rivers, bridges, and one-way streets can move the best area away from the centroid (Thủ Đức across the Saigon River is a typical example).
- **Requests share the same structure.** Almost every request is a combination of the same few fields: origins, group size, budget, diet, time, and style. This means a single fixed schema can describe most requests.
- **The same computation repeats.** For every request we need the travel time from each member to many places. This is a repeated shortest-path problem, which suggests computing distances from each origin once instead of once per place.
- **Single-user food search is a special case of our problem.** Many food recommenders rank places by "near me and matches what I want". If our group has only one member ($n = 1$), the fairness part disappears and our scoring reduces to exactly that (see Section 4.4). Our problem generalises the single-user case to a group.
- **Students share common habits.** Student groups often look for places that are cheap, close, and sometimes tucked away in small alleys that big delivery apps miss. These habits can serve as sensible defaults when a request leaves something out (for example, assuming a typical student budget), and they explain why a hand-curated dataset is useful.

### 3.3. Abstraction

We keep only the details that matter for the decision, mapping real-world entities into computational models:

| Real world entity | Our computational model | Left out (non-essential details) |
| :--- | :--- | :--- |
| **Streetmap / Roads** | Weighted graph (intersections = nodes, roads = edges), weighted by travel time | Building shapes, architectural geometry, street names |
| **Member** | Starting coordinate + personal constraints (e.g., vegetarian) | Personal demographics, full user profiles, chat history |
| **Place / Venue** | Structured record (location, price range, dietary flag, opening hours, food type, style tags) | Photos, full menus, long text reviews, decor styling |
| **Request** | Fixed structured query with standardized fields | Natural language phrasing variations, casual pleasantries |

In addition:
- **Style becomes something we can compare.** Vague words such as "quiet" or "good for studying" are turned into a match score between the request and each place (Section 4.4).
- **Locally, the map can be treated as flat.** Within one city, the Earth's curvature is negligible, so straight-line distance between coordinates is a cheap approximation. We use it only for rough filtering; real travel time still comes from the road graph.

### 3.4. Algorithm design

At a high level, we plan a three-stage pipeline:

1. **Spatial bounding and shortlist:** use the members' locations to limit the search to a reasonable area (using cheap straight-line distance), then keep only places in that area that pass the hard constraints.
2. **Scoring:** for each shortlisted place, compute the travel time for every member and a score that combines fairness, total travel time, and style match.
3. **Multi-objective ranking:** order the places by score and return the top few, with an explanation for each.

The details of each stage are described in Section 4.

## 4. Solutions we are planning to do

This section describes our initial plan. It is intentionally simple; we will improve it through testing in later weeks.

### 4.1. Overall pipeline

Following the pipeline suggested in the project brief, a request flows through these steps:

**Request → Understand → Route → Compute → Rank → Verify → Respond**

| Step | What happens | Main technique |
| :--- | :--- | :--- |
| Understand | Extract origins, budget, diet, time, and style from the request. | LLM with a fixed output schema |
| Route | Decide whether to search, ask for clarification, or refuse. | Rule-based checks |
| Compute | Compute travel times and filter places. | Shortest paths on the road graph |
| Rank | Score and order the remaining places. | Weighted scoring |
| Verify | Re-check that every result satisfies all hard constraints. | Deterministic checks |
| Respond | Show results with travel times and reasons. | Template-based text |

### 4.2. Query understanding with an LLM

Understanding free text such as "budget around 50k each, one vegetarian" is where language is ambiguous, so this is where an LLM is justified. The LLM's only job is to convert the request into a fixed structured format (for example, JSON with the fields listed in Section 2.3). It does **not** choose or rank places.

After extraction, simple rules validate the output: locations must be recognisable, the budget must be a positive number, and so on. If a required field is missing or invalid, the system asks the user instead of guessing.

### 4.3. Candidate shortlist and hard constraints

Let the group have $n$ members, and let $P$ be the set of places in our dataset. For a request with budget $B$, we keep only the places that satisfy every hard constraint:

$$
P' = \lbrace\, p \in P \mid \text{price}(p) \le B,\ \text{diet}(p) \text{ satisfies the group},\ \text{open}(p) \text{ at the meeting time} \,\rbrace
$$

To keep the search small, we may also limit $P'$ to places within some straight-line distance of the group's centroid. This bound will be tuned later. With only about a hundred places, simply checking every place is fast enough. If the dataset grows, a spatial index such as a k-d tree or geohash grid can find nearby places without scanning the whole list.

### 4.4. Fairness scoring (preliminary)

Let $t_i(p)$ be the estimated travel time of member $i$ to place $p$, computed as the shortest-path time (for example, with Dijkstra's algorithm) on a road graph built from OpenStreetMap data, assuming motorbike speeds. We consider two simple quantities:

$$
T_{\max}(p) = \max_{1 \le i \le n} t_i(p), \qquad T_{\text{avg}}(p) = \frac{1}{n} \sum_{i=1}^{n} t_i(p)
$$

$T_{\max}(p)$ measures fairness (how long the worst trip is), and $T_{\text{avg}}(p)$ measures overall convenience. We also let $m(p) \in [0, 1]$ be how well the place matches the requested style, where $1$ is a perfect match.

**Style match.** We plan to start simple: $m(p)$ is the fraction of requested style tags that the place has (and $0$ for every place if no style is requested). Later, we may compare meanings instead of exact words by turning the request's style text and each place's description into embedding vectors $\mathbf{q}$ and $\mathbf{v}_p$, then using cosine similarity rescaled to $[0, 1]$:

$$
m(p) = \frac{1}{2} \left( 1 + \cos(\mathbf{q}, \mathbf{v}_p) \right)
$$

Embeddings would only measure similarity; they would not choose or rank places.

**Putting terms on the same scale.** Travel times are in minutes while $m(p)$ has no unit, so the terms cannot be weighted fairly as they are. We therefore divide each travel-time term by its best value among the feasible places:

$$
\hat{T}_{\max}(p) = \frac{T_{\max}(p)}{\min_{q \in P'} T_{\max}(q)}, \qquad \hat{T}_{\text{avg}}(p) = \frac{T_{\text{avg}}(p)}{\min_{q \in P'} T_{\text{avg}}(q)}
$$

so that the best place has a value of $1$ and a place that is twice as slow has a value of $2$.

A first version of the score, where lower is better, is:

$$
S(p) = \alpha \, \hat{T}_{\max}(p) + \beta \, \hat{T}_{\text{avg}}(p) - \gamma \, m(p)
$$

where $\alpha, \beta, \gamma \ge 0$ are weights. We will choose these weights later by testing on our use cases; at this stage, the formula only shows which factors we intend to balance. The places in $P'$ are sorted by $S(p)$ in increasing order, and the top few are returned.

**The single-user case.** When $n = 1$, we have $T_{\max}(p) = T_{\text{avg}}(p) = t_1(p)$, so the score simply balances "how close" against "how well it matches", which is how a typical single-user food recommender works.

### 4.5. Baseline for comparison

To show that each design choice actually helps, we will compare against both existing tools and an internal naive baseline:

- **External Tool Benchmark (*LetsJustMeet*):** We evaluate against existing midpoint finders such as *LetsJustMeet*. As demonstrated in our testing, while it balances travel times across starting locations in HCMC, it filters venues solely by category (e.g., cafés) without checking budget limits, dietary needs, or study suitability.
- **Internal Baseline (Version 1):** Rank places by straight-line distance from the geometric centroid of the group, ignoring roads and waterways.
- **Planned Solution (Version 2):** Rank places by road-graph travel time using the multi-objective fairness score in Section 4.4.

Running these on the same 10 use cases (Section 2.5) demonstrates where geometric and category-only baselines fail (particularly when members live across natural obstacles like the Saigon River in Thủ Đức). This provides measurable before/after evidence for our iterative improvement cycle.

### 4.6. Future feature upgrades based on instructor feedback

During our proposal presentation, the instructor suggested two extensions to make the system more useful in everyday student life:

1. **User history and preference caching:**
   Remembering members' habitual starting locations, typical budgets, and dietary restrictions in a local cache. This saves time for teams that meet regularly (like our own project group), so members do not have to re-enter the same information every week. It also allows the system to avoid recommending the same place twice in a row.

2. **Real-time group-chat agent:**
   Adding the assistant directly into a group chat (such as Messenger or Telegram). Instead of filling out a form, the group discusses naturally in the chat. The bot follows the conversation, picks up starting points and constraints as members send messages (for example: *"I'm in District 5"*, *"budget 50k"*, *"need a quiet study café"*), and automatically updates its recommended places as new preferences come in.

## 5. Feasibility

### 5.1. Data availability

- **Road network:** OpenStreetMap provides free, openly licensed road data for HCMC, which is enough to build a routing graph.
- **Places:** OSM also contains many cafés and restaurants, but price, dietary options, and style information are often missing. We plan to build a curated dataset of 200–300 places in a few selected districts, adding these verified fields ourselves. If this takes too long, we will narrow the area further.

### 5.2. Technical feasibility

- Shortest-path search on a city-sized road graph is a well-known problem, and running it once per member keeps the computation small.
- The filtering and scoring steps are simple deterministic logic that is easy to implement and test.
- Using an LLM only for query parsing keeps the AI part small and replaceable: if the LLM fails, the structured form still works.
- We plan to implement the core logic in C++, following our team's coding agreement.

### 5.3. Demand and evaluation

- The target users are our own classmates, so collecting realistic test queries and running a small user trial is practical.
- The use cases above give us a starting point for a benchmark test set. Each case has a clear expected behavior that we can check automatically.

### 5.4. Risks and mitigations

| Risk | Mitigation |
| :--- | :--- |
| Travel-time estimates are inaccurate without traffic data. | Accept approximate times for now; compare a few routes against Google Maps to measure the error. |
| Curating place data takes longer than expected or is challenging. | Focus on 200–300 venues in key university clusters (e.g., District 5, Thủ Đức) before expanding. |
| The LLM misreads a request. | Validate its output with rules and ask the user to confirm extracted fields. |
| Choosing score weights is hard. | Start with simple weights and adjust them based on test results. |
| Problem scope may appear too narrow to demonstrate full Computational Thinking depth. | Emphasize multi-objective optimization (minimax fairness vs. utilitarian average), graph abstraction of urban road networks, and incorporate the instructor-suggested upgrades (user history caching and real-time chatbox agent tracking). |
