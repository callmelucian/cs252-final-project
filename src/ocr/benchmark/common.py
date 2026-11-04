"""Shared paths, GT/prediction I/O and text/LaTeX normalization for the OCR quality check."""
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"            # git-ignored: downloaded + degraded images
IMAGE_DIR = DATA_DIR / "images"
GT_DIR = ROOT / "gt"
RESULTS_DIR = ROOT / "results"
MANIFEST = ROOT / "manifest.csv"

MANIFEST_FIELDS = ["id", "gt_id", "image", "variant", "source", "source_path",
                   "lang", "content", "license"]

# Matches $$...$$, \[...\], $...$ and \(...\) (display first so $$ is not read as two $).
_MATH_RE = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\$(.+?)\$|\\\((.+?)\\\)", re.S)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def split_math(markdown):
    """Split Markdown/plain text into (text without math, [latex formulas])."""
    formulas = []

    def grab(m):
        formulas.append(next(g for g in m.groups() if g is not None).strip())
        return " "

    return _MATH_RE.sub(grab, markdown), formulas


def strip_markup(text):
    """Drop HTML tags, Markdown images/links/emphasis/headers and table pipes."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)          # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)        # links
    text = re.sub(r"<[^>]+>", " ", text)                        # html tags
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)   # headers
    text = re.sub(r"[*_`|]+", " ", text)                        # emphasis / code / table pipes
    text = re.sub(r"^\s*[-:]{3,}\s*$", " ", text, flags=re.M)   # table rules
    return text


def norm_text(text):
    """NFKC, lowercase, collapse whitespace. Used for CER and bag-of-words."""
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", text).strip()


def words(text):
    return re.findall(r"\w+", norm_text(text))


_LATEX_DROP = {r"\left", r"\right", r"\mathop", r"\limits", r"\nolimits", r"\displaystyle",
               r"\textstyle", r"\,", r"\;", r"\:", r"\!", r"\quad", r"\qquad", r"\big",
               r"\Big", r"\bigg", r"\Bigg", r"\mathrm", r"\mathit", r"\mathbf", r"\boldsymbol",
               r"\text", r"\operatorname", r"\boxed", r"{", r"}", r"~", "&", r"\\", r"\hline"}
_LATEX_ALIAS = {r"\lbrack": "[", r"\rbrack": "]", r"\lbrace": r"\{", r"\rbrace": r"\}",
                r"\le": r"\leq", r"\ge": r"\geq", r"\ne": r"\neq", r"\to": r"\rightarrow",
                r"\gets": r"\leftarrow", r"\dfrac": r"\frac", r"\tfrac": r"\frac"}
_LATEX_TOKEN = re.compile(r"\\[a-zA-Z]+|\\.|[^\s]")


_TRIVIAL_CMDS = {r"\%", r"\$", r"\copyright", r"\cdot", r"\bullet", r"\circ"}


def is_trivial_formula(latex):
    """OmniDocBench sometimes tags `55%` or `©` as inline math; those are not formulas."""
    t = latex_tokens(latex)
    return len(t) < 3 or not any(x in "=+-^_<>/" or (x.startswith("\\") and x not in _TRIVIAL_CMDS)
                                 for x in t)


def latex_tokens(latex):
    """Tokenize LaTeX and drop purely presentational tokens, so equivalent spellings match."""
    latex = latex.strip().strip("$")
    latex = re.sub(r"\\(begin|end)\{[^}]*\}(\{[lcr|]*\})?", " ", latex)  # environments (aligned, align*, array{cc})
    latex = re.sub(r"\\\\\s*\[[^\]]*\]", " ", latex)                    # line breaks with spacing: \\[2em]
    latex = re.sub(r"\\operatorname\*?\s*\{\s*([a-zA-Z ]+?)\s*\}",       # \operatorname*{l i m} -> \lim
                   lambda m: "\\" + m.group(1).replace(" ", ""), latex)
    toks = []
    for t in _LATEX_TOKEN.findall(latex):
        t = _LATEX_ALIAS.get(t, t)
        if t not in _LATEX_DROP:
            toks.append(t)
    return toks
