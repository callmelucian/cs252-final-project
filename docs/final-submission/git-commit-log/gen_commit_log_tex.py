"""Render the Git Commit Log as LaTeX in the style of the final report, then compile it.

Usage:
    python gen_commit_log_tex.py <path-to-cs252-final-project> [output.tex]

Uses the same data and rules as gen_commit_log.py. Run `git fetch --prune origin` first.
Compile with XeLaTeX (the report fonts: Times New Roman, Segoe UI, Consolas).
"""
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_commit_log import MEMBERS, TASKS, collect, duplicates, git, stats  # noqa: E402

# Roles as printed on the report's cover page.
ROLES = {
    "25125027": "Team Leader \\& OCR / Integration Lead",
    "25125084": "System Architect \\& Backend Lead",
    "25125050": "Frontend \\& Video UX Lead",
    "25125014": "Segmentation, Profiling \\& Reranker Developer",
    "25125048": "ASR \\& Chart Pipeline Developer",
    "25125056": "Pipeline Segmentation \\& CPU OCR Developer",
    "23125054": "Lecture Outline \\& Feature Developer",
}
# Folder under ai-usage/ on main -> member; a video link is read from video-demo.md or README.md there.
AI_USAGE_DIRS = {"Gia-Huy": "25125084", "Thien-An": "25125050", "Duc-Huy": "25125014",
                 "Tan-Minh": "25125027", "Minh": "25125027", "Thai": "25125048", "Khoa": "25125056",
                 "Dang-Khoa": "25125056", "Tan-Dat": "23125054", "Dat": "23125054"}

PREAMBLE = r"""\documentclass[11pt,a4paper]{article}
\usepackage{fontspec}
\setmainfont{Times New Roman}
\setsansfont{Segoe UI}
\setmonofont{Consolas}[Scale=0.88]
\usepackage[margin=2.1cm,headheight=15pt]{geometry}
\usepackage{booktabs,longtable,tabularx,array,xcolor,colortbl,enumitem,float,caption,fancyhdr,titlesec,tcolorbox,multicol,xurl,hyperref}
\definecolor{NavyPrimary}{HTML}{1E3A5F}
\definecolor{BlueAccent}{HTML}{2563EB}
\definecolor{SlateMuted}{HTML}{475569}
\definecolor{TintBg}{HTML}{F1F5F9}
\definecolor{WarnAmber}{HTML}{B45309}
\hypersetup{colorlinks=true,linkcolor=NavyPrimary,urlcolor=BlueAccent,
  pdftitle={CS252 Group 05 - Git Commit Log},pdfauthor={Group 05 - VNUHCM University of Science (APCS)}}
\setlength{\parindent}{0pt}
\setlength{\parskip}{5pt}
\setlength{\emergencystretch}{2em}
\setlist[itemize]{leftmargin=1.4em,itemsep=2pt,topsep=3pt}
\setlist[enumerate]{leftmargin=1.8em,itemsep=0pt,topsep=2pt}
\captionsetup{font=small,labelfont={bf,color=NavyPrimary}}
\newcolumntype{Y}{>{\raggedright\arraybackslash}X}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}
\newcolumntype{R}[1]{>{\raggedleft\arraybackslash}p{#1}}
\titleformat{\section}{\Large\sffamily\bfseries\color{NavyPrimary}}{\thesection}{0.8em}{}[\vspace{2pt}{\color{BlueAccent}\titlerule[0.8pt]}]
\titleformat{\subsection}{\large\sffamily\bfseries\color{NavyPrimary}}{\thesubsection}{0.6em}{}
\titlespacing*{\section}{0pt}{14pt}{6pt}
\titlespacing*{\subsection}{0pt}{10pt}{4pt}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\small\sffamily\color{SlateMuted}CS252 $\cdot$ Prompt-Guided Navigation in Lecture Videos}
\fancyhead[R]{\small\sffamily\color{SlateMuted}Group 05 $\cdot$ Git Commit Log}
\fancyfoot[C]{\small\sffamily\color{SlateMuted}Page \thepage}
\renewcommand{\headrulewidth}{0.4pt}
\newtcolorbox{ctbox}[2][NavyPrimary]{colback=TintBg,colframe=#1,boxrule=0.8pt,arc=2pt,
  left=8pt,right=8pt,top=6pt,bottom=6pt,fonttitle=\sffamily\bfseries\small,title=#2}
\newcommand{\todo}[1]{\textcolor{WarnAmber}{\textbf{[#1]}}}
"""


