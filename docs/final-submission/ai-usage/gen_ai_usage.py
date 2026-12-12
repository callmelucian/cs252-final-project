"""Build the team AI Usage log (Section 0 summary + Section 1..N per member).

Usage (from any folder):
    python gen_ai_usage.py <path-to-cs252-final-project>

Reads each member's files under ai-usage/ and writes ai-usage-log.md and ai-usage-log.html
next to this script. Each member's logs are copied unchanged; only their headings are moved
two levels down so they sit under the member's section. Print the HTML to PDF for submission.
"""
import html
import re
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

# Same order as the Git Commit Log. Files are listed in the order they are copied.
MEMBERS = [
    ("25125027", "Nguyễn Tấn Minh", "Team Leader & OCR / Integration Lead",
     ["Tan-Minh/ai-usage-declaration.md"] + [f"Tan-Minh/week-{w:02d}.md" for w in range(2, 10)]),
    ("25125084", "Trần Gia Huy", "System Architect & Backend Lead",
     ["Gia-Huy/ai-usage-declaration.md"]),  # already holds the full verbatim log of every week
    ("25125050", "Bùi Đỗ Thiên Ân", "Frontend & Video UX Lead",
     ["Thien-An/ai-usage-summarize.md", "Thien-An/week-04.md", "Thien-An/week-05.md",
      "Thien-An/week-06.md", "Thien-An/week-07.md", "Thien-An/week-10.md"]),
    ("25125014", "Nguyễn Đức Huy", "Segmentation, Profiling & Reranker Developer",
     ["Duc-Huy/ai-usage-NguyenDucHuy.md"]),  # already holds the full log of every week
    ("25125048", "Lý Trần Thái", "ASR & Chart Pipeline Developer",
     ["Tran-Thai/ai-usage-declaration.md", "Tran-Thai/week-05.md", "Tran-Thai/week-06.md",
      "Tran-Thai/week-07.md", "Tran-Thai/week-08.md", "Tran-Thai/week-10.md"]),
    ("25125056", "Trần Đăng Khoa", "Pipeline Segmentation & CPU OCR Developer",
     ["Dang-Khoa/ai-usage-declaration.md", "Dang-Khoa/week-08.md", "Dang-Khoa/week-10.md"]),
    ("23125054", "Ngô Tấn Đạt", "Lecture Outline & Feature Developer",
     ["Tan-Dat/ai-usage-declaration.md", "Tan-Dat/week-08.md", "Tan-Dat/week-09.md",
      "Tan-Dat/week-10.md"]),
]

