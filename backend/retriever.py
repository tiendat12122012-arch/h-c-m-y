import os
import json
import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

PUBLIC_BGE_MODEL = "BAAI/bge-m3"

class SongRetriever:
    def __init__(self, model_name, index_path, song_map_path):
        self.device = self._get_device()
        print(f"[Retriever] Device: {self.device}")
        selected_model = model_name if os.path.isdir(model_name) else PUBLIC_BGE_MODEL
        if selected_model == PUBLIC_BGE_MODEL:
            print(f"[Retriever] Fine-tuned BGE unavailable; using {PUBLIC_BGE_MODEL}")
        else:
            print(f"[Retriever] Using fine-tuned BGE: {selected_model}")
        self.model = SentenceTransformer(selected_model, device=self.device)
        with open(song_map_path, "r", encoding="utf-8") as f:
            self.song_list = json.load(f)
        self.index_to_song_info = {i: song for i, song in enumerate(self.song_list)}
        if not os.path.exists(index_path):
            self._build_index(index_path)
        self.index = faiss.read_index(index_path)
        if self.index.ntotal != len(self.song_list):
            print("[Retriever] FAISS index/data-map count mismatch. Rebuilding index.")
            self._build_index(index_path)
            self.index = faiss.read_index(index_path)
        print(f"[Retriever] Index loaded with {self.index.ntotal} Say Hi universe records.")

    def _get_device(self):
        if torch.backends.mps.is_available():
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
        return "cpu"

    def _build_index(self, index_path):
        texts = [song.get("semantic_text", "") for song in self.song_list]
        print(f"[Retriever] Building BGE-M3 vectors for {len(texts)} records. This may take a while...")
        vectors = self.model.encode(texts, batch_size=8, show_progress_bar=True,
            convert_to_numpy=True, normalize_embeddings=True)
        vectors = np.asarray(vectors, dtype=np.float32)
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        os.makedirs(os.path.dirname(index_path) or ".", exist_ok=True)
        faiss.write_index(index, index_path)
        print(f"[Retriever] Built and saved index: {index_path}")

    def search(self, semantic_text, k=10, threshold=0.30, predicted_mood=None, mood_classifier=None):
        if not semantic_text:
            return []
        query = self.model.encode(semantic_text, convert_to_numpy=True, normalize_embeddings=True)
        query = np.asarray(query, dtype=np.float32).reshape(1, -1)
        k_candidates = min(self.index.ntotal, max(k * 4, 50))
        scores, indices = self.index.search(query, k_candidates)
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or score < threshold:
                continue
            song = self.index_to_song_info.get(int(idx))
            if not song:
                continue
            mood = mood_classifier.mood_for_song(song) if mood_classifier else song.get("mood_label", "Unknown")
            match = bool(predicted_mood and mood != "Unknown" and mood == predicted_mood)
            results.append({
                "score": round(float(score), 4),
                "title": song.get("title"),
                "artist": song.get("artist"),
                "url": song.get("url", ""),
                "mood": mood,
                "mood_match": match,
                "program": song.get("program"),
                "season": song.get("season"),
                "round": song.get("round"),
                "id": song.get("id"),
            })
        if predicted_mood:
            results.sort(key=lambda item: (not item["mood_match"], -item["score"]))
        return results[:k]
