**Project: Hyper-Local Food Recommender System (HCMUS Area)**

**Problem Formulation**

* **Problem:** Context-aware, hyper-local restaurant recommendation system tailored for HCMUS students/residents based on natural language queries.
* **Input:** User’s current GPS coordinates + Natural language prompt (e.g., food type, flavor, temperature, price constraints).
* **Output:** Top 1-5 nearest and highly relevant restaurant locations (prioritizing absolute distance and semantic matching over traffic conditions).

---

**4 Pillars of Computational Thinking**

**1. Decomposition**

* **Data Acquisition:** Aggregation of static map data (Foody, ShopeeFood,...) and exclusive "insider" data (student group reviews/Tiktok) via API interception or scraping.
* **NLP:** Feature extraction from unstructured user prompts.
* **Ranking Engine:** Scoring formula balancing *Relevance* (food match) and *Distance*.
* **Scalability Handling:** Spatial partitioning techniques for broader city-level queries.

**2. Pattern Recognition**

* **Hybrid Model:** Intersection of Spatial Search (like Google Maps) and Semantic Search (like Gemini/ChatGPT).
* **Behavioral Patterns:** Extracting specific student dining habits (e.g., cheap, nearby, hidden alleys) from community-driven datasets rather than mainstream delivery apps.

**3. Abstraction**

* **Semantic Space:** Translating abstract concepts ("cravings", "menus") into mathematical n-dimensional Vectors.
* **Geographic Space:** Flattening the local map into a 2D Cartesian grid, ignoring Earth's curvature for optimal local-scale computation.
* **Scoring Model:** Reducing the complex decision-making process into a unified mathematical function maximizing total points.

**4. Algorithmic Design**

* **Spatial Filtering:** `Geohashing` or `K-d Tree` algorithms (filtering out distant zones, reducing search space).
* **Relevance Scoring:** `Word Embeddings` + `Cosine Similarity` (measuring the angle between user prompt vector and restaurant profile vector).
* **Distance Scoring:** `Euclidean Distance` algorithm (Pythagorean theorem on coordinates for faster computation over Haversine).
* **Final Ranking:** Sorting array based on `Target_Score = (w1 * Relevance) - (w2 * Distance)`.