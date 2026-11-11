"""Generate kaggle_gpu.ipynb from the cell sources below (keeps the notebook diff-able and
lets us syntax-check every cell locally before it ever reaches Kaggle).

Usage: python scripts/build_notebook.py        -> writes kaggle_gpu.ipynb, compiles every code cell
"""
import json
from pathlib import Path

INTRO = """# OCR offline track: Kaggle bake-off (2x T4)
Runs **PaddleOCR-VL-1.6 (F1)** and **SenOCR-Vi (F5)** with plain PyTorch + transformers. No Paddle on Kaggle:
page layout is precomputed locally (`layout/`, committed in the repo).

**How to run (do not use an interactive session for the full run):**
1. Settings: **Accelerator → GPU T4 x2**, **Internet → On**, add the dataset **ocr-benchmark-images**, add the secret **GITHUB_TOKEN**.
2. Click **Save Version → Save & Run All (Commit)**. It runs headless; you can close the browser.
3. When it finishes, open the version → **Output** → download `gpu_results.zip`, unzip it into `src/ocr/benchmark/`, run `evaluate.py`.

Safety limits: a smoke test fails the run within ~5 min if anything is wrong; each `generate()` call is capped in tokens and seconds;
a watchdog restarts a GPU job that stops making progress; a global deadline stops new work in time to save outputs; results are zipped even after an error."""

CONFIG = """# ---- Settings ----
REPO = 'callmelucian/cs252-final-project'   # private: needs Kaggle secret GITHUB_TOKEN
BRANCH = 'ocr-dev'
TRANSFORMERS = 'transformers>=5.0.0,<6'
# One job queue per GPU; each job is (model, mode). Modes: 'layout' (official-style, crops) or 'page'.
QUEUES = {0: [('f1', 'layout'), ('f1', 'page')],
          1: [('f5', 'layout'), ('f5', 'page')]}
DEADLINE_MIN = 9 * 60     # stop starting new images after this (Kaggle hard limit is 12 h)
STALL_MIN = 15            # restart a job whose log has not changed for this long
MAX_RESTARTS = 2
# -------------------
import os, sys, time, json, glob, shutil, subprocess, traceback
T_START = time.time()
# Local dry run (scripts/test_notebook.py sets these): tiny models on CPU, no Kaggle services.
TEST = bool(os.environ.get('OCR_NB_TEST'))
WORK = os.environ.get('OCR_NB_WORK', '/kaggle/working')
MODEL_PATHS = json.loads(os.environ.get('OCR_NB_MODELS', '{}'))   # e.g. {"f1": "/tmp/tiny_f1"}
DEVICE = 'cpu' if TEST else 'cuda:0'
LIMIT = ['--limit', '3'] if TEST else []
POLL_S = 3 if TEST else 30
RESULTS_ZIP = f'{WORK}/gpu_results'

def run(args, **kw):
    print('$', ' '.join(args), flush=True)
    subprocess.run(args, check=True, **kw)

def finish():
    \"\"\"Score and zip whatever finished. Called from the main cell's finally block.\"\"\"
    try:
        run([sys.executable, 'evaluate.py'])
    except Exception:
        traceback.print_exc()
    for log in glob.glob(f'{WORK}/gpu*.log'):
        shutil.copy(log, 'results/')
    shutil.make_archive(RESULTS_ZIP, 'zip', BENCH, 'results')
    print('Saved gpu_results.zip: download it from the Output tab, unzip into src/ocr/benchmark/.')

if not TEST:
    run(['nvidia-smi', '--query-gpu=index,name,memory.total', '--format=csv'])
print('python', sys.version, '| test mode' if TEST else '')"""

