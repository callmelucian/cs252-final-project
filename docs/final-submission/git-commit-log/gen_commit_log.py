"""Generate the team Git Commit Log (Section 0 summary + Section 1..N per member).

Usage (from any folder):
    python gen_commit_log.py <path-to-cs252-final-project> [output.md]

Counts every commit reachable from the GitHub branches (refs/remotes/origin/*), once each.
Run `git fetch --prune origin` first so deleted or new branches are reflected.
"""
import subprocess
import sys
sys.stdout.reconfigure(encoding="utf-8")
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Member -> git author names used by that member. Edit here if someone has another handle.
MEMBERS = [
    ("25125027", "Nguyễn Tấn Minh", ["callmelucian", "Claude"]),  # "Claude" = Tấn Minh's Claude Code sessions
    ("25125084", "Trần Gia Huy", ["FubuGold"]),
    ("25125050", "Bùi Đỗ Thiên Ân", ["GasmaskChan", "Gasmask-Chan", "An Thien Bui-Do"]),
    ("25125014", "Nguyễn Đức Huy", ["SpheraXX"]),
    ("25125048", "Lý Trần Thái", ["LyTranThai", "Lý Trần Thái"]),
    ("25125056", "Trần Đăng Khoa", ["trankhoa8581"]),
    ("23125054", "Ngô Tấn Đạt", ["TanDat", "diamondzone1"]),
]
# Author names that are an AI agent run by a member. Their commits count for that member (above),
# and are marked "(Claude Code)" in the summary.
AI_AUTHORS = set()
AGENT_NAMES = {"Claude"}

# Contribution % agreed by the team (total 100).
CONTRIB = {"25125027": 25, "25125084": 27, "25125050": 13, "25125014": 11,
           "25125048": 11, "25125056": 8, "23125054": 5}
assert sum(CONTRIB.values()) == 100

# Demo video link per member. Empty = not given yet.
FEATURE = {"25125027": "Study Notebooks & AI Study Notes Generation",
           "25125084": "User AuthN and Account Management",
           "25125050": "Feature 4: Interactive YouTube-Style Video Preview & Timeline Navigation",
           "25125014": "Corpus (Folder) Management & Video Organization",
           "25125048": "Search Preference Settings and Diagnostics",
           "25125056": "Multimodal Prompt-Guided Search & Ranking",
           "23125054": "Video Upload, Progressive Indexing & Video Lifecycle"}
VIDEO = {"25125027": "https://youtu.be/PWYte0NFE5k", "25125084": "https://youtu.be/2sMBQ8-661o",
         "25125050": "https://youtu.be/isJYgm5Ij1k", "25125014": "https://youtu.be/3OCgkqHsfko",
         "25125048": "https://youtu.be/cmSktODRuuc", "25125056": "https://youtu.be/Iq9fwuRbXI4", "23125054": "https://youtu.be/YwnoakKW_vM"}

# Reasoning for each member whose % differs from their share of commits (Section 0).
REASONING = [
    "**Nguyễn Tấn Minh: about 54 % of commits, 25 %.** 95 of Tấn Minh's commits were made by Claude Code sessions "
    "Tấn Minh ran (code audits and fixes done by an AI agent and reviewed by Tấn Minh; logged in Tấn Minh's AI usage "
    "file, weeks 06–09), and the merge commits (counted separately) are integration work. Many of the other "
    "commits are documents and slides. The share is set below Gia Huy's because Gia Huy designed and built most of "
    "the system these fixes apply to.",
    "**Trần Gia Huy: about 21 % of commits, 27 % (highest).** System architect: designed and built the backend, "
    "the 10-stage pipeline, storage and search, SigLIP 2, Docker, authentication, and most tests. Most of the "
    "running system is Gia Huy's work. 1 of the 60 commits repeats an earlier one (same `git patch-id`: `8e35b11` = `593a5f2`).",
    "**Bùi Đỗ Thiên Ân: about 9 % of commits, 13 %.** The Figma design work happened outside Git, and the frontend "
    "commits are large and grouped (+7,960 lines).",
    "**Nguyễn Đức Huy: about 7 % of commits, 11 %.** Segmentation threshold study (F1 0.91), OCR/segmenter "
    "profiling, the Local Hugging Face verifier, the final-slide review and speaking script, and the commit-log "
    "generator. The Week 04–05 work was on the `ndhuy` branch, which was deleted and later restored and merged.",
    "**Lý Trần Thái: about 3 % of commits, 11 %.** Few commits but large ones (+15,690 lines, about 1,743 per "
    "commit): two whole modules (the `lecture_stt` ASR package with its benchmarks, and the chart processor) were "
    "built on separate branches and committed in batches. The research and handover reports for both are also Trần Thái's work.",
    "**Trần Đăng Khoa: about 5 % of commits, 8 %.** 5 of Đăng Khoa's commits repeat an earlier commit (same "
    "`git patch-id`: `dd54d40` = `3da7d46`, `cc4d36d` = `31f0955`, `bbcb2fd` = `5a7d670`, `5cc0658` = `1633783`, "
    "`200d424` = `0086195`), so they count the same work twice. Raised for work that is not in Git: collecting the "
    "video corpus and writing pilot and benchmark queries (Team B), plus the CPU OCR/segmenter speed-up.",
    "**Ngô Tấn Đạt: about 1 % of commits, 5 %.** The Lecture outline feature was committed as one commit "
    "(`8c9c132`). Raised for work that is not in Git: the Team B video corpus and queries, and pipeline checks on "
    "real videos (Tấn Đạt's AI usage log, weeks 08–10).",
    "**Deleted branches:** every feature branch was merged into `main` before it was deleted on GitHub, so all "
    "commits are on `main` and counted. The `Branch` column therefore shows `main` for every commit.",
]

# Main tasks per member (from the report, Appendix D). Edit before submitting.
TASKS = {
    "25125027": "Team leader; Week 2–6 proposals and slides; OCR research, OmniDocBench benchmark and Kaggle GPU notebook; OCR resolution experiment; demo-critical fixes and Gemini verifier for the MVP demo; code audits and fixes, progressive indexing (Claude Code sessions); integrating the CPU speed-up and faster ASR; final report, slides and submission.",
    "25125084": "System design and backend: FastAPI, SQLite/FAISS/BM25, 10-stage orchestrator, OCR/ASR/segmenter integration, SigLIP 2, Docker CUDA, ADRs, pytest suite; Figma UI wiring; authentication and user management; final report draft.",
    "25125050": "Frontend: Figma UI, React + Vite, frontend–backend wiring, byte-range streaming, YouTube-style video preview, speed-drag UX, offline fallback, sidebar and storage quota; final slides fixes.",
    "25125014": "H04 slide-pipeline CLI and LPM trial; data-format spec; segmenter F1 sweep (t = 8); revised Week 05 CT deck; OCR/segmenter profiling; Local Hugging Face verifier; final-slide review; commit-log generator.",
    "25125048": "ASR research and benchmarks (faster-whisper vs PhoWhisper, English-only models, OCR-assisted ASR); `lecture_stt` CLI; chart processor; ASR and chart handover reports.",
    "25125056": "Week 02 task distribution and report sections 4.2 and 5.2–5.3; video corpus and queries (Team B); dual-trigger segmentation prototype; ingestion pipeline scaffolding; ASR/OCR wrapper research; CPU OCR/segmenter speed-up.",
    "23125054": "Team contract setup; video corpus and queries (Team B); pipeline checks on real videos; Lecture outline (automatic chapters) feature.",
}

SKIP_EXT = (".pdf", ".docx", ".pptx", ".png", ".jpg", ".jpeg", ".mp4", ".zip", ".json", ".csv", ".lock", ".svg", ".ipynb", ".pt")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def stats(lst):
    nm = [c for c in lst if not c["merge"]]
    return len(nm), len(lst) - len(nm), sum(c["added"] for c in nm), sum(c["deleted"] for c in nm)


def collect(repo):
    """Return (commits, groups, unknown, branches) for every commit on the GitHub branches."""
    fmt = "%x1e%H%x1f%h%x1f%an%x1f%ad%x1f%P%x1f%S%x1f%s"
    raw = git(repo, "log", "--remotes=origin", "--source", "--date=format:%Y-%m-%d %H:%M",
              f"--format={fmt}", "--numstat")
    commits = []
    for block in raw.split("\x1e")[1:]:
        head, _, stat = block.partition("\n")
        full, short, author, date, parents, source, subject = head.split("\x1f")
        added = deleted = 0
        for line in stat.splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and parts[0] != "-" and not parts[2].lower().endswith(SKIP_EXT):
                added += int(parts[0]); deleted += int(parts[1])
        commits.append(dict(hash=short, full=full, author=author, date=date, merge=len(parents.split()) > 1,
                            branch=source.replace("refs/remotes/", "").replace("origin/HEAD", "main").replace("origin/", ""), subject=subject,
                            added=added, deleted=deleted))

    on_main = set(git(repo, "log", "origin/main", "--format=%h").split())
    for c in commits:
        if c["hash"] in on_main:
            c["branch"] = "main"

    by_name = {n: sid for sid, _, names in MEMBERS for n in names}
    groups = defaultdict(list)
    unknown = defaultdict(int)
    for c in commits:
        if c["author"] in AI_AUTHORS:
            groups["AI"].append(c)
        elif c["author"] in by_name:
            groups[by_name[c["author"]]].append(c)
        else:
            unknown[c["author"]] += 1

    branches = sorted(b.strip().replace("origin/", "") for b in git(repo, "branch", "-r").splitlines() if "HEAD" not in b)
    # Same patch-id = identical change committed again (rebase / cherry-pick), not just a similar message.
    log = subprocess.run(["git", "-C", str(repo), "log", "--remotes=origin", "--no-merges", "-p", "--no-textconv", "--no-ext-diff", "--format=commit %H"],
                         capture_output=True, check=True).stdout
    pid = subprocess.run(["git", "-C", str(repo), "patch-id", "--stable"], input=log,
                         capture_output=True, check=True).stdout.decode()
    patch = {}
    for line in pid.splitlines():
        p_id, h = line.split()
        patch[h] = p_id
    for c in commits:
        c["patch"] = patch.get(c["full"], c["full"])
    return commits, groups, unknown, branches


