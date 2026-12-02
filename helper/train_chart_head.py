"""Extract clean TinyCLIP embeddings from curated labels and train a binary chart head.

Reads positive frame names from `output/<video>/...` and negative frame names from
`helper/output/<video>/two-stage/{yes,no}/`, pulls the unannotated raw frames directly
from the source .mp4 videos, runs Stage 1 + TinyCLIP on GPU (if available), runs
Leave-One-Video-Out evaluation, and saves `chart_processor/models/tinyclip_chart_head.pt`.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Set, Tuple

import cv2
import torch
import torch.nn as nn
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "chart_processor" / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from chart_processor.modules.detector.preprocessor import preprocess_for_detection
from chart_processor.modules.detector.two_stage import TwoStageChartDetector

VIDEOS = [
    ("Why Nobody Teaches Matrices Like This", r"C:\Users\Admin\Downloads\Why Nobody Teaches Matrices Like This.mp4"),
    ("Is 11122233444 a perfect square- Jane Street's Number Cross 4", r"C:\Users\Admin\Downloads\Is 11122233444 a perfect square- Jane Street's Number Cross 4.mp4"),
    ("The last IMO problem AI could not solve", r"C:\Users\Admin\Downloads\The last IMO problem AI could not solve.mp4"),
    ("What Does the Riemann Hypothesis ACTUALLY Mean-", r"C:\Users\Admin\Downloads\What Does the Riemann Hypothesis ACTUALLY Mean-.mp4"),
    ("-No-one was close to solving The Riemann Hypothesis- - Numberphile (1)", r"C:\Users\Admin\Downloads\-No-one was close to solving The Riemann Hypothesis- - Numberphile (1).mp4"),
]


def _frame_num_from_name(name: str) -> int | None:
    m = re.search(r"frame_(\d+)\.jpg$", name)
    return int(m.group(1)) if m else None


def _collect_labels(stem: str) -> Tuple[Set[int], Set[int]]:
    pos_dir_ts = REPO_ROOT / "output" / stem / "two-stage" / "yes"
    pos_dir_root = REPO_ROOT / "output" / stem / "yes"
    pos_dir = pos_dir_ts if pos_dir_ts.exists() else pos_dir_root

    pos_frames: Set[int] = set()
    if pos_dir.exists():
        for p in pos_dir.glob("frame_*.jpg"):
            fn = _frame_num_from_name(p.name)
            if fn is not None:
                pos_frames.add(fn)

    all_sampled: Set[int] = set()
    helper_ts = REPO_ROOT / "helper" / "output" / stem / "two-stage"
    for sub in ("yes", "no"):
        d = helper_ts / sub
        if d.exists():
            for p in d.glob("frame_*.jpg"):
                fn = _frame_num_from_name(p.name)
                if fn is not None:
                    all_sampled.add(fn)

    neg_frames = all_sampled - pos_frames
    return pos_frames, neg_frames


def extract_dataset(cache_path: Path) -> Dict[str, object]:
    if cache_path.exists():
        print(f"Loading cached embeddings from {cache_path}")
        return torch.load(cache_path, map_location="cpu", weights_only=False)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Extracting clean embeddings on device={device}...")
    det = TwoStageChartDetector(device=device)
    det._load_model()

    embeds_list: List[torch.Tensor] = []
    labels_list: List[int] = []
    video_ids_list: List[str] = []

    t0 = time.perf_counter()
    for stem, vpath_str in VIDEOS:
        vpath = Path(vpath_str)
        pos_set, neg_set = _collect_labels(stem)
        target_frames = sorted(pos_set | neg_set)
        if not vpath.exists() or not target_frames:
            print(f"SKIP {stem}: exists={vpath.exists()}, targets={len(target_frames)}")
            continue

        target_set = set(target_frames)
        max_frame = target_frames[-1]

        cap = cv2.VideoCapture(str(vpath))
        frame_idx_1 = 1
        v_pos, v_neg = 0, 0

        while frame_idx_1 <= max_frame:
            if frame_idx_1 in target_set:
                ret, bgr = cap.read()
                if not ret:
                    break
                is_pos = frame_idx_1 in pos_set
                scaled, _ = preprocess_for_detection(bgr, max_size=det.max_detection_size)
                cands = det._propose_candidates(scaled)
                if cands:
                    h, w = bgr.shape[:2]
                    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    crops: List[Image.Image] = []
                    for box, _ in cands:
                        x1, y1 = max(0, int(box[0] * w)), max(0, int(box[1] * h))
                        x2, y2 = min(w, int(box[2] * w)), min(h, int(box[3] * h))
                        if x2 - x1 >= 24 and y2 - y1 >= 24:
                            crops.append(Image.fromarray(rgb[y1:y2, x1:x2]))
                    if crops:
                        ii = det._clip_proc(images=crops, return_tensors="pt")
                        if det.device == "cuda":
                            ii = {k: v.to("cuda") for k, v in ii.items()}
                        with torch.inference_mode():
                            vo = det._clip_model.vision_model(pixel_values=ii["pixel_values"])
                            ie = det._clip_model.visual_projection(vo.pooler_output)
                            ie = ie / ie.norm(dim=-1, keepdim=True)
                            if is_pos:
                                # Pick the crop with highest zero-shot chart probability
                                logits = (ie @ det._text_embeds.T) * det._clip_model.logit_scale.exp()
                                probs = logits.softmax(dim=-1)[:, 0]
                                best_i = int(torch.argmax(probs).item())
                                embeds_list.append(ie[best_i].cpu())
                                labels_list.append(1)
                                video_ids_list.append(stem)
                                v_pos += 1
                            else:
                                for row in ie.cpu():
                                    embeds_list.append(row)
                                    labels_list.append(0)
                                    video_ids_list.append(stem)
                                    v_neg += 1
            else:
                if not cap.grab():
                    break
            frame_idx_1 += 1

        cap.release()
        print(f"  {stem}: extracted pos={v_pos}, neg={v_neg}")

    data = {
        "embeddings": torch.stack(embeds_list, dim=0),
        "labels": torch.tensor(labels_list, dtype=torch.float32),
        "video_ids": video_ids_list,
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(data, cache_path)
    print(f"Saved {len(labels_list)} embeddings in {time.perf_counter() - t0:.1f}s -> {cache_path}")
    return data


def train_linear_head(
    X_train: torch.Tensor,
    y_train: torch.Tensor,
    device: str,
    epochs: int = 400,
    lr: float = 0.05,
    weight_decay: float = 1e-3,
) -> nn.Linear:
    head = nn.Linear(X_train.shape[1], 1).to(device)
    X_dev = X_train.to(device)
    y_dev = y_train.to(device).unsqueeze(1)

    n_pos = max(1.0, float((y_train == 1).sum().item()))
    n_neg = max(1.0, float((y_train == 0).sum().item()))
    pos_weight = torch.tensor([n_neg / n_pos], device=device)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    opt = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=weight_decay)

    head.train()
    for _ in range(epochs):
        opt.zero_grad()
        loss = criterion(head(X_dev), y_dev)
        loss.backward()
        opt.step()

    head.eval()
    return head


def evaluate_lovo(data: Dict[str, object], device: str):
    X: torch.Tensor = data["embeddings"]
    y: torch.Tensor = data["labels"]
    vids: List[str] = data["video_ids"]
    unique_vids = [s for s, _ in VIDEOS]

    print("\n=== Leave-One-Video-Out Cross-Validation ===")
    for held_out in unique_vids:
        train_mask = torch.tensor([v != held_out for v in vids], dtype=torch.bool)
        val_mask = ~train_mask
        if int(val_mask.sum()) == 0:
            continue

        head = train_linear_head(X[train_mask], y[train_mask], device=device)
        with torch.inference_mode():
            probs = torch.sigmoid(head(X[val_mask].to(device)).squeeze(1)).cpu()
        preds = (probs >= 0.50).float()
        y_val = y[val_mask]

        tp = int(((preds == 1) & (y_val == 1)).sum().item())
        fp = int(((preds == 1) & (y_val == 0)).sum().item())
        fn = int(((preds == 0) & (y_val == 1)).sum().item())
        tn = int(((preds == 0) & (y_val == 0)).sum().item())
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        print(f"  {held_out[:38]:38s} | TP={tp:3d} FP={fp:3d} FN={fn:3d} TN={tn:4d} | P={prec:.3f} R={rec:.3f}")


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    cache_path = REPO_ROOT / "helper" / "output" / "chart_head_embeddings.pt"
    data = extract_dataset(cache_path)

    evaluate_lovo(data, device=device)

    t0 = time.perf_counter()
    final_head = train_linear_head(data["embeddings"], data["labels"], device=device)
    print(f"\nTrained final linear head on all {len(data['labels'])} samples in {(time.perf_counter() - t0)*1000:.1f} ms on {device}")

    out_weights = REPO_ROOT / "chart_processor" / "models" / "tinyclip_chart_head.pt"
    torch.save(
        {
            "state_dict": {k: v.cpu() for k, v in final_head.state_dict().items()},
            "in_features": 512,
            "threshold": 0.50,
            "num_samples": len(data["labels"]),
        },
        out_weights,
    )
    print(f"Saved trained head to {out_weights}")


if __name__ == "__main__":
    main()
