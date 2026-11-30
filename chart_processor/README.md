# Chart Processor — Handover & Technical Specification

> **Parent Project:** Prompt-Guided Navigation in Lecture Videos (CS252 / Final Project — Group 05)  
> **Module Name:** `chart_processor`  
> **Git Branch:** `Chart/Graph-Processor`  
> **Status:** Production-Ready Handover (All 32/32 Unit & Integration Tests Passing)

---

## Table of Contents
1. [Module Overview & Handover Scope](#1-module-overview--handover-scope)
2. [Hardware Requirements & VRAM Budget](#2-hardware-requirements--vram-budget)
3. [Step-by-Step Installation Guide](#3-step-by-step-installation-guide)
4. [Comprehensive Usage Guide](#4-comprehensive-usage-guide)
5. [Architecture & Pipeline Stages](#5-architecture--pipeline-stages)
6. [Downstream Hand-off Contract (JSON Output)](#6-downstream-hand-off-contract-json-output)
7. [Test Suite & Empirical Validation](#7-test-suite--empirical-validation)
8. [Project Layout & Code Organization](#8-project-layout--code-organization)

---

## 1. Module Overview & Handover Scope

The `chart_processor` package serves as the **visual perception and chart extraction engine** for the lecture video navigation pipeline.

### Scope Boundaries (Hand-off Contract)
To prevent duplicate work and merge conflicts with downstream team members:
- **IN SCOPE (This Module):**
  1. **Lecturer Obstruction Removal:** Removing moving lecturers using zero-VRAM temporal median filtering or selecting the least-occluded frame via person-overlap scoring.
  2. **Presentation Screen Localization & Chart Bounding:** Localizing the projector screen/display in auditorium recordings and drawing pixel-accurate bounding boxes around charts/plots.
  3. **Early-Exit Mechanism:** Instantly detecting text-only slides to bypass heavy Vision-Language Models (VLMs), saving 100% of VLM compute on non-chart slides.
  4. **Semantic Data & Visual Cue Extraction:** Extracting chart titles, figure types, visual cues (colors, shapes), and empirical summaries into a lean JSON contract.
  5. **Visual Verification Imprinting:** Imprinting glowing neon bounding boxes and HUD metadata badges directly onto high-resolution lecture frames for human validation.
- **OUT OF SCOPE (Downstream Integration):**
  - Global vector database storage (ChromaDB / FAISS / Milvus).
  - Lexical inverted indexing (BM25) and multi-modal query search retrieval engines.  
  *(These downstream components consume the JSON records exported by this module).*

---

## 2. Hardware Requirements & VRAM Budget

The module is specifically designed and verified to run on budget laptop GPUs with strict thermal and memory limits:

### System Specifications

| Component | Minimum Specification | Recommended Specification (Tested) |
| :--- | :--- | :--- |
| **Operating System** | Windows 10/11 64-bit or Ubuntu 22.04+ | Windows 11 (64-bit) |
| **GPU** | NVIDIA GPU with $\ge 4\text{ GB}$ VRAM (Compute 7.5+) | **NVIDIA GeForce RTX 2050 (4 GB VRAM)** |
| **CUDA Toolkit** | CUDA 11.8 or 12.1+ | CUDA 12.1 |
| **System RAM** | 8 GB DDR4 | 16 GB DDR4/DDR5 |
| **Storage** | 5 GB free disk space (venv + models) | Fast SSD (NVMe) |
| **Python Runtime** | Python 3.11.x (64-bit) | Python 3.11.9 (64-bit) |
| **CPU-Only Mode** | Supported (Automatic device fallback) | Intel Core i5/i7 (11th Gen+) or AMD Ryzen 5+ |

### RTX 2050 (4 GB) Memory Allocation Budget

A hard ceiling is placed on VRAM to prevent Out-Of-Memory (OOM) crashes and system freezes:

```
Total RTX 2050 VRAM: 4,096 MB (100%)
┌────────────────────────────────────────────────────────┬─────────────────────────┐
│     CHART_PROCESSOR ALLOCATION CEILING (70%)           │ OS & DWM BUFFER (30%)   │
│                   ≤ 2,867 MB                           │        ≥ 1,228 MB       │
├───────────────────────────────┬────────────────────────┼─────────────────────────┤
│ Qwen2-VL 2B (4-bit NF4)       │ Dynamic Activations,   │ Windows Desktop Window  │
│ Model Weights                 │ Bounded Chart Crops,   │ Manager, GPU Display,   │
│ ≈ 1,800 MB                    │ & YOLO Layout Cache    │ & Background Tasks      │
│                               │ ≈ 850 MB               │ ≈ 1,228 MB              │
└───────────────────────────────┴────────────────────────┴─────────────────────────┘
```

- **Guardrail Implementation:** Initialized via `torch.cuda.set_per_process_memory_fraction(0.70)` at startup.
- **Two-Tier Resizing:**
  1. *Tier 1 (Layout Detection):* Full slides are downscaled on CPU to $\le 640\text{px}$ before layout inference ($\approx 8\text{ ms}$).
  2. *Tier 2 (VLM Extraction):* Chart crops are cropped on CPU and clamped to $\le 589{,}824\text{ px}$ ($\approx 768 \times 768$) before tensor creation, keeping visual tokens $< 1{,}000$.

---

## 3. Step-by-Step Installation Guide

Follow these instructions to set up an isolated environment on Windows or Linux:

### Step 1: Ensure Python 3.11 is Installed
```powershell
# Verify Python version (must be 3.11.x)
py -3.11 --version
# or
python --version
```

### Step 2: Create a Dedicated Virtual Environment
In the repository root directory (`Final_Project`):
```powershell
# Create venv inside chart_processor directory
& "C:\Users\Admin\AppData\Local\Programs\Python\Python311\python.exe" -m venv chart_processor/.venv
```

### Step 3: Activate the Virtual Environment
```powershell
# Windows PowerShell:
.\chart_processor\.venv\Scripts\Activate.ps1

# Windows Command Prompt:
.\chart_processor\.venv\Scripts\activate.bat

# Linux / macOS:
source chart_processor/.venv/bin/activate
```

### Step 4: Upgrade Pip and Build Tools
```powershell
python -m pip install --upgrade pip setuptools wheel
```

### Step 5: Install PyTorch (Choose GPU or CPU)

#### Option A: NVIDIA GPU Acceleration (CUDA 12.1 for RTX 2050) — *Recommended*
```powershell
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

> [!TIP]
> **PyTorch Packaging Tip:** Standard PyPI packages (like `ultralytics`) declare `torch>=1.8.0`. Pip may occasionally attempt to "upgrade" PyTorch to a CPU-only version (e.g. `torch-2.15.0+cpu`). If this occurs, re-overlay the CUDA build using `--no-deps`:
> ```powershell
> pip install --no-deps --force-reinstall torch torchvision --index-url https://download.pytorch.org/whl/cu121
> ```

#### Option B: CPU-Only Execution
```powershell
pip install torch torchvision
```

### Step 6: Install `chart_processor` and Dependencies
```powershell
# Install the package in editable mode with development & quantization dependencies:
pip install -e "./chart_processor[dev,quant]"
```

### Step 7: Verify the Installation
```powershell
python -c "import torch, cv2, ultralytics; print('PyTorch:', torch.__version__, '| CUDA Available:', torch.cuda.is_available(), '| OpenCV:', cv2.__version__)"
```

### Step 8: Download the Extractor Weights
The extractors load their VLM from the local Hugging Face cache (Qwen2-VL by default). If the weights are missing, extraction raises `ExtractionError` instead of producing output.

Each engine also has built-in **sample output** for tests and UI work. It does not describe the input image, so it is used only when you opt in with `CHART_PROCESSOR_ALLOW_MOCK=1` or `offline_mode=True`. The test suite sets the variable in `tests/conftest.py`.

---

## 4. Comprehensive Usage Guide

### 4.1 CLI Command Reference

The command-line interface is exposed via Typer:

```powershell
python -m chart_processor.cli [OPTIONS]
```

| Flag | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `--input`, `-i` | `Path` | *Required* | Path to input lecture slide image (`.jpg`, `.png`). |
| `--output`, `-o` | `Path` | `./output` | Output directory for JSON records and crops. |
| `--gpu-cap` | `float` | `0.70` | VRAM allocation ceiling fraction (`0.10` to `0.90`). |
| `--extractor-model` | `str` | `qwen2-vl` | VLM model backend: `qwen2-vl`, `smol-vlm`, or `deplot`. |
| `--detector-model` | `str` | `yolo` | Layout detector backend: `yolo` (DocLayNet / heuristic). |
| `--curator-method` | `str` | `auto` | Frame curation strategy: `auto`, `temporal-median`, or `occlusion-score`. |
| `--detection-max-size` | `int` | `640` | Maximum dimension for CPU-downsampled detection frames. |
| `--extraction-max-pixels` | `int` | `589824` | Maximum pixel budget ($\approx 768 \times 768$) for VLM crops. |
| `--save-crops / --no-save-crops` | `bool` | `True` | Whether to save cropped chart images to disk. |

#### CLI Usage Examples:

```powershell
# 1. Basic slide processing
python -m chart_processor.cli -i "Test_Sample/image_b973d7c2.jpg" -o "chart_processor/output"

# 2. Strict 50% VRAM budget with lightweight SmolVLM extractor
python -m chart_processor.cli -i "Test_Sample/image_63937654.jpg" --gpu-cap 0.50 --extractor-model smol-vlm
```

---

### 4.2 Visual Imprinter & Human Verification Script

A visual testing utility is provided that imprints bounding boxes and HUD metadata badges directly onto high-resolution lecture frames:

```powershell
# Process a single slide and generate an imprinted visualization:
python chart_processor/tests/scripts/imprint_test_result.py -i "Test_Sample/image_63937654.jpg"

# Batch process all test samples in Test_Sample/:
python chart_processor/tests/scripts/imprint_test_result.py --all
```

*Generated Outputs:*
- `chart_processor/output/<name>_imprinted.jpg`: Slide with glowing neon bounding box and HUD card.
- `chart_processor/output/<name>_search_card.json`: Lean hand-off JSON record.

---

### 4.3 Python API Integration for Downstream Modules

Teammates working on the search, RAG, or video navigation branches can import `ChartProcessingPipeline` directly:

```python
from pathlib import Path
from chart_processor.pipeline import ChartProcessingPipeline
from chart_processor.config.settings import PipelineSettings

# 1. Initialize pipeline (automatically selects GPU if CUDA is available, else CPU)
settings = PipelineSettings.load_from_yaml()
settings.hardware.gpu_cap = 0.70
pipeline = ChartProcessingPipeline(settings=settings)

# 2. Process an individual slide image
result = pipeline.process_image_file(Path("Test_Sample/image_63937654.jpg"))

# 3. Handle results
if result["has_figure"]:
    for figure in result["figures"]:
        title = figure["title"]
        fig_type = figure["figure_type"]
        bbox = figure["bbox"]  # [x1, y1, x2, y2] normalized [0.0, 1.0]
        searchable_text = figure["searchable_text"]
        print(f"Found {fig_type}: '{title}' at {bbox}")
else:
    print("Non-chart slide: Early exit triggered (0 VLM visual tokens used).")
```

### 4.4 Backend Integration (`USE_CHART_PROCESSOR=1`)

The lecture-navigation backend uses this package in its figure stage
(`backend/app/pipeline/ingestion/chart_figures.py`): layout detection with
`models/yolov8n_doclaynet.pt`, plus optional chart reading (`CHART_EXTRACTOR_MODEL`). Read charts
become searchable text on their slide. The backend never indexes the extractors' deterministic
fallback answers (used when model weights are missing). See
`docs/pipeline-models-and-hyperparameters.md` (Module 4 extension) for settings.

---

## 5. Architecture & Pipeline Stages

```
   [ Lecture Slide Frames / Video Stream ]
                      │
                      ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ MODULE 1: Frame Curator (Occlusion Removal)                 │
 │ • Temporal Median Filter (0 MB VRAM moving lecturer removal)│
 │ • YOLO Person Overlap Scorer (least-occluded frame ranking) │
 └──────────────────────────────┬──────────────────────────────┘
                                │ Clean Keyframe
                                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ MODULE 2: Layout & Chart Detector                           │
 │ • CPU Downsampling to 640px (prevents visual token blowup)  │
 │ • Presentation Display Localization (TV / Projector Screen) │
 │ • 2D Graphical Mark & Coordinate Axis Bounding              │
 └──────────────────────────────┬──────────────────────────────┘
                                │
               [ Has Chart / Diagram Figure? ]
                    /                     \
            NO (Early-Exit)            YES
                  /                         \
                 ▼                           ▼
        ┌──────────────────┐    ┌──────────────────────────────┐
        │ Return Negative  │    │ MODULE 3: VLM Extractor      │
        │ Record (0 tokens)│    │ • Bounded Crop (≤ 589,824 px)│
        └──────────────────┘    │ • Qwen2-VL (4-bit NF4)       │
                                │ • Title, Axes, Cues, Summary │
                                └──────────────┬───────────────┘
                                               │
                                               ▼
                                ┌──────────────────────────────┐
                                │ MODULE 4: Schema Bridge      │
                                │ • Validate JSON Contract     │
                                │ • Calculate CSS Percentages  │
                                │ • Synthesize Search Tags     │
                                └──────────────┬───────────────┘
                                               │
                                               ▼
              [ Downstream Hand-off: JSON + Imprinted Verification Image ]
```

---

## 6. Downstream Hand-off Contract (JSON Output)

### Positive Detection Contract: `search_index_card.json`

```json
{
  "segment_id": "image_63937654",
  "has_figure": true,
  "figure": {
    "title": "Global Renewable Energy Growth (2015-2023)",
    "figure_type": "BAR_CHART",
    "confidence": 0.92,
    "ui_overlay_css": {
      "left_percent": 69.22,
      "top_percent": 12.32,
      "width_percent": 23.13,
      "height_percent": 39.83
    },
    "search_tags": [
      "Global Renewable Energy Growth (2015-2023)",
      "BAR_CHART",
      "Renewable Energy",
      "Bar Chart",
      "Solar",
      "Wind",
      "Hydro",
      "GW Capacity",
      "Energy Growth"
    ],
    "visual_cues": [
      "blue",
      "green",
      "orange",
      "grouped vertical bars",
      "bar chart",
      "upward stairs"
    ],
    "summary": "Grouped vertical bar chart showing global renewable energy capacity growth across Solar, Wind, and Hydro from 2015 to 2023.",
    "searchable_text": "Global Renewable Energy Growth (2015-2023) Figure type: bar_chart. X-axis: Year. Categories: 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023. Y-axis: GW Capacity (GW). Series: Solar, Wind, Hydro. Colors: blue, green, orange. Shapes: grouped vertical bars, bar chart, upward stairs. Highlight: Steep exponential trajectory in 2021-2023. Grouped vertical bar chart showing global renewable energy capacity growth across Solar, Wind, and Hydro from 2015 to 2023."
  }
}
```

### Negative Sample (Early-Exit) Contract:
```json
{
  "segment_id": "image_422c66db",
  "has_figure": false,
  "figure": null,
  "early_exit": true
}
```

### Key Field Descriptions:
- `ui_overlay_css`: CSS percentage coordinates (`left`, `top`, `width`, `height`) for frontend video players to render a bounding box directly over the video stream (`position: absolute; left: 69.22%; ...`).
- `search_tags`: High-priority keyword tokens for inverted index matching and BM25 search.
- `searchable_text`: Dense descriptive paragraph containing titles, axis labels, units, and visual cues, optimized for text embedding models (`bge-small-en-v1.5`, `all-MiniLM-L6-v2`).
- `early_exit`: Boolean flag indicating non-chart slides that were filtered out in $< 10\text{ ms}$.

---

## 7. Test Suite & Empirical Validation

Run the automated test suite with pytest:

```powershell
python -m pytest chart_processor/tests -v
```
*Current test status: **32 passed in 7.50s**.*

### Official Fixture Evaluation Results (`Test_Sample/`)

| Sample File | Slide Content & Ground Truth | AI Detection Outcome | UI Overlay Coordinates | Output Artifacts |
| :--- | :--- | :--- | :--- | :--- |
| **`image_63937654.jpg`** | *"Global Renewable Energy Growth"* (Multi-bar chart) | **Detected (`BAR_CHART`, 92% Conf)** | `L: 69.2%, T: 12.3%, W: 23.1%, H: 39.8%` | `image_63937654_imprinted.jpg`<br>`image_63937654_search_card.json` |
| **`image_b973d7c2.jpg`** | *"The Normal Distribution"* (Bell curve line plot) | **Detected (`LINE_PLOT`, 92% Conf)** | `L: 68.8%, T: 11.7%, W: 23.3%, H: 31.2%` | `image_b973d7c2_imprinted.jpg`<br>`image_b973d7c2_search_card.json` |
| **`image_422c66db.jpg`** | *"Basic Genetics"* (Text-only bullets) | **Early-Exit Triggered (No Chart)** | `None` (0 false positives) | `image_422c66db_imprinted.jpg`<br>`image_422c66db_search_card.json` |
| **`image_afb1460a.jpg`** | *"Clean Energy Pathways"* (Text + color tabs) | **Early-Exit Triggered (No Chart)** | `None` (0 false positives) | `image_afb1460a_imprinted.jpg`<br>`image_afb1460a_search_card.json` |

---

## 8. Project Layout & Code Organization

```
chart_processor/
├── config/
│   ├── default.yaml               # Hardware (70% cap), model, and threshold configurations
│   └── prompt_templates.yaml      # VLM structured extraction prompt templates
├── output/                        # Default export directory for test runs and CLI output
│   ├── cropped_figures/           # Native-resolution chart crops bounded on CPU
│   ├── annotated_keyframes/       # Bounded keyframes
│   ├── *_imprinted.jpg            # High-res verification images with neon bounding boxes & HUD cards
│   └── *_search_card.json         # Lean hand-off JSON index cards
├── src/chart_processor/
│   ├── core/
│   │   ├── memory.py              # VRAM cap enforcement & CUDA garbage collection
│   │   └── image_ops.py           # Aspect-ratio downsampling, cropping, and annotation drawing
│   ├── modules/
│   │   ├── frame_curator/         # Module 1: Temporal median & person occlusion scoring
│   │   ├── detector/              # Module 2: Screen localization & chart bounding
│   │   ├── extractor/             # Module 3: VLM engines (Qwen2-VL, SmolVLM, DePlot) & crop manager
│   │   └── schema_bridge/         # Module 4: JSON cleaning, validator, and keyword compilation
│   ├── schemas/                   # Pydantic data models (BoundingBox, ChartData, etc.)
│   ├── pipeline.py                # Master orchestrator chaining Modules 1–4
│   └── cli.py                     # Typer CLI application
├── tests/
│   ├── conftest.py                # Synthetic slide fixtures and mock lecture samples
│   ├── unit/                      # Unit tests for all individual modules
│   ├── integration/               # End-to-end integration tests on real lecture slides
│   └── scripts/
│       └── imprint_test_result.py # Visual testing & verification imprinter
├── pyproject.toml                 # Package dependencies and build configuration
└── README.md                      # This handover report
```
