"""Embed every narrative, group similar reports, and store both in Postgres.

Quality is judged with the MedDRA codes that human coders assigned: similar reports should
share symptoms. The codes are never an input to the embeddings or the clustering.
"""

import argparse
import urllib.request

import numpy as np
import pandas as pd
import psycopg
import umap
from adeguard.config import get_settings
from adeguard.db.session import get_engine
from adeguard.ml.embedding import Embedder
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb
from sklearn.cluster import HDBSCAN
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import adjusted_rand_score

from adeguard_ml.common import ARTIFACTS, SEED, bootstrap, save_report

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FOLDER = ARTIFACTS / "embedding"
MIN_CLUSTER_SIZE = 50


def download_model() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for remote, local in {
        "onnx/model.onnx": "model.onnx",
        "tokenizer.json": "tokenizer.json",
    }.items():
        if not (FOLDER / local).exists():
            url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{remote}"
            urllib.request.urlretrieve(url, FOLDER / local)


def load_reports() -> pd.DataFrame:
    return pd.read_sql(
        "SELECT vaers_id, narrative, first_received_date, is_serious,"
        " coalesce(array_agg(term) FILTER (WHERE term IS NOT NULL), '{}') AS terms"
        " FROM reports LEFT JOIN report_symptoms USING (vaers_id)"
        " LEFT JOIN symptoms ON symptoms.id = symptom_id"
        " WHERE narrative IS NOT NULL GROUP BY vaers_id ORDER BY vaers_id",
        get_engine(),
        parse_dates=["first_received_date"],
    )


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def evaluate_search(reports: pd.DataFrame, vectors: np.ndarray, k: int = 5) -> dict[str, object]:
    """For July-August reports, retrieve earlier ones and compare their symptom codes."""
    letters = reports["narrative"].str.lower().str.replace(r"[^a-z]+", "", regex=True)
    usable = (~letters.duplicated() & (reports["terms"].str.len() > 0)).to_numpy()
    late = (reports["first_received_date"] >= "2025-07-01").to_numpy()
    queries, corpus = np.flatnonzero(usable & late), np.flatnonzero(usable & ~late)
    terms = [set(t) for t in reports["terms"]]

    tfidf = TfidfVectorizer(sublinear_tf=True, min_df=2, stop_words="english")
    corpus_tfidf = tfidf.fit_transform(reports["narrative"].iloc[corpus])
    query_tfidf = tfidf.transform(reports["narrative"].iloc[queries])
    similarity = {
        "embedding": vectors[queries] @ vectors[corpus].T,
        "tfidf": (query_tfidf @ corpus_tfidf.T).toarray(),
        "random": np.random.default_rng(SEED).random((len(queries), len(corpus))),
    }
    result: dict[str, object] = {"queries": len(queries), "corpus": len(corpus), "k": k}
    for name, scores in similarity.items():
        top = np.argpartition(-scores, k, axis=1)[:, :k]
        overlap = np.array(
            [
                np.mean([jaccard(terms[q], terms[corpus[j]]) for j in row])
                for q, row in zip(queries, top, strict=True)
            ]
        )
        result[name] = bootstrap(lambda i, o=overlap: o[i].mean(), len(overlap))
    return result


def cluster(vectors: np.ndarray, seed: int) -> np.ndarray:
    reduced = umap.UMAP(
        n_neighbors=15,
        n_components=5,
        min_dist=0.0,
        metric="cosine",
        random_state=seed,
        compatibility_layout=True,
    ).fit_transform(vectors)
    return HDBSCAN(min_cluster_size=MIN_CLUSTER_SIZE, min_samples=10, copy=True).fit_predict(
        reduced
    )


