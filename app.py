import os
import subprocess
import tempfile
import re
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20MB max upload

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "bmp"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def run_steghide(image_path, password=""):
    """Run steghide extract and return (success, output, needs_password)"""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp:
        out_path = tmp.name

    try:
        cmd = [
            "steghide", "extract",
            "-sf", image_path,
            "-p", password,
            "-f",
            "-xf", out_path
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=15
        )

        stderr = result.stderr.lower()

        # Detect wrong/missing password
        if "could not extract" in stderr or "invalid passphrase" in stderr or "passphrase" in stderr:
            return False, "wrong_password", True

        if result.returncode != 0:
            return False, result.stderr.strip() or "Extraction failed.", False

        # Read the extracted content
        if os.path.exists(out_path):
            with open(out_path, "r", errors="replace") as f:
                content = f.read().strip()
            return True, content, False

        return False, "No data extracted.", False

    except subprocess.TimeoutExpired:
        return False, "Timed out.", False
    except FileNotFoundError:
        return False, "steghide not found on server.", False
    finally:
        if os.path.exists(out_path):
            os.unlink(out_path)


def is_url(text):
    return bool(re.match(r"^https?://", text.strip()))


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/extract", methods=["POST"])
def extract():
    if "image" not in request.files:
        return jsonify({"error": "No image uploaded."}), 400

    file = request.files["image"]
    password = request.form.get("password", "")

    if file.filename == "":
        return jsonify({"error": "No file selected."}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Only JPG, PNG, BMP images are supported."}), 400

    # Save uploaded file to temp location
    suffix = "." + file.filename.rsplit(".", 1)[1].lower()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        file.save(tmp.name)
        tmp_path = tmp.name

    try:
        success, result, needs_password = run_steghide(tmp_path, password)

        if needs_password:
            return jsonify({"needs_password": True}), 200

        if not success:
            return jsonify({"error": result}), 400

        if is_url(result):
            return jsonify({"type": "url", "content": result}), 200
        else:
            return jsonify({"type": "text", "content": result}), 200

    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
