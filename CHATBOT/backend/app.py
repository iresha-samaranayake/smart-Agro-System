# backend/app.py
import json
import os
import random
import sys
import traceback

import numpy as np
import tensorflow as tf
from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image
from werkzeug.utils import secure_filename

# Make redirected Windows output safe for Unicode logs.
for stream_name in ("stdout", "stderr"):
    stream = getattr(sys, stream_name, None)
    if stream and hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

# Add project root (CHATBOT/) to sys.path so 'chat' module is found.
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)

from chat.chatbot import get_chat_response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "plant_disease_model.h5")
CLASS_JSON = os.path.join(BASE_DIR, "class_indices.json")
UPLOAD_FOLDER = os.path.normpath(os.path.join(BASE_DIR, "../frontend/static/uploads"))

app = Flask(
    __name__,
    static_folder="../frontend/static",
    template_folder="../frontend/templates",
)

app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


@app.after_request
def add_header(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def build_model():
    base_model = tf.keras.applications.MobileNetV2(
        include_top=False,
        weights=None,
        input_shape=(224, 224, 3),
    )
    base_model.trainable = False

    x = tf.keras.layers.GlobalAveragePooling2D(name="global_average_pooling2d")(base_model.output)
    x = tf.keras.layers.Dense(256, activation="relu", name="dense")(x)
    x = tf.keras.layers.Dropout(0.5, name="dropout")(x)
    outputs = tf.keras.layers.Dense(15, activation="softmax", name="dense_1")(x)

    return tf.keras.Model(inputs=base_model.input, outputs=outputs)


def load_model_and_classes():
    model = None
    class_names = []

    print("\n" + "=" * 80)
    print("MODEL LOADING DEBUG - START")
    print(f"Current working directory: {os.getcwd()}")
    print(f"Model file absolute path: {MODEL_PATH}")
    print(f"File exists? {os.path.exists(MODEL_PATH)}")

    if os.path.exists(MODEL_PATH):
        try:
            file_size_mb = os.path.getsize(MODEL_PATH) / (1024 * 1024)
            print(f"File size: {file_size_mb:.2f} MB")
            if file_size_mb < 5:
                print("WARNING: File is too small - probably corrupted or empty")
        except OSError as size_err:
            print(f"Cannot get file size: {size_err}")
    else:
        print("!!! MODEL FILE NOT FOUND !!!")
        print("Please run 'python train_cnn.py' to create it in backend/ folder")

    print(f"TensorFlow version: {tf.__version__}")

    try:
        print("Trying to rebuild architecture and load weights...")
        model = build_model()
        model.load_weights(MODEL_PATH)
        print("MODEL LOADED SUCCESSFULLY!")
    except Exception as load_err:
        print("!!! MODEL LOAD FAILED !!!")
        print(f"Error type: {type(load_err).__name__}")
        print(f"Error message: {load_err}")
        print("Full traceback:")
        traceback.print_exc()
        model = None

    try:
        with open(CLASS_JSON, "r", encoding="utf-8") as file:
            class_indices = json.load(file)
        class_names = list(class_indices.keys())
        print(f"Loaded {len(class_names)} classes")
    except Exception as class_err:
        print(f"Class indices load failed: {class_err}")

    print("=" * 80 + "\n")
    return model, class_names


model, class_names = load_model_and_classes()


@app.route("/", methods=["GET"])
def landing():
    return render_template("landing.html")


@app.route("/upload", methods=["GET"])
def upload_page():
    return render_template("index.html")


@app.route("/api/predict", methods=["POST"])
def predict():
    if model is None:
        return (
            jsonify(
                {
                    "error": "Model not loaded - check terminal logs for details",
                    "details": "Model failed to load during server startup. See terminal for error message.",
                }
            ),
            500,
        )

    if "file" not in request.files:
        return jsonify({"error": "No file part in request"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400

    try:
        original_name = secure_filename(file.filename or "")
        _, ext = os.path.splitext(original_name)
        if not ext:
            ext = ".jpg"

        filename = f"{random.randint(10000, 99999)}{ext.lower()}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)

        img = Image.open(filepath).convert("RGB").resize((224, 224))
        img_array = np.array(img) / 255.0
        img_array = np.expand_dims(img_array, axis=0)

        pred = model.predict(img_array)[0]
        top_idx = int(np.argmax(pred))
        confidence = float(pred[top_idx]) * 100
        disease_raw = class_names[top_idx]
        disease = disease_raw.replace("_", " ")

        advice = get_chat_response(
            "Give practical treatment and prevention advice for this disease in Sri Lanka",
            disease=disease_raw,
        )

        return jsonify(
            {
                "disease": disease,
                "confidence": round(confidence, 2),
                "image_url": f"uploads/{filename}",
                "advice": advice,
            }
        )
    except Exception as err:
        print(f"Prediction error: {err}")
        return jsonify({"error": f"Analysis failed: {err}"}), 500


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.json or {}
    query = data.get("query")
    disease = data.get("disease")

    if not query:
        return jsonify({"error": "No question provided"}), 400

    try:
        response = get_chat_response(query, disease=disease)
        return jsonify({"response": response})
    except Exception as err:
        return jsonify(
            {
                "response": f"Error connecting to AI: {err}. Try again or consult local expert."
            }
        )


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


if __name__ == "__main__":
    app.run(debug=False, use_reloader=False, port=5002, host="0.0.0.0")