def duplicates(lst):
    """Return [(kept, repeat), ...] for non-merge commits whose change is identical to an earlier one."""
    seen, pairs = {}, []
    for c in sorted((c for c in lst if not c["merge"]), key=lambda c: c["date"]):
        if c["patch"] in seen:
            pairs.append((seen[c["patch"]], c))
        else:
            seen[c["patch"]] = c
    return pairs


def main():
    repo = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("git-commit-log.md")
    commits, groups, unknown, branches = collect(repo)
    total_nm = sum(stats(groups[sid])[0] for sid, _, _ in MEMBERS)

    L = []
    L.append("# Git Commit Log — CS252 Group 05\n")
    L.append(f"Generated {datetime.now():%Y-%m-%d %H:%M} from the GitHub repository "
             "`callmelucian/cs252-final-project`.\n")
    L.append(f"**Branches scanned ({len(branches)}):**\n")
    L.extend(f"{i}. `{b}`" for i, b in enumerate(branches, 1))
    L.append("")
    L.append("**Counting rules:**\n")
    L.append("- Each commit is counted **once**, even if it is on several branches.")
    L.append("- **Commits** = non-merge commits. Merge commits are counted in a separate column.")
    L.append("- **Lines** = lines added / deleted in non-merge commits. Binary and generated files are excluded: "
             "PDF, Office files, images, video, JSON, CSV, notebooks, model weights.")
    L.append("- **Branch** = `main` if the commit is on `main`; otherwise one feature branch that contains it.\n")

    L.append("## Section 0 — Summary\n")
    L.append("| # | Student ID | Full name | Git username(s) | Commits | Merges | Lines +/− | Share of commits | Contribution % | Demo video (feature) |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for i, (sid, name, names) in enumerate(MEMBERS, 1):
        n, m, a, d = stats(groups[sid])
        used = [x for x in names if any(c["author"] == x for c in groups[sid])]
        agent = sum(1 for c in groups[sid] if not c["merge"] and c["author"] in AGENT_NAMES)
        users = ", ".join(f"`{u}`" + (" (Claude Code)" if u in AGENT_NAMES else "") for u in used) or "—"
        cnt = f"{n} ({n - agent} own + {agent} Claude Code)" if agent else str(n)
        share = f"{100 * n / total_nm:.1f} %" if total_nm else "0 %"
        L.append(f"| {i} | {sid} | {name} | {users} | {cnt} | {m} | +{a:,} / −{d:,} | {share} | **{CONTRIB[sid]} %** | {(FEATURE[sid] + ': ' if sid in FEATURE else '') + (VIDEO.get(sid) or '**[link]**')} |")
    L.append(f"| | | **Total** | | **{total_nm}** | | | **100 %** | **{sum(CONTRIB.values())} %** | |")
    L.append("")
    L.append("**Contribution %** was agreed by the team (total 100 %). *Share of commits* is shown only for reference. "
             "Commits authored by `Claude` were made by Claude Code sessions run by Nguyễn Tấn Minh and count for Tấn Minh; "
             "Tấn Minh's *Lines* include them.\n")
    L.append("### Reasoning (where % and commit count differ)\n")
    L.extend(f"- {r}" for r in REASONING)
    L.append("")

    L.append("### Main tasks\n")
    for sid, name, _ in MEMBERS:
        L.append(f"- **{name}:** {TASKS.get(sid, '[TBD]')}")
    L.append("")
    if unknown:
        L.append("> **Unmapped authors (check):** " + ", ".join(f"`{k}` ({v})" for k, v in unknown.items()) + "\n")

    sections = [(sid, name) for sid, name, _ in MEMBERS]
    for i, (sid, name) in enumerate(sections, 1):
        lst = sorted(groups[sid], key=lambda c: c["date"])
        n, m, a, d = stats(lst)
        L.append(f"## Section {i} — {name}\n")
        L.append(f"{n} commits, {m} merges, +{a:,} / −{d:,} lines.\n")
        L.append("| Date | Hash | Branch | Author | Message | +/− |")
        L.append("|---|---|---|---|---|---|")
        for c in lst:
            msg = c["subject"].replace("|", "\\|")
            tag = " *(merge)*" if c["merge"] else ""
            L.append(f"| {c['date']} | `{c['hash']}` | `{c['branch']}` | {c['author']} | {msg}{tag} | +{c['added']} / −{c['deleted']} |")
        L.append("")

    out.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {out} ({len(commits)} commits, {len(branches)} branches)")
    for sid, name, _ in MEMBERS:
        print(f"  {name}: {stats(groups[sid])}")
    print(f"  unknown: {dict(unknown)}")


if __name__ == "__main__":
    main()
