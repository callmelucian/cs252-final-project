# Week 05 presentation, revised after instructor feedback

`slides-final.pdf` is the revised deck (34 pages). It builds on `../week05-presentation/` (main @ ee7b87c).

## What changed

- Pillar slides follow one pattern: **Observe → Pattern → Decision**. Model names and output formats moved to an appendix.
- Problem definition: an everyday prompt (*"the part where the instructor explains how to take a derivative"*).
- Data-driven decomposition: focus categories in bold. New slide *Why split by video type?* with measured cut rates from our corpus.
- Abstraction: new slide showing one real segment.
- Cost slide: definition of cost, plus hardware and time under each source. New worked example with two prompts.
- OCR pattern slide rewritten as "one general model → the right tool for each text type", followed by
  measured evidence (benchmark from `ocr-dev`), a real chain-rule slide read by both tools, and a tool-choice chart.
- Parameter 1 (input resolution): short "what it is" slide and a Pattern recognition / Inductive reasoning box.
- Problem definition: input can be a video, a slide deck (PDF/PPTX) or a set of images.
- Appendix A–E: OCR module details, cost of each source, OCR benchmark setup, segmentation details,
  and a second tuned parameter (segment threshold t: what it is, what the F1 score tells us, same t with opposite failures).

## Build

One source, several versions:

```bash
latexmk -pdf slides-final.tex   # final = version 3 (parameter 2 in Appendix E)
latexmk -pdf slides-v1.tex      # instructor feedback only
latexmk -pdf slides-v2.tex      # full, one parameter
latexmk -pdf slides-v3.tex      # full, two parameters
```

New figures are in `figures/`; the others are read from `../week05-presentation/figures/`.
`formula_specialist*.tex` hold the output of PP-FormulaNet_plus-S on `figures/backprop_formula.png`.

## PowerPoint

`slides-final.pptx` (3.9 MB) is the same deck for submission: each slide is a 1920x1080 image of the PDF page, so the text is not editable. Edit `slides.tex`, rebuild the PDF, then regenerate the PPTX.