def describe(reports: pd.DataFrame, labels: np.ndarray) -> list[dict[str, object]]:
    """Name each cluster by the symptoms most over-represented in it."""
    frame = reports.assign(cluster=labels)
    exploded = frame.explode("terms").dropna(subset=["terms"])
    overall = exploded["terms"].value_counts() / len(frame)
    clusters = []
    for cluster_id, group in frame[frame["cluster"] >= 0].groupby("cluster"):
        counts = exploded.loc[exploded["cluster"] == cluster_id, "terms"].value_counts()
        share = counts / len(group)
        # Share times log-lift favours terms that are both common here and rare elsewhere.
        weight = (share * np.log(share / overall[share.index])).sort_values(ascending=False)
        top = [
            {"term": term, "share": round(float(share[term]), 3)}
            for term in weight.index[:5]
            if weight[term] > 0
        ]
        clusters.append(
            {
                "id": int(cluster_id),
                "label": ", ".join(t["term"] for t in top[:3]) or "Mixed",
                "size": len(group),
                "serious_rate": float(group["is_serious"].mean()),
                "top_symptoms": top,
            }
        )
    return clusters


def evaluate_clusters(reports: pd.DataFrame, vectors: np.ndarray, labels: np.ndarray):
    rng = np.random.default_rng(SEED)
    terms = [set(t) for t in reports["terms"]]
    members = {c: np.flatnonzero(labels == c) for c in set(labels) - {-1}}
    clustered = np.flatnonzero(labels >= 0)
    picks = rng.choice(clustered, 5000)
    inside = [jaccard(terms[i], terms[rng.choice(members[labels[i]])]) for i in picks]
    anywhere = [jaccard(terms[i], terms[rng.choice(clustered)]) for i in picks]
    other = cluster(vectors, SEED + 1)
    both = (labels >= 0) & (other >= 0)
    return {
        "clusters": len(members),
        "unclustered_share": float((labels == -1).mean()),
        "symptom_overlap_same_cluster": float(np.mean(inside)),
        "symptom_overlap_random_pair": float(np.mean(anywhere)),
        "adjusted_rand_index_across_seeds": adjusted_rand_score(labels[both], other[both]),
    }


def store(reports, vectors, labels, positions, clusters) -> None:
    dsn = get_settings().psycopg_dsn
    with psycopg.connect(dsn) as conn:
        register_vector(conn)  # cursors copy the known types, so this must come first
        cur = conn.cursor()
        cur.execute("TRUNCATE report_embeddings, clusters")
        cur.executemany(
            "INSERT INTO clusters (id, label, size, serious_rate, top_symptoms)"
            " VALUES (%(id)s, %(label)s, %(size)s, %(serious_rate)s, %(top_symptoms)s)",
            [{**c, "top_symptoms": Jsonb(c["top_symptoms"])} for c in clusters],
        )
        with cur.copy(
            "COPY report_embeddings (vaers_id, embedding, cluster_id, map_x, map_y)"
            " FROM STDIN WITH (FORMAT BINARY)"
        ) as copy:
            copy.set_types(["int4", "vector", "int4", "float8", "float8"])
            for vaers_id, vector, label, (x, y) in zip(
                reports["vaers_id"], vectors, labels, positions, strict=True
            ):
                copy.write_row(
                    (int(vaers_id), vector, int(label) if label >= 0 else None, float(x), float(y))
                )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse", action="store_true", help="reuse saved embeddings")
    args = parser.parse_args()

    download_model()
    reports = load_reports()
    cache = FOLDER / "vectors.npy"
    if not (args.reuse and cache.exists()):
        np.save(cache, Embedder(FOLDER).embed(reports["narrative"].tolist()))
    vectors = np.load(cache)
    assert len(vectors) == len(reports), "the data changed; run without --reuse"

    labels = cluster(vectors, SEED)
    clusters = describe(reports, labels)
    positions = umap.UMAP(
        n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED, compatibility_layout=True
    )
    store(reports, vectors, labels, positions.fit_transform(vectors), clusters)
    save_report(
        "similarity",
        {
            "model": MODEL,
            "reports": len(reports),
            "search_symptom_overlap": evaluate_search(reports, vectors),
            "clusters": evaluate_clusters(reports, vectors, labels),
        },
    )
    for c in sorted(clusters, key=lambda c: -c["size"]):
        print(f"{c['size']:5} {c['serious_rate']:.0%} {c['label']}")


if __name__ == "__main__":
    main()