SETUP = """# Code: clone the repo branch. Images: from the attached Kaggle dataset.
shutil.rmtree(f'{WORK}/repo', ignore_errors=True)
BENCH = f'{WORK}/repo/src/ocr/benchmark'
if TEST:   # copy the local working tree instead of cloning
    src = os.environ['OCR_NB_SRC']
    shutil.copytree(src, BENCH, ignore=shutil.ignore_patterns('.venv', 'results', '__pycache__'))
    INPUT_GLOB = f'{BENCH}/data/images/odb_formula_001.png'
else:
    try:
        from kaggle_secrets import UserSecretsClient
        token = UserSecretsClient().get_secret('GITHUB_TOKEN')
    except Exception as e:
        token = None
        print('WARNING: no GITHUB_TOKEN secret:', e)
    auth = f'x-access-token:{token}@' if token else ''
    subprocess.run(['git', 'clone', '-q', '-b', BRANCH, '--depth', '1', f'https://{auth}github.com/{REPO}.git', f'{WORK}/repo'], check=True)
    INPUT_GLOB = '/kaggle/input/**/odb_formula_001.png'
os.chdir(BENCH)
if not TEST:
    print(subprocess.run(['git', 'log', '--oneline', '-1'], capture_output=True, text=True).stdout)

found = sorted(glob.glob(INPUT_GLOB, recursive=True))
assert found, 'Dataset not attached: add "ocr-benchmark-images" (Add Input)'
os.makedirs('data', exist_ok=True)
os.makedirs('results', exist_ok=True)
if not os.path.exists('data/images'):
    os.symlink(os.path.dirname(found[0]), 'data/images')
import csv
rows = list(csv.DictReader(open('manifest.csv', encoding='utf-8')))
missing_img = [r['image'] for r in rows if not os.path.exists(f"data/{r['image']}")]
missing_lay = [r['id'] for r in rows if not os.path.exists(f"layout/{r['id']}.json")]
print(f'manifest: {len(rows)} images | missing images: {len(missing_img)} | missing layout: {len(missing_lay)}')
assert not missing_img and not missing_lay, f'missing: {missing_img[:3]} {missing_lay[:3]}'

if not TEST:
    run([sys.executable, '-m', 'pip', 'install', '-q', '-U', TRANSFORMERS, 'rapidfuzz', 'psutil'])
check = 'import torch, transformers; print("torch", torch.__version__, "cuda", torch.version.cuda, "| transformers", transformers.__version__, "| gpus", torch.cuda.device_count())'
run([sys.executable, '-c', check])"""

SMOKE = """# Smoke test (~5 min): 2 images, F1 layout mode on GPU 0, three settings:
#   fp32 + batch 1 (reference), fp16 + batch 1, fp16 + batch 8.
# float16 is used only if it matches float32 (T4 has no bfloat16; float16 can overflow), and
# batching only if it matches unbatched output (left-padding bugs show up here).
from rapidfuzz import fuzz
def smoke(dtype, batch):
    out = f'{WORK}/smoke_{dtype}_b{batch}'
    shutil.rmtree(out, ignore_errors=True)
    run([sys.executable, 'runners/run_vl.py', '--model', MODEL_PATHS.get('f1', 'f1'), '--mode', 'layout', '--device', DEVICE,
         '--dtype', dtype, '--batch', str(batch), '--limit', '2', '--out', out, '--max-time', '90'], timeout=900)
    preds = [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(f'{out}/preds/*.json'))]
    assert len(preds) == 2 and not any(p.get('error') for p in preds), f'smoke {dtype}/b{batch} failed: {preds}'
    return preds
def similar(a, b):
    return min(fuzz.ratio(x['raw'], y['raw']) for x, y in zip(a, b))
ref, h1, h8 = smoke('float32', 1), smoke('float16', 1), smoke('float16', 8)
DTYPE = 'float16' if similar(h1, ref) >= 90 else 'float32'
BATCH = 8 if similar(h8, h1) >= 90 else 1
print(f'fp16~fp32: {similar(h1, ref):.0f} -> {DTYPE} | batch8~batch1: {similar(h8, h1):.0f} -> batch {BATCH}')
print('sec/img fp32 b1:', [p['seconds'] for p in ref], '| fp16 b1:', [p['seconds'] for p in h1], '| fp16 b8:', [p['seconds'] for p in h8])
print(ref[0]['raw'][:600])"""

