"""Regenerate the Say Hi universe song map and FAISS index from the supplied CSV."""
import csv
import json
import os
import numpy as np
import faiss
import torch
from sentence_transformers import SentenceTransformer
from mood_classifier import weak_label

CSV_PATH = "data/dataset_bai_hat_show_am_nhac-v3.csv"
VECTOR_DB_DIR = "vector_db"
INDEX_PATH = os.path.join(VECTOR_DB_DIR, "faiss_index.bin")
SONG_MAP_PATH = os.path.join(VECTOR_DB_DIR, "song_data_map.json")
MODEL_NAME = "BAAI/bge-m3"


def get_device():
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def main():
    os.makedirs(VECTOR_DB_DIR, exist_ok=True)
    songs = []
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            title = row["Ten_bai_hat"].strip()
            artist = row["Nghe_si_bieu_dien"].strip()
            program = row["Chuong_trinh"].strip()
            season = row["Mua"].strip()
            round_name = row["Vong_thi"].strip()
            mood = weak_label(title + " " + round_name)
            semantic_text = (
                f"Song performance title: {title}. Artists: {artist}. "
                f"Music reality show: {program}, season {season}. "
                f"Performance stage or round: {round_name}. Vietnamese music show performance metadata."
            )
            songs.append({
                "id": row["ID"].strip(), "title": title, "artist": artist,
                "program": program, "program_code": row["Ma_CT"].strip(), "season": season,
                "round": round_name, "original_url": "", "url": "",
                "semantic_text": semantic_text, "mood_label": mood,
                "mood_tags": [mood] if mood != "Unknown" else [],
                "mood_label_source": "weak_keyword_inference" if mood != "Unknown" else "not_assigned",
            })
    with open(SONG_MAP_PATH, "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)
    print(f"Loaded {len(songs)} CSV records. Encoding with {MODEL_NAME}...")
    model = SentenceTransformer(MODEL_NAME, device=get_device())
    vectors = model.encode([s["semantic_text"] for s in songs], batch_size=8,
        show_progress_bar=True, convert_to_numpy=True, normalize_embeddings=True)
    vectors = np.asarray(vectors, dtype=np.float32)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    faiss.write_index(index, INDEX_PATH)
    print(f"Created FAISS index for {index.ntotal} records at {INDEX_PATH}")

if __name__ == "__main__":
    main()
