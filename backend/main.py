import os
import time
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

BGE_MODEL_NAME = "data/bge-m3-finetune/epoch_5"
UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
INDEX_PATH = "vector_db/faiss_index.bin"
SONG_MAP_PATH = "vector_db/song_data_map.json"
DEFAULT_K = 20
DEFAULT_THRESHOLD = 0.30
MAX_K = 30
MIN_THRESHOLD = 0.0
MAX_THRESHOLD = 0.9
MAX_UPLOAD_SIZE = 16 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE

def init_models():
    from model_handler import generate_description_from_image
    from retriever import SongRetriever
    from mood_classifier import MoodDecisionTree
    retriever = SongRetriever(BGE_MODEL_NAME, INDEX_PATH, SONG_MAP_PATH)
    classifier = MoodDecisionTree(SONG_MAP_PATH)
    return generate_description_from_image, retriever, classifier

# Initialize once for the Flask process. Models and the vector index download/build on first run.
generate_description_from_image, song_retriever, mood_classifier = init_models()

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route("/health", methods=["GET"])
def health_route():
    return jsonify({"status": "ok", "dataset_records": song_retriever.index.ntotal,
                   "models": ["CLIP", "BGE-M3", "DecisionTreeClassifier"]})

@app.route("/suggest", methods=["POST"])
def suggest_song_route():
    if "file" not in request.files:
        return jsonify({"error": "No file part in the request"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    if not file or not allowed_file(file.filename):
        return jsonify({"error": "Invalid file or file type not allowed"}), 400
    filepath = None
    try:
        filename = f"{int(time.time())}_{secure_filename(file.filename)}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)
        description = generate_description_from_image(filepath)
        if not description or len(description.strip()) < 5:
            return jsonify({"error": "Could not generate a valid image description"}), 500
        mood_prediction = mood_classifier.predict(description)
        search_query = f"{description}. Predicted mood: {mood_prediction['mood']}"
        k = request.args.get("top_k", default=DEFAULT_K, type=int)
        if not (1 <= k <= MAX_K):
            k = DEFAULT_K
        threshold = request.args.get("threshold", default=DEFAULT_THRESHOLD, type=float)
        if not (MIN_THRESHOLD <= threshold <= MAX_THRESHOLD):
            threshold = DEFAULT_THRESHOLD
        suggested_songs = song_retriever.search(search_query, k=k, threshold=threshold,
            predicted_mood=mood_prediction["mood"], mood_classifier=mood_classifier)
        return jsonify({
            "description": description,
            "predicted_mood": mood_prediction,
            "model3": "DecisionTreeClassifier",
            "suggested_songs": suggested_songs,
        })
    except Exception as e:
        app.logger.error(f"Internal error: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred"}), 500
    finally:
        if filepath and os.path.exists(filepath):
            try:
                os.remove(filepath)
            except OSError:
                app.logger.warning("Could not remove temporary uploaded image")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=False)