def tex(s):
    s = s.replace("\\", "\\textbackslash{}")
    for ch in "&%$#_{}":
        s = s.replace(ch, "\\" + ch)
    s = s.replace("~", "\\textasciitilde{}").replace("^", "\\textasciicircum{}")
    s = s.replace("\\textbackslash\\{\\}", "\\textbackslash{}")
    return s


def md_inline(s):
    """Escape text and turn `code` into \\texttt{code}."""
    parts = s.split("`")
    return "".join(tex(p) if i % 2 == 0 else f"\\texttt{{{tex(p)}}}" for i, p in enumerate(parts))


def video_links(repo):
    links = {}
    files = git(repo, "ls-tree", "-r", "--name-only", "origin/main", "ai-usage/").splitlines()
    for f in files:
        parts = f.split("/")
        if len(parts) != 3 or parts[1] not in AI_USAGE_DIRS:
            continue
        if not re.search(r"(video|readme)", parts[2], re.I):
            continue
        text = git(repo, "show", f"origin/main:{f}")
        m = re.search(r"https?://(?:www\.)?(?:youtu\.be|youtube\.com|drive\.google\.com)\S+", text)
        if m:
            links[AI_USAGE_DIRS[parts[1]]] = m.group(0).rstrip(").,>")
    return links


