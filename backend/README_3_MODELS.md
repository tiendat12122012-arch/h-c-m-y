# Soundora Backend - 3 Models + Dataset 496 Show Performances

Backend Flask API for Soundora. The dataset is based on the supplied CSV `data/dataset_bai_hat_show_am_nhac-v3.csv` (496 rows). The songs/performances are from the listed Vietnamese music reality shows only.

## Dataset

- Source file: `data/dataset_bai_hat_show_am_nhac-v3.csv`
- Records: **496** (dataset source count; no rows removed in package)
- Data map: `vector_db/song_data_map.json`
- Fields in map: `id`, `title`, `artist`, `program`, `program_code`, `season`, `round`, `original_url`, `url`, `semantic_text`, `mood_label`, `mood_tags`, `mood_label_source`
- The CSV does not contain song video URLs; the `url` field is intentionally blank. No links are fabricated.

Mood labels are **weak/inferred labels** assigned by a keyword rule over song titles and performance-round text. `Unknown` means the rule did not find a keyword. They are not official labels or human-verified annotations. The Decision Tree trains only on rows with an inferred label.

## Three models

1. **CLIP** (`openai/clip-vit-large-patch14`) – classifies the uploaded image into one of the image-context prompts in `candidates.py`.
2. **BGE-M3** (`BAAI/bge-m3`, or the fine-tuned model if present at `data/bge-m3-finetune/epoch_5`) – encodes the image-context text and searches the 496 show-song records in FAISS.
3. **Decision Tree** (`sklearn`) – trained at startup on TF-IDF text features and weak labels inferred from dataset metadata; predicts the mood of the CLIP context and prioritizes mood-matching retrieved records.

FAISS is the vector-search database, not a fourth model.

## Run on Windows

1. Extract the ZIP.
2. Open CMD or PowerShell in the `backend` folder.
3. Create and activate the virtual environment:

```bat
python -m venv .venv
.venv\Scripts\activate
```

4. Install requirements:

```bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

5. Run the backend:

```bat
python main.py
```

On first launch, the Hugging Face CLIP and BGE-M3 model weights are downloaded. If the FAISS index is missing, the backend builds an index from the 496-record metadata map and saves it to `vector_db/faiss_index.bin`. The first launch can take a long time and requires internet and disk space. Subsequent launches reuse the saved index and model cache. To rebuild the metadata map and index manually from the CSV, run `python create_vector_db.py` from this folder (this also downloads/encodes BGE-M3).

## API

- `GET http://127.0.0.1:5001/health` – backend status and record count.
- `POST http://127.0.0.1:5001/suggest` – upload an image using multipart field `file`.
- Optional query parameters: `top_k` (1–30), `threshold` (0–0.9; default 0.30).

Response keeps `description`, `predicted_mood`, `model3`, and `suggested_songs` for the frontend. Song results additionally contain `program`, `season`, `round`, and `id`. Since the source CSV does not have video URLs, `url` is an empty string for now.

## Notes / limitations

- This package uses all 496 CSV records as received. It does not independently verify every show listing or song title.
- Mood labels and Decision Tree evaluation are weak-label based. The printed accuracy is agreement with the weak labels on a holdout split, not accuracy against human annotations.
- BGE index is created on first launch; the archive does not contain a rebuilt vector index because model weights are downloaded/encoded on the user's machine.
- If the original fine-tuned BGE checkpoint is not present, the backend uses public `BAAI/bge-m3`.
- The API contract is retained for the existing React frontend; results are limited to this CSV dataset.