# Section 0: one row per member. Written from each member's own declaration; edit here.
SUMMARY = {
    "25125027": dict(
        tools="Claude Code (Anthropic): Claude Opus 5.5 in the Claude desktop app and in claude.ai/code cloud "
              "sessions; Claude Sonnet 5.5. Google Antigravity with Claude Opus 4.6 (1 session).",
        period="19 Oct – 12 Dec 2026",
        purpose="Topic-selection report and slides; OCR model research and the OmniDocBench OCR benchmark "
                "(Kaggle GPU notebook); image-embedding model plan; OCR input-resolution experiment; fixes for six "
                "demo-critical defects before the 21/11 MVP demo; team schedule, branch merges and status reports; Week 05, MVP "
                "and final slides and the final report; two code audits with fixes, progressive indexing and hardware "
                "effort levels in cloud sessions (the 95 `Claude` commits); CPU speed-up integration, study notebooks, "
                "Gemini / Claude Haiku / None model setting; final submission.",
        why="To survey many OCR and embedding models quickly, write benchmark and notebook code that had to run on "
            "CPU, Colab and Kaggle, fix several backend and frontend defects under the demo deadline, and run long "
            "audit-and-fix tasks in cloud sessions while working on other parts of the project."),
    "25125084": dict(
        tools="Google Antigravity with Gemini 3.8 Flash (most sessions); Claude Opus 4.6 inside Antigravity "
              "(occasionally).",
        period="27 Oct – 11 Dec 2026",
        purpose="Tech-stack, API and database ADRs; FastAPI backend, SQLite / FAISS / BM25 storage, 10-stage "
                "pipeline orchestrator, OCR / ASR / segmenter integration, SigLIP 2 embedder, Docker / CUDA; "
                "authentication and roles; Figma UI wiring; final report.",
        why="To manage a full-stack and ML system in 10 weeks: AI took the boilerplate, test fixtures and "
            "cross-file refactoring, leaving more time for architecture, data contracts and integration."),
    "25125050": dict(
        tools="Google Antigravity with Gemini 3.8 Flash and Gemini 4; Figma MCP tools inside Antigravity.",
        period="5 Nov – 9 Dec 2026",
        purpose="Figma-to-React UI and the move to React + Vite; frontend–backend integration specs and API client; "
                "byte-range video streaming; video preview redesign (overlay controls, gestures, speed drag, "
                "offline fallback); sidebar and storage quota.",
        why="To turn Figma designs into React components faster, and to find the root cause of playback, "
            "upload and Docker issues quickly."),
    "25125014": dict(
        tools="Claude Code (Anthropic), Claude Opus 5.5 in the Claude desktop app. No other AI tool.",
        period="4 Nov – 11 Dec 2026",
        purpose="LPM dataset trial and the H04 slide-pipeline CLI; data-format spec; segmentation threshold sweep "
                "(F1 0.91 at t = 8); Week 05 CT slides; OCR / segmenter profiling; Local Hugging Face verifier; "
                "final-slide review and speaking script; commit statistics.",
        why="To work faster on routine scripts, test many videos and settings in limited time, and get a second "
            "reader for the slides."),
    "25125048": dict(
        tools="Google Antigravity with Gemini 2.5, Gemini 3.8 Flash and Gemini 4.",
        period="10 Nov – 12 Dec 2026",
        purpose="`lecture_stt` ASR command-line package and ASR benchmarks (CPU vs GPU, English-only models, "
                "OCR-assisted ASR); chart / graph processor (ADR, detection, extraction, CPU speed-up); ASR and "
                "chart handover reports; Week 05 CT report; demo environment setup.",
        why="To design, benchmark and document two modules in a short time, and to fix environment problems "
            "(Python wheels, PATH, VAD, GPU limits) quickly."),
    "25125056": dict(
        tools="Google Antigravity with Gemini 4 Hydrogen. No other AI tool.",
        period="1 – 12 Dec 2026",
        purpose="CPU speed-up of slide segmentation (`FastVisualSegmenter`, about 1,149 video-FPS) and OCR "
                "(PP-OCRv6 tiny, 1280 px downscale, incremental and global OCR reuse; about 3× faster at the same "
                "accuracy); recovering table text and inline formulas; CPU ingestion profiler and a 100-image "
                "OmniDocBench benchmark; final demo checklist and demo environment for Feature 3.",
        why="To profile and diagnose a multi-stage OCR and segmentation pipeline on a CPU-only laptop quickly, and "
            "to run controlled comparisons of model settings with regression tests."),
    "23125054": dict(
        tools="OpenAI Codex (Codex desktop app, GPT-6 model family).",
        period="1 – 12 Dec 2026",
        purpose="Tracing the upload-to-search pipeline; diagnosing OCR / ASR runtime failures and partial indexing; "
                "checking the stored SigLIP 2 embeddings against search results; Lecture outline (automatic "
                "chapters) feature and its Notebook integration; demo preparation.",
        why="To understand a large existing pipeline quickly and check each part (keyframes, OCR, ASR, vectors, "
            "search) on real videos before building a feature on top of it."),
}

ENTRY = re.compile(r"^\s*[-–—]\s.*\baccessed\b", re.M)


def demote(text):
    out, fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and re.match(r"#{1,6}\s", line):
            hashes = len(line) - len(line.lstrip("#"))
            line = "#" * min(6, hashes + 2) + line[hashes:]
        out.append(line)
    return "\n".join(out).strip()


