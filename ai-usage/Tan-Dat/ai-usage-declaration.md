# AI Usage Declaration — Ngô Tấn Đạt

I used Codex in the CS252 Lecture Segmentation project to trace the upload-to-search pipeline, diagnose local runtime failures, verify saved data, and help implement a lecture review feature. I chose the test videos and queries, ran uploads and rebuilds through the web interface, set the scope of configuration changes, and decided when the new feature could run. The weekly logs record which checks Codex ran and which observations came from my use of the app.

## Video preprocessing

I focused on integrating and verifying the team's existing segmentation, OCR, and ASR pipeline. Codex traced how a scene becomes a keyframe, how OCR processes that image, and how timestamped ASR follows the audio path. It compared keyframe counts between mock and real segmentation, inspected stored text and job errors, and mapped individual failures to the `Partial` status. After runtime trials, I chose CPU for ASR and OCR on my setup so I could verify both text sources in one environment. [Week 08](week-08.md) · [Week 09](week-09.md)

## SigLIP 2 and search

Codex helped me check three separate things: the embedder selected at startup, the vectors actually stored on disk, and the results returned by search. After I rebuilt the index for the Eigenvectors lecture, Codex compared the 61 stored vectors with a fresh SigLIP 2 encoding. It then compared semantic candidates and displayed results for a relevant query and an out-of-topic query. I used these checks to judge whether the model, index, and search were working together on that video. [Week 09](week-09.md)

## Lecture review and demo preparation

I specified a CPU lecture review panel that starts on demand and lets users keep searching while it works. Codex helped implement the panel, a chaptering algorithm using timed OCR and ASR, and a way to save chapter moments to the existing Notebook. I reviewed the output on a second lecture, observed duplicate titles, and accepted editable titles for this iteration. I committed the feature as `8c9c132`. Codex also helped prepare the demo steps and isolated `Partial` and `Failed` records using copies of the same clip. [Week 10](week-10.md)
