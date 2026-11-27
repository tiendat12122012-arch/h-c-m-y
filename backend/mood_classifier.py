import json
import re
from collections import Counter
from pathlib import Path

from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import accuracy_score

# These labels are weak/inferred from title keywords only; they are not official song labels.
MOOD_KEYWORDS = {
    "Happy": ["happy", "joy", "vui", "hạnh phúc", "cười", "party", "fun", "cheer", "ngáo ngơ", "hít drama", "bảnh", "ngầu đét", "10/10", "good"],
    "Sad": ["sad", "buồn", "nỗi đau", "regret", "lỗi lầm", "đau", "khóc", "mưa", "vỡ", "từng", "quên", "cô đơn", "tan", "heartbreak", "lonely"],
    "Romantic": ["love", "laviu", "you had me", "tình", "yêu", "hôn", "em", "anh", "hoa", "ngọt", "đắm", "romantic", "hello"],
    "Motivational": ["stars", "hào quang", "chiến thắng", "vươn", "thăng hoa", "bầu trời", "sóng vỗ", "vượt", "độc nhất", "courage", "hope", "dream", "strength"],
    "Calm": ["ngân nga", "thi sĩ", "chill", "nhẹ", "mơ", "bình yên", "thư giãn", "dream", "soft", "calm", "gentle", "serene"],
}


def weak_label(text):
    text = (text or "").lower()
    scores = {label: sum(1 for keyword in keywords if keyword in text) for label, keywords in MOOD_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "Unknown"


class MoodDecisionTree:
    def __init__(self, song_map_path="vector_db/song_data_map.json"):
        with open(song_map_path, "r", encoding="utf-8") as f:
            songs = json.load(f)
        texts, labels = [], []
        self.song_moods = {}
        for song in songs:
            text = song.get("semantic_text", "")
            label = weak_label(song.get("title", "") + " " + song.get("round", ""))
            song["mood_label"] = label
            song["mood_label_source"] = "weak_keyword_inference" if label != "Unknown" else "not_assigned"
            song["mood_tags"] = [label] if label != "Unknown" else []
            self.song_moods[str(song.get("id", song.get("title", "")))] = label
            if label != "Unknown":
                texts.append(text)
                labels.append(label)
        # Persist the inferred labels so the data map and model use the same mapping.
        with open(song_map_path, "w", encoding="utf-8") as f:
            json.dump(songs, f, ensure_ascii=False, indent=2)
        counts = Counter(labels)
        if len(labels) < 10 or len(counts) < 2:
            raise RuntimeError("Not enough weakly labelled records to train Decision Tree.")
        self.pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(max_features=1600, ngram_range=(1, 2), stop_words=None)),
            ("tree", DecisionTreeClassifier(max_depth=7, min_samples_leaf=2, class_weight="balanced", random_state=42))
        ])
        test_size = max(2, int(len(texts) * 0.2))
        X_train, X_test, y_train, y_test = train_test_split(texts, labels, test_size=test_size, random_state=42)
        self.pipeline.fit(X_train, y_train)
        self.eval_accuracy = float(accuracy_score(y_test, self.pipeline.predict(X_test)))
        print(f"[Mood DT] Weak-label training records: {len(labels)}; label counts: {dict(counts)}")
        print(f"[Mood DT] Holdout accuracy against weak labels: {self.eval_accuracy:.3f} (not human ground truth)")
        self.pipeline.fit(texts, labels)
        self.label_counts = dict(counts)

    def predict(self, text):
        if not text or not text.strip():
            return {"mood": "Unknown", "confidence": 0.0}
        probabilities = self.pipeline.predict_proba([text])[0]
        classes = self.pipeline.classes_
        idx = probabilities.argmax()
        return {"mood": str(classes[idx]), "confidence": round(float(probabilities[idx]), 4)}

    def mood_for_song(self, song):
        return self.song_moods.get(str(song.get("id", song.get("title", ""))), "Unknown")