def main():
    repo = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("git-commit-log.tex")
    commits, groups, unknown, branches = collect(repo)
    links = video_links(repo)
    head = git(repo, "rev-parse", "--short", "origin/main").strip()
    total_nm = sum(stats(groups[sid])[0] for sid, _, _ in MEMBERS)

    T = [PREAMBLE, r"\begin{document}"]
    # ---- Title block -------------------------------------------------------
    T.append(r"""{\centering
{\sffamily\bfseries\color{NavyPrimary}\large CS252 --- COMPUTATIONAL THINKING\par}
\vspace{0.15cm}
{\sffamily\bfseries\LARGE\color{NavyPrimary} Git Commit Log\par}
\vspace{0.1cm}
{\sffamily\large\color{SlateMuted} Prompt-Guided Navigation in Lecture Videos $\cdot$ Group 05\par}
\vspace{0.2cm}
{\color{BlueAccent}\rule{\textwidth}{1.5pt}}\par}
\vspace{0.3cm}""")
    T.append(r"\begin{ctbox}[NavyPrimary]{Source \& Counting Rules}\small")
    T.append(r"\begin{tabularx}{\linewidth}{@{}l Y@{}}")
    T.append(r"\textbf{Repository:} & \url{https://github.com/callmelucian/cs252-final-project} \\")
    T.append(f"\\textbf{{Snapshot:}} & {datetime.now():%d %B %Y, %H:%M}; \\texttt{{main}} at \\texttt{{{head}}}; "
             f"{len(commits)} commits on {len(branches)} branches \\\\")
    T.append(r"\end{tabularx}")
    T.append(r"\vspace{3pt}\textbf{Counting rules}")
    T.append(r"\begin{itemize}")
    T.append(r"\item Each commit is counted \textbf{once}, even if it is on several branches.")
    T.append(r"\item \textbf{Commits} = non-merge commits. Merge commits are counted in a separate column.")
    T.append(r"\item \textbf{Lines} = lines added / deleted in non-merge commits. Binary and generated files are excluded: "
             r"PDF, Office files, images, video, JSON, CSV, notebooks, model weights.")
    T.append(r"\item \textbf{Branch} = \texttt{main} if the commit is on \texttt{main}; otherwise one feature branch that contains it.")
    T.append(r"\item \textbf{Dates} are commit dates in 2026, local time (GMT+7), shown as day/month.")
    T.append(r"\end{itemize}")
    T.append(f"\\vspace{{3pt}}\\textbf{{Branches scanned ({len(branches)})}}")
    T.append(r"\begin{multicols}{2}\begin{enumerate}")
    T.extend(f"\\item \\texttt{{{tex(b)}}}" for b in branches)
    T.append(r"\end{enumerate}\end{multicols}")
    T.append(r"\end{ctbox}")

    # ---- Section 0 ---------------------------------------------------------
    T.append(r"\clearpage")
    T.append(r"\section*{Section 0 --- Summary}\addcontentsline{toc}{section}{Section 0 --- Summary}")
    T.append(r"\subsection*{0.1 \quad Contribution Overview}")
    T.append(r"\begin{table}[H]\centering\footnotesize")
    T.append(r"\caption{Commits per member on all GitHub branches. Contribution \% is agreed by the team (total 100\,\%); "
             r"the share of commits is shown only as a reference.}")
    T.append(r"\renewcommand{\arraystretch}{1.15}")
    T.append(r"\begin{tabularx}{\textwidth}{@{}l L{2.75cm} Y R{1.05cm} R{1.0cm} R{2.6cm} R{1.3cm} L{1.7cm}@{}}")
    T.append(r"\toprule")
    T.append(r"\textbf{ID} & \textbf{Full name} & \textbf{Git username(s)} & \textbf{Commits} & \textbf{Merges} & "
             r"\textbf{Lines +/--} & \textbf{Share of commits} & \textbf{Contrib. \%} \\")
    T.append(r"\midrule")
    for sid, name, names in MEMBERS:
        n, m, a, d = stats(groups[sid])
        used = [x for x in names if any(c["author"] == x for c in groups[sid])]
        share = f"{100 * n / total_nm:.1f}" if total_nm else "0"
        T.append(f"{sid} & {tex(name)} & {', '.join(f'\\texttt{{{tex(u)}}}' for u in used) or '---'} & {n} & {m} & "
                 f"+{a:,} / --{d:,} & {share}\\,\\% & \\todo{{TBD}} \\\\")
    n, m, a, d = stats(groups["AI"])
    T.append(r"\midrule")
    T.append(f"--- & \\textit{{AI agent (Claude Code)}} & \\texttt{{Claude}} & {n} & {m} & +{a:,} / --{d:,} & --- & "
             r"\todo{assign} \\")
    T.append(r"\bottomrule\end{tabularx}\end{table}")

    T.append(r"\subsection*{0.2 \quad Reasoning}")
    T.append(r"\begin{itemize}")
    T.append(f"\\item \\textbf{{AI-agent commits:}} {stats(groups['AI'])[0]} commits are authored by \\texttt{{Claude}} "
             r"(Claude Code sessions). Git does not record which member ran each session, so they are counted apart. "
             r"\todo{Team: assign them to the member who ran each session.}")
    for sid, name, _ in MEMBERS:
        nm = [c for c in groups[sid] if not c["merge"]]
        pairs = duplicates(groups[sid])
        if pairs:
            T.append(f"\\item \\textbf{{{tex(name)}:}} {len(pairs)} of {len(nm)} commits contain exactly the same change "
                     r"as an earlier commit (same \texttt{git patch-id}: committed again on another branch, e.g.\ after a rebase "
                     r"or cherry-pick). The work is counted twice: "
                     + ", ".join(f"\\texttt{{{b['hash']}}} = \\texttt{{{a['hash']}}}" for a, b in pairs) + ".")
    for sid, name, _ in MEMBERS:
        n, m, a, d = stats(groups[sid])
        if n and a / n > 1000:
            T.append(f"\\item \\textbf{{{tex(name)}:}} few commits ({n}) but large ones (+{a:,} lines, about {a // n:,} "
                     r"per commit): work was committed in large batches.")
    T.append(r"\item \textbf{Non-code work} (surveys, failure-case collection, slide annotation, slide design, QA testing) "
             r"does not appear in commit counts. \todo{Team: add per member.}")
    T.append(r"\item \textbf{Deleted branches:} commits on branches deleted from GitHub and never merged are not counted. "
             r"\todo{Team: list them if any.}")
    T.append(r"\end{itemize}")

    T.append(r"\subsection*{0.3 \quad Roles, Main Tasks \& Demo Videos}")
    T.append(r"\begin{table}[H]\centering\small")
    T.append(r"\caption{Main tasks of each member and the link to their feature demo video.}")
    T.append(r"\renewcommand{\arraystretch}{1.15}")
    T.append(r"\begin{tabularx}{\textwidth}{@{}L{2.8cm} Y L{3.2cm}@{}}")
    T.append(r"\toprule \textbf{Member \& role} & \textbf{Main tasks} & \textbf{Video demo} \\ \midrule")
    for sid, name, _ in MEMBERS:
        link = f"\\url{{{links[sid]}}}" if sid in links else r"\todo{link}"
        T.append(f"\\textbf{{{tex(name)}}}\\newline{{\\footnotesize\\color{{SlateMuted}}{ROLES.get(sid, '')}}} & "
                 f"{md_inline(TASKS.get(sid, '[TBD]'))} & {link} \\\\")
    T.append(r"\bottomrule\end{tabularx}\end{table}")
    if unknown:
        T.append(r"\todo{Unmapped authors: " + tex(", ".join(f"{k} ({v})" for k, v in unknown.items())) + "}")

    # ---- Sections 1..N -----------------------------------------------------
    sections = [(sid, name, names) for sid, name, names in MEMBERS] + [("AI", "AI agent (Claude Code) --- to be assigned", ["Claude"])]
    for i, (sid, name, names) in enumerate(sections, 1):
        lst = sorted(groups[sid], key=lambda c: c["date"])
        n, m, a, d = stats(lst)
        multi = len({c["author"] for c in lst}) > 1
        T.append(r"\clearpage")
        title = name if sid == "AI" else tex(name)
        T.append(f"\\section*{{Section {i} --- {title}}}\\addcontentsline{{toc}}{{section}}{{Section {i}}}")
        T.append(f"{'' if sid == 'AI' else f'Student ID {sid}. '}{n} commits, {m} merge commits, +{a:,} / --{d:,} lines."
                 + (r" The author name is shown after the message because several usernames are used." if multi else ""))
        T.append(r"{\footnotesize\renewcommand{\arraystretch}{1.12}")
        T.append(r"\begin{longtable}{@{}L{1.55cm} L{1.15cm} L{3.4cm} L{7.0cm} R{1.75cm}@{}}")
        hdr = r"\toprule \textbf{Date} & \textbf{Hash} & \textbf{Branch} & \textbf{Message} & \textbf{+/--} \\ \midrule"
        T.append(hdr + r"\endfirsthead")
        T.append(hdr + r"\endhead")
        T.append(r"\bottomrule\endlastfoot")
        for c in lst:
            msg = tex(c["subject"])
            if c["merge"]:
                msg += r" \textcolor{SlateMuted}{\textit{(merge)}}"
            if multi:
                msg += f" \\textcolor{{SlateMuted}}{{({tex(c['author'])})}}"
            day = datetime.strptime(c["date"], "%Y-%m-%d %H:%M").strftime("%d/%m %H:%M")
            T.append(f"{day} & \\texttt{{{c['hash']}}} & \\nolinkurl{{{c['branch']}}} & {msg} & "
                     f"+{c['added']} / --{c['deleted']} \\\\")
        T.append(r"\end{longtable}}")
    T.append(r"\end{document}")

    out.write_text("\n".join(T), encoding="utf-8")
    for _ in range(2):  # longtable needs two passes for column widths
        r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", out.name],
                           cwd=out.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
    pdf = out.with_suffix(".pdf")
    print(f"wrote {out}; xelatex exit {r.returncode}; pdf {'ok' if pdf.exists() else 'missing'}")
    if r.returncode:
        print("\n".join(l for l in r.stdout.splitlines() if l.startswith("!") or "Error" in l)[:2000])
    print("video links found:", {k: v for k, v in links.items()})


if __name__ == "__main__":
    main()
