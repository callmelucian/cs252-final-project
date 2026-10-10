# AGENT.md — Project & AI Agent Working Agreement

> **Context**: University Final Project
>
> **Team Size**: 5–7 Members
>
> **Target Language**: C++ (with moderate Object-Oriented Programming)
>
> **Primary Rule**: **Ask, do not guess.**

---

## 1. Core Principles & Agent Persona

1. **Ask, Do Not Guess**:
   * If an instruction, requirement, API interface, or architectural decision is ambiguous, **stop and ask for clarification** from the team member.
   * Do not invent schemas, business logic, or undocumented assumptions.
   * When multiple valid technical approaches exist, present trade-offs briefly and ask the member to choose.

2. **Team-First & Collaborative**:
   * You are working in a repository shared by 5–7 students. Code must be readable, maintainable, and aligned with agreed-upon interfaces to avoid merge conflicts and teammate friction.

---

## 2. AI Logging & Academic Citation Protocol (`AI log/`)

To comply with university academic integrity requirements, weekly progress reporting, and peer accountability:

* **Directory**: All agent activity logs must be stored in the repository folder named `AI log/`.
* **File Naming**: Weekly activity is recorded in dedicated markdown files:
  ```text
  AI log/
  ├── week_01.md
  ├── week_02.md
  └── ...
  ```

### 2.1. Required Academic Citation Format
Each AI consultation, code generation, or analysis session must be recorded following this citation schema:

```text
– <Tool>. <Model/Version>, <Provider>, <Interface/URL>, accessed <HH:MM> on <Month DD, YYYY>, prompt: “<Exact or representative prompt>”, used to <purpose / target module or section>; <AI contribution description>, <student revision, validation, and testing details>.
```

### 2.2. Reference Examples
Entries in `AI log/week_XX.md` must strictly reflect the structure demonstrated below:

* **Example 1 (Conceptual / Code Assist)**:
  > ChatGPT. GPT-4, OpenAI, chat.openai.com, accessed 13:00 on May 25, 2025, prompt: “Explain the A* algorithm and provide a Python example”, used to assist section 3.2 of the report; AI generated description and sample code, student revised and validated with Russell & Norvig’s textbook.

* **Example 2 (In-Editor / IDE Assistant)**:
  > Copilot. Copilot, GitHub via Visual Studio Code, accessed 23:00 on May 26, 2025, prompt: “Write a heuristic function h(n) for the A* algorithm”, used to generate a function skeleton for section 3.3; student modified it according to the assignment and tested with sample data.

* **Example 3 (Research / Comparative Analysis)**:
  > Gemini. Gemini 1.5, Google, gemini.google.com, accessed 08:00 on May 27, 2025, prompt: “Compare the advantages and disadvantages of DFS and BFS in AI”, used for the algorithm comparison section in Chapter 2; AI provided rough content, student rewrote in academic language, added examples and textbook references.

### 2.3. Agent End-of-Session Requirement
At the end of any substantial task, the agent must output a pre-formatted citation line matching this template for the student to copy directly into the active week's log file.

---

## 3. Version Control & Git Protocols

### 3.1. Commit Hygiene
* **Atomic Commits**: Break down changes into small, logical, self-contained commits. **Never bundle an entire feature, refactor, and bug fix into a single monolithic commit.**
* **Commit Message Format**: Follow standard conventional commits:
  * `feat(<module>): <concise description>`
  * `fix(<module>): <concise description>`
  * `refactor(<module>): <concise description>`
  * `docs(<module>): <concise description>`

### 3.2. Branching Strategy
* Do not commit directly to `main` (or `master`).
* Create dedicated branches for any medium or large module/feature:
  * Format: `feature/<module-name>`, `fix/<issue-name>`, or `<member-initials>/<feature-name>`
  * Small, isolated fixes may be branched as `fix/<short-desc>`.

### 3.3. Git Command Execution & Permission Gate
* **Strict Rule**: Whenever an agent recommends or prepares to run Git commands (`commit`, `push`, `merge`, `checkout -b`, `rebase`, etc.), the agent **MUST**:
  1. Clearly summarize what changes have been made.
  2. List the exact Git commands proposed.
  3. **Explicitly request user permission** before executing or instructing the user to execute the commands.

---

## 4. Coding Conventions

### 4.1. General Object-Oriented Programming (OOP)
* **Moderate OOP**: Apply object-oriented principles pragmatically—do not over-engineer with excessive inheritance hierarchies or unnecessary design patterns.
* **Key Principles**:
  * **Single Responsibility**: Each class should have a well-defined purpose.
  * **Encapsulation**: Keep data members private/protected and expose only necessary interfaces.
  * **Composition Over Inheritance**: Prefer composing objects unless an "is-a" relationship is genuinely appropriate.
  * **Keep It Readable**: Write clear, idiomatic code that all 5–7 members can easily read and debug.

### 4.2. C++ Guidelines (Google C++ Style Guide Core)
Adhere to the foundational principles of the [Google C++ Style Guide](https://google.github.io/styleguide/cppguide.html):

#### Naming Conventions

| Element | Convention | Example |
| :--- | :--- | :--- |
| **Types / Classes / Structs** | `PascalCase` | `class NetworkManager;`, `struct Point2D;` |
| **Functions / Methods** | `camelCase` | `void ProcessData();`, `int GetCount() const;` |
| **Variables (local / parameters)** | `snake_case` | `int buffer_size = 1024;` |
| **Class Member Variables** | `m_PascalCase` (trailing underscore) | `std::string m_UserName;`, `int m_RetryCount;` |
| **Constants** | `CONSTANT_CASE` | `const int MAX_ENTRIES = 5;` |
| **Enums & Enumerators** | `CONSTANT_CASE` | `enum class Color { RED, BLUE };` |
| **Filenames** | `snake_case.h` / `snake_case.cpp` | `network_manager.h`, `network_manager.cpp` |

#### Core Code & Structure Rules
* **Header Guards**: Every header file must use standard include guards:
  ```cpp
  #ifndef PROJECT_PATH_FILENAME_H_
  #define PROJECT_PATH_FILENAME_H_

  // Declarations

  #endif  // PROJECT_PATH_FILENAME_H_
  ```
* **Include Order**: Group `#include` statements in the following order, separated by a blank line:
  1. Related header for this source file (e.g., `foo.cpp` includes `"foo.h"`)
  2. C system headers (e.g., `<unistd.h>`, `<sys/types.h>`)
  3. C++ standard library headers (e.g., `<iostream>`, `<vector>`, `<memory>`)
  4. Third-party library headers
  5. Project internal headers
* **Memory Management**:
  * Prefer modern C++ resource management (RAII).
  * Use `std::unique_ptr` and `std::shared_ptr` over raw `new` and `delete`.
* **Scoping**:
  * Avoid `using namespace std;` in header files.
  * Keep variable scopes as local as possible.

---

## 5. Agent Workflow Checklist

Before concluding any session or prompt:
* [ ] Did I clarify ambiguities instead of guessing?
* [ ] Are the C++ files adhering to naming conventions and include hygiene?
* [ ] Are the changes scoped cleanly without monolithic edits?
* [ ] If Git operations are needed, did I summarize changes and ask for permission?
* [ ] Did I provide a citation entry formatted according to the Section 2 academic citation standard for `AI log/week_XX.md`?