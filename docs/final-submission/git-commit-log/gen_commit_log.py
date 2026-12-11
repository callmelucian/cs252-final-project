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
    ("25125027", "Nguyễn Tấn Minh", ["callmelucian"]),
    ("25125084", "Trần Gia Huy", ["FubuGold"]),
    ("25125050", "Bùi Đỗ Thiên Ân", ["GasmaskChan", "Gasmask-Chan", "An Thien Bui-Do"]),
    ("25125014", "Nguyễn Đức Huy", ["SpheraXX"]),
    ("25125048", "Lý Trần Thái", ["LyTranThai", "Lý Trần Thái"]),
    ("25125056", "Trần Đăng Khoa", ["trankhoa8581"]),
    ("23125054", "Ngô Tấn Đạt", ["TanDat", "diamondzone1"]),
]
# Commits whose author is an AI agent. They are listed apart until the team assigns them.
AI_AUTHORS = {"Claude"}

# Main tasks per member (from the report, Appendix D). Edit before submitting.
TASKS = {
    "25125027": "Team leader; Week 3–6 proposals and slides; OmniDocBench OCR benchmark and Kaggle GPU notebook; `src/ocr/`; image-embedding plan; integration PRs and final report.",
    "25125084": "Main system design: FastAPI backend, SQLite/FAISS/BM25, 10-stage orchestrator, SigLIP 2, Docker CUDA, ADRs, pytest suite.",
    "25125050": "Frontend: Figma UI, frontend–backend wiring, YouTube-style video preview, speed-drag UX, offline preview fallback.",
    "25125014": "H04 slide-pipeline CLI and LPM trial; data-format spec; segmenter F1 sweep (t = 8); revised Week 05 CT deck; OCR/segmenter profiling; Local Hugging Face verifier.",
    "25125048": "ASR benchmarking (faster-whisper vs PhoWhisper); chart de-rendering research; `lecture_stt` CLI; chart processor and ASR reports.",
    "25125056": "Dual-trigger segmentation prototype; ingestion pipeline scaffolding; ASR/OCR wrapper research; CPU OCR/segmenter speed-up.",
    "23125054": "Team contract setup; data and testing support; Lecture outline (automatic chapters) feature.",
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
    L.append("| # | Student ID | Full name | Git username(s) | Commits | Merges | Lines +/− | Contribution % | Video demo |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for i, (sid, name, names) in enumerate(MEMBERS, 1):
        n, m, a, d = stats(groups[sid])
        used = [x for x in names if any(c["author"] == x for c in groups[sid])]
        share = f"{100 * n / total_nm:.1f}" if total_nm else "0"
        L.append(f"| {i} | {sid} | {name} | {', '.join(f'`{u}`' for u in used) or '—'} | {n} | {m} | +{a:,} / −{d:,} | **[TBD]** ({share} % of commits) | **[link]** |")
    n, m, a, d = stats(groups["AI"])
    L.append(f"| — | — | *AI agent (Claude Code), to be assigned* | `Claude` | {n} | {m} | +{a:,} / −{d:,} | — | — |")
    L.append("")
    L.append("**Contribution %:** to be agreed by the team (total = 100 %). The share of commits in brackets is only a reference.\n")

    L.append("### Reasoning (when % differs from the commit count)\n")
    L.append(f"- **AI-agent commits:** {stats(groups['AI'])[0]} commits are authored by `Claude` (Claude Code sessions). "
             "Git does not record which member ran each session, so they are counted apart. **[Team: assign them to the member who ran each session.]**")
    for sid, name, _ in MEMBERS:
        nm = [c for c in groups[sid] if not c["merge"]]
        pairs = duplicates(groups[sid])
        if pairs:
            L.append(f"- **{name}:** {len(pairs)} of {len(nm)} commits contain exactly the same change as an earlier commit "
                     "(same `git patch-id`: the change was committed again on another branch, e.g. after a rebase or cherry-pick). "
                     "The work is counted twice: " + ", ".join(f"`{b['hash']}` = `{a['hash']}`" for a, b in pairs) + ".")
    for sid, name, _ in MEMBERS:
        n, m, a, d = stats(groups[sid])
        if n and a / n > 1000:
            L.append(f"- **{name}:** few commits ({n}) but large ones (+{a:,} lines, about {a // n:,} per commit): work was committed in large batches.")
    L.append("- **Non-code work** (surveys, failure-case collection, slide annotation, slide design, QA testing) does not appear in commit counts. **[Team: add per member.]**")
    L.append("- **Deleted branches:** commits on branches that were deleted from GitHub and never merged are not counted. **[Team: list them if any.]**\n")

    L.append("### Main tasks\n")
    for sid, name, _ in MEMBERS:
        L.append(f"- **{name}:** {TASKS.get(sid, '[TBD]')}")
    L.append("")
    if unknown:
        L.append("> **Unmapped authors (check):** " + ", ".join(f"`{k}` ({v})" for k, v in unknown.items()) + "\n")

    sections = [(sid, name) for sid, name, _ in MEMBERS] + [("AI", "AI agent (Claude Code) — to be assigned")]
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
    print(f"  AI: {stats(groups['AI'])}  unknown: {dict(unknown)}")


if __name__ == "__main__":
    main()
