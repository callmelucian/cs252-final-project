# Title

## Status

Accepted

## Context

We need to choose a tech stack for the project, covering both Frontend and Backend frameworks.

### Computational Thinking Analysis

1. **Decomposition**: Break evaluation into 4 criteria:
   * *Runtime & Performance*: Execution speed, async responsiveness.
   * *Syntax & Usage Complexity*: Learning curve, boilerplate, developer ergonomics.
   * *Scalability*: Maintainability as features grow.
   * *Other factors*: Mainstream adoption, community support, team learning value.
2. **Pattern Recognition**:
   * *React + FastAPI*: Standard industry pairing for modern AI/data-driven apps (FastAPI handles high-speed API validation, React handles rich, interactive map/UI clients).
   * *Python Fullstack (Streamlit/Gradio)*: Best for rapid prototypes/demos, but limited for complex state and custom map interactions.
3. **Abstraction**:
   * Filter out low-level runtime micro-benchmarks and extreme edge cases.
   * Focus primarily on **developer ergonomics & usability**: how easily and cleanly the team can build, integrate, and maintain the UI and API.
4. **Algorithmic Design (Selection Recipe)**:
   * *Step 1*: Filter out options with restrictive UI/state control (eliminates Gradio/Streamlit for production UX).
   * *Step 2*: Select backend with cleanest API contract & native async (FastAPI over Flask/Django).
   * *Step 3*: Select frontend with greatest map/library ecosystem and strongest industry alignment (React over Vue/Reflex).

### Evaluated Frontend Options

#### JavaScript / TypeScript Frameworks

* **React**
  * *Pros*: Industry standard with the largest ecosystem and community; vast selection of battle-tested UI and map libraries (e.g., Leaflet, Mapbox); team familiarity.
  * *Cons*: Requires separate frontend tooling/build pipeline (e.g., Vite) and state management setup; more boilerplate than full-Python frameworks.
* **Vue**
  * *Pros*: Gentle learning curve, clean single-file component (SFC) architecture, official state management and routing solutions out of the box.
  * *Cons*: Smaller ecosystem and fewer niche third-party libraries compared to React.

#### Python-centric Frameworks

* **Streamlit**
  * *Pros*: Flexible layout customization, rich community ecosystem, native Markdown/LaTeX support, solid look and feel.
  * *Cons*: Re-executes the entire script on every user interaction (requires caching to mitigate).
* **Gradio**
  * *Pros*: Rapid prototyping with minimal code, smooth event handling without full reruns, tailored for AI demos.
  * *Cons*: Rigid layouts with limited UI customization; feels more like a demo than a full application.
* **Reflex (Python compiled to Next.js/React)**
  * *Pros*: Near-native web app UX/performance, avoids full script reruns, built-in FastAPI/WebSocket server.
  * *Cons*: Steeper learning curve, smaller community makes debugging harder.

### Evaluated Backend Options

* **FastAPI**
  * *Pros*: High performance, native asynchronous support, automatic OpenAPI/Swagger documentation, robust validation via Pydantic.
  * *Cons*: Minimalist API-first focus; requires third-party packages for ORM/admin tooling.
* **Flask**
  * *Pros*: Lightweight, simple syntax, high structural flexibility, extensive ecosystem.
  * *Cons*: Limited native async capabilities compared to FastAPI.
* **Django**
  * *Pros*: Full-featured batteries-included framework (ORM, admin, auth).
  * *Cons*: Overkill for lightweight services, steeper learning curve, less streamlined for AI/data microservice pipelines.

## Decision

Our final decision is the following:
- Frontend: ReactJS
  - Reason: We will use this for the Frontend, as it is not very complex to learn and have a big communities for support. Moreover, Also, it is widely used in the industry.
- Backend: FastAPI
  - Reason: We will use the industry standard for the Backend. We choose Python in order to connect to the AI portion simpler.

## Consequences

We have choosen our tech stack.
