# Model card

Every number comes from `ml/reports/*.json`. Intervals are 95% bootstrap intervals.

## Intended use

Demonstrating how narratives in vaccine safety reports could be triaged and searched. Not for
clinical decisions. VAERS reports are unverified and do not establish that a vaccine caused an event.

## Seriousness classifier

BioBERT fine-tuned to predict whether VAERS records a serious outcome (death, life-threatening
event, hospitalization, disability or birth defect) from the narrative alone.

**Split by time:** train January-May 2025 (14,602 reports), select on June (2,265), test on
July-August (2,019). Repeated narratives keep only their earliest report.

| July-August test | Average precision | ROC-AUC |
|---|---|---|
| Random guessing | 0.159 | 0.500 |
| TF-IDF + logistic regression | 0.849 (0.814-0.880) | 0.960 |
| BioBERT | 0.888 (0.863-0.914) | 0.965 |
| **BioBERT, 8-bit, as served** | **0.887 (0.861-0.913)** | **0.965** |

At the threshold chosen on June data for 80% recall, the served model flags 18% of reports, finds
84% of the serious ones, and 75% of its flags are correct.

**Where the gain comes from.** Manufacturers paste in text such as "seriousness criteria:
hospitalization", which can state the answer. Average precision by source:

| | Company text (847) | Other reports (1,172) |
|---|---|---|
| TF-IDF + logistic regression | 0.927 | 0.811 |
| BioBERT | 0.989 | 0.819 |

BioBERT's advantage is mostly on company text. On other reports the two are close. With
outcome words (hospital, died, serious, ...) masked and the models retrained, BioBERT scores 0.850
and the baseline 0.775, so both also use clinical content.

**Calibration.** Temperature scaling fitted on June data (T = 1.83) lowers the Brier score from
0.056 to 0.050.

**Explanations.** Each passage is removed in turn and the score change is reported. In 100 flagged
reports, removing the top three passages together lowers the score by 0.35 on average; three random
passages lower it by 0.07.

## Entity extraction

BioBERT fine-tuned on the human-annotated [ADE Corpus V2](https://doi.org/10.1016/j.jbi.2012.04.008)
(Gurulingappa et al., 2012), split by article so that no article appears in two parts. Test set: 164
articles, 461 sentences.

| F1, exact boundaries | Adverse effect | Drug |
|---|---|---|
| Dictionary of phrases from the training set | 0.485 (0.432-0.535) | 0.810 (0.760-0.852) |
| BioBERT | 0.853 (0.823-0.884) | 0.916 (0.878-0.950) |
| **8-bit, as served** | **0.848 (0.817-0.879)** | **0.912 (0.870-0.949)** |

Counting any overlap as a match, the dictionary scores 0.728 and 0.853, and the served model 0.942 and
0.951. Drug names repeat across articles, so a dictionary does well on them. Descriptions of effects vary,
and that is where the model earns its place.

**On VAERS itself** there are no human-annotated spans. As a proxy: when a coder-assigned MedDRA term
appears word for word in the narrative, the served model finds it 75.6% of the time (1,192 terms in 1,000
reports). The dictionary finds 50.8%. This says nothing about false alarms: precision on VAERS is unknown.

## Similar reports and clusters

all-MiniLM-L6-v2 embeddings, not fine-tuned, with UMAP and HDBSCAN. Judged by symptom codes, which are
never an input.

| Average symptom overlap of the 5 nearest earlier reports | |
|---|---|
| Random | 0.016 |
| Embeddings | 0.315 (0.302-0.329) |
| TF-IDF | 0.325 (0.312-0.338) |

Embeddings do **not** beat TF-IDF here. They are used because they also supply the clusters and an
indexed lookup.

There are 109 clusters. 29% of reports fit none and are left unassigned. Reports in the same cluster
overlap in symptoms 8.5 times as much as random pairs (0.249 vs 0.029), and assignments barely change with
the random seed (adjusted Rand index 0.97 over reports clustered in both runs).

## Limitations

- **Known miss.** An invented report, "kept for four nights with pericarditis", ending in "Her arm was
  slightly sore", scores 0.096 and is not flagged (threshold 0.116). The mild last sentence lowers the
  score by 0.25, and "pericarditis" is not extracted as an adverse effect. At this threshold about one
  serious report in six is missed, so the score can order a queue but must not close cases.
- **The score reads only the first 512 tokens,** about 2,000 characters. 8.5% of reports are longer. On the
  205 long ones in the test set the model still finds 93% of the serious ones, but it would miss an outcome
  mentioned only near the end. Entity extraction and similarity search read the whole text.
- **Negation is not handled.** A symptom the text rules out, as in "denies chest pain", may still be listed.
- One year of data. Late-2025 reports are missing, and the serious share rises in July-August.
- "Serious" means a recorded outcome. Reports with an unticked box are counted as not serious.
- The ADE Corpus is medical literature about drugs, not vaccine reports, and it annotates only
  drugs and effects that are linked to each other.
- The corpus states no licence, only a citation request. It is downloaded for training and not redistributed.

## Reproduce

```sh
cd ml && uv sync
uv run python -m adeguard_ml.seriousness        # needs an NVIDIA GPU; 4 GB is enough
uv run python -m adeguard_ml.ner
uv run python -m adeguard_ml.export_seriousness
uv run python -m adeguard_ml.export_ner
uv run python -m adeguard_ml.similarity
uv run python -m adeguard_ml.register
```