MAIN = """# Full run: one process per GPU working through its queue, with a stall watchdog.
def job_args(model, mode, gpu):
    return [sys.executable, 'runners/run_vl.py', '--model', MODEL_PATHS.get(model, model), '--mode', mode,
            '--system', f'{model}_{mode}', '--device', DEVICE, '--dtype', DTYPE, '--batch', str(BATCH),
            '--deadline-min', str(DEADLINE_MIN - (time.time() - T_START) / 60), *LIMIT]

class Worker:
    def __init__(self, gpu, queue):
        self.gpu, self.queue, self.proc, self.job, self.restarts, self.log = gpu, list(queue), None, None, 0, None
    def start_next(self):
        if not self.queue:
            return False
        self.job = self.queue.pop(0)
        self.restarts = 0
        self._launch()
        return True
    def _launch(self):
        model, mode = self.job
        self.log = f'{WORK}/gpu{self.gpu}_{model}_{mode}.log'
        env = {**os.environ, 'CUDA_VISIBLE_DEVICES': str(self.gpu), 'PYTHONUNBUFFERED': '1'}
        self.proc = subprocess.Popen(job_args(model, mode, self.gpu), stdout=open(self.log, 'a'),
                                     stderr=subprocess.STDOUT, env=env)
        self.last_size, self.last_change = 0, time.time()
        print(f'GPU {self.gpu}: started {model}/{mode} (restart {self.restarts})', flush=True)
    def poll(self):
        if self.proc is None:
            return self.start_next()
        size = os.path.getsize(self.log)
        if size != self.last_size:
            self.last_size, self.last_change = size, time.time()
        code = self.proc.poll()
        if code is None and time.time() - self.last_change > STALL_MIN * 60:
            print(f'GPU {self.gpu}: {self.job} stalled for {STALL_MIN} min, killing', flush=True)
            self.proc.kill(); self.proc.wait(); code = -9
        if code is None:
            return True
        if code != 0 and self.restarts < MAX_RESTARTS and (time.time() - T_START) / 60 < DEADLINE_MIN:
            self.restarts += 1
            print(f'GPU {self.gpu}: {self.job} exited {code}, resuming', flush=True)
            self._launch()          # run_vl.py skips images that are already done
            return True
        print(f'GPU {self.gpu}: {self.job} finished with exit code {code}', flush=True)
        return self.start_next()

workers = [Worker(g, q) for g, q in QUEUES.items()]
try:
    alive = [w.poll() for w in workers]
    while any(alive):
        time.sleep(POLL_S)
        alive = [w.poll() for w in workers]
        done = {p.split(os.sep)[-2]: len(glob.glob(f'{p}/*.json')) for p in sorted(glob.glob(os.path.join('results', '*', 'preds')))}
        print(f'[{(time.time() - T_START) / 60:.0f} min] progress {done}', flush=True)
finally:
    for w in workers:
        if w.proc and w.proc.poll() is None:
            w.proc.kill()
    for log in sorted(glob.glob(f'{WORK}/gpu*.log')):
        print(f'---- {log} (tail)'); print(open(log).read()[-2000:])
    finish()   # score + zip even if this cell failed"""

FINISH = """# Done. The previous cell already scored and zipped the results (finish() in its finally block).
print(open('results/report.md').read() if os.path.exists('results/report.md') else 'no report')"""


def cell(kind, src):
    c = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True)}
    if kind == "code":
        c.update(execution_count=None, outputs=[])
    return c


def main():
    code = [CONFIG, SETUP, SMOKE, MAIN, FINISH]
    for i, src in enumerate(code):
        compile(src, f"<cell {i + 1}>", "exec")   # catch syntax errors here, not on Kaggle
    nb = {"cells": [cell("markdown", INTRO)] + [cell("code", s) for s in code],
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}},
          "nbformat": 4, "nbformat_minor": 5}
    out = Path(__file__).resolve().parent.parent / "kaggle_gpu.ipynb"
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(code)} code cells, all compile)")


if __name__ == "__main__":
    main()
