# The problem

The statement: Find a topic for the course project.

We propose a topic for the course: An application (either app or webapp) that helps find a suitable places for group meeting.

Input: A set of location.

Output: The midpoint of the location and some recommendation for the meeting.

# 1. Decomposition

// ***Answer the question pls*** //

The problem is find a topic for the course project. In order to achieve the best result, in this case is the highest score for the course.

Therefore, we need to divide the problem into multiple requirements:
- Feasibility: Can the project be completed without spending too much money for data, API or other, and within the time constraints.
    - Dataset: Does the dataset available for free and can be used?
    - Complexity: Does the project requires learning too many new tools or the scope of the codebase is too big?
    - External tools requirements: Does the project need to use external tools, API,...? Does it cost money? If so, how much? 
- Uniqueness: Is there any other solution, tool, app for the topic? Does our project provide any improvement or cover specific cases?
- Usability: Does the problem actually exist in real life and need to be solved? Does our solution usable in real life without major difficulties?
    - Scalability: Is the project scalable in the future?
    - Practicality: Can we use the project easily without any major difficulties or require specific tools/app that the user cannot provide?
- Target audience: What is the target audience? Can it be used by those outside of the target audience?

# 2. Pattern Recognition

There exist online webistes and apps that solve our problem. The common pattern are:
- Use Google Map and its API for location searching. Then, it calculates the midpoint from inputed location.
- The map is worldwide, which means the target audience is everyone that need meeting and everywhere in Google Maps coverage.

# 3. Abstraction

Though we provides a lot of requirements and consideration for the project part 1, we cannot satisfy all at the same time. Therefore, we need to have priorities. For this project, we will put feasibility and usability as the highest priorities. Which means we should looks how other solutions work and does not care about the UI/UX at this stage.

# 4. Algorithmic Design

Step 1: Provide a topic.
Step 2: Research about the topic. Find other solutions and/or papers.
Step 3: Communicate with the team to refine the proposal.
Step 4: Make a plan for the project.
Step 5: Implement the project, with testing.
Step 6: Final testing.
Step 7: Submit the project.

