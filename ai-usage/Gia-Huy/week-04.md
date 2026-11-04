# AI Usage Log: Week 04

– Gemini. Gemini 3.8 Flash, Google, Antigravity Agentic Assistant, accessed 14:55 on November 03, 2026, prompt: “Setup the frontend and the backend for the project by installing required lib / framework.”, used to initialize Vite + React TypeScript frontend and scaffold FastAPI backend environment; AI initialized frontend, installed React packages (lucide-react, axios, video.js), created Python virtual environment backend/.venv, generated backend/requirements.txt, and created backend entrypoint backend/main.py, student opted to manually install Python packages.

– Gemini. Gemini 3.8 Flash, Google, Antigravity Agentic Assistant, accessed 14:56 on November 03, 2026, prompt: “Put the current ai usage to week 4 under the same folder.”, used to create ai-usage/Gia-Huy/week-04.md and migrate the current week's citation; AI created Week 04 log file and cleaned up Week 03, student reviewed.

– Gemini. Gemini 3.8 Flash, Google, Antigravity Agentic Assistant, accessed 16:10 on November 03, 2026, prompt: “ERROR: Could not find a version that satisfies the requirement torch (from versions: none) ERROR: No matching distribution found for torch”, used to diagnose PyTorch installation failure; AI identified Python 3.14 incompatibility and provided instructions to recreate virtual environment with Python 3.13, student reviewed.

– Gemini. Gemini 3.8 Flash, Google, Antigravity Agentic Assistant, accessed 16:37 on November 03, 2026, prompt: “Reinit the venv with python 3.14.10”, used to re-create backend virtual environment with Python 3.14.10; AI located Python 3.14.10 executable, re-created backend/.venv, and verified Scripts/Activate.ps1, student reviewed.

– Gemini. Gemini 3.8 Flash, Google, Antigravity Agentic Assistant, accessed 10:19 on November 04, 2026, prompt: “Update git ignore for the addition of backend and frontend”, used to expand root .gitignore for Python backend and Node/React frontend; AI added rules for venv, bytecode (__pycache__), environment files, media/cache directories, node_modules, build artifacts (dist/), logs, and untracked cached bytecode, student reviewed.

– Claude. Claude Opus 4.6, Anthropic, Antigravity Agentic Assistant, accessed 13:28 on November 04, 2026, prompt: “Propose a diagram for backend architecture. Use mermaid.”, used to design backend architecture diagrams; AI generated Mermaid diagrams detailing the high-level system, offline preprocessing pipeline, online search pipeline, and key interaction contracts, student reviewed.

– Gemini. Gemini 3.8 Flash, Google, Antigravity Agentic Assistant, accessed 14:17 on November 04, 2026, prompt: “Save this to the ADR and approve it. You can log this and the right above chat”, used to document and accept the backend architecture decision record; AI created adr/backend-architecture.md following the Michael Nygard template with 4 computational thinking pillars and approved status, and updated the AI usage log, student reviewed.