def main():
    repo = Path(sys.argv[1]).resolve()
    src = repo / "ai-usage"
    here = Path(__file__).resolve().parent

    data = []
    for sid, name, role, files in MEMBERS:
        texts = [(f, (src / f).read_text(encoding="utf-8")) for f in files if (src / f).exists()]
        missing = [f for f in files if not (src / f).exists()]
        # Count each logged entry once: skip summary files when the member also has weekly files.
        weekly = [t for f, t in texts if "/week-" in f] or [t for _, t in texts]
        entries = sum(len(ENTRY.findall(t)) for t in weekly)
        data.append((sid, name, role, texts, missing, entries))

    L = ["# AI Usage Log — CS252 Group 05\n",
         f"Compiled {datetime.now():%Y-%m-%d %H:%M} from the `ai-usage/` folder of "
         "`callmelucian/cs252-final-project`. Each member's logs are copied unchanged in Sections 1–7; "
         "only their headings are moved down so they fit under the section.\n",
         "## Section 0 — Summary\n",
         "| # | Member | AI tools and models | Period | Logged entries |",
         "|---|---|---|---|---|"]
    for i, (sid, name, role, texts, missing, entries) in enumerate(data, 1):
        s = SUMMARY.get(sid)
        if s is None:
            L.append(f"| {i} | {name} ({sid}) | **[missing: no AI usage log submitted yet]** | — | — |")
        else:
            L.append(f"| {i} | {name} ({sid}) | {s['tools']} | {s['period']} | {entries} |")
    L.append("\n*Logged entries* = entries in the member's weekly logs (one entry per prompt or session, "
             "as each member recorded them).\n")
    L.append("*Week numbers:* Tấn Minh's files use calendar weeks (Monday–Sunday, Week 03 = 26 Oct – 1 Nov), "
             "so 9–12 Dec is in `Tan-Minh/week-09.md`. Other members number weeks from the course schedule, so the same "
             "days are in their `week-10.md`. The dates in each entry are the same either way.\n")

    for i, (sid, name, role, texts, missing, entries) in enumerate(data, 1):
        s = SUMMARY.get(sid)
        L.append(f"### 0.{i} {name} — {role}\n")
        if s is None:
            L.append("**[Missing: no AI usage log has been submitted yet. Add `ai-usage/<Name>/` and rerun this "
                     "script.]**\n")
            continue
        L.append(f"- **Tools:** {s['tools']}")
        L.append(f"- **Used for:** {s['purpose']}")
        L.append(f"- **Why AI:** {s['why']}")
        L.append(f"- **Full log:** Section {i}.\n")

    for i, (sid, name, role, texts, missing, entries) in enumerate(data, 1):
        L.append(f"\n---\n\n## Section {i} — {name} ({sid})\n")
        if not texts:
            L.append("**[Missing: no AI usage log submitted yet.]**\n")
            continue
        for f, t in texts:
            L.append(f"*Source: `ai-usage/{f}`*\n")
            L.append(demote(t) + "\n")
        for f in missing:
            L.append(f"**[Missing file: `ai-usage/{f}`]**\n")

    md = "\n".join(L) + "\n"
    (here / "ai-usage-log.md").write_text(md, encoding="utf-8")
    write_html(md, here / "ai-usage-log.html")
    for sid, name, role, texts, missing, entries in data:
        print(f"  {name}: {len(texts)} files, {entries} entries" + (f", MISSING {missing}" if missing else "")
              + ("" if texts else "  <-- no log"))


def write_html(md, out):
    try:
        import markdown
        body = markdown.markdown(md, extensions=["tables", "fenced_code"])
    except ImportError:
        body = "<pre>" + html.escape(md) + "</pre>"
    css = """body{font-family:'Times New Roman',serif;font-size:11pt;line-height:1.4;max-width:180mm;margin:auto}
h1,h2,h3,h4,h5,h6{font-family:'Segoe UI',sans-serif;color:#1E3A5F}h2{border-bottom:1.5px solid #2563EB;
page-break-before:always}h2:first-of-type{page-break-before:avoid}table{border-collapse:collapse;width:100%;
font-size:9.5pt}th,td{border:1px solid #cbd5e1;padding:4px 6px;vertical-align:top}th{background:#F1F5F9}
code{font-family:Consolas,monospace;font-size:9pt}pre{white-space:pre-wrap}@page{size:A4;margin:18mm}"""
    out.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>AI Usage Log — CS252 Group 05"
                   f"</title><style>{css}</style></head><body>{body}</body></html>", encoding="utf-8")


if __name__ == "__main__":
    main()
