import os
import subprocess
import tempfile
import re
import logging
from flask import Flask, request, jsonify, render_template

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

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
            "-p", password if password else "",
            "-f",
            "-xf", out_path
        ]
        logger.debug("Running: %s", " ".join(cmd))
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=15
        )

        logger.debug("steghide returncode: %s", result.returncode)
        logger.debug("steghide stdout: %s", result.stdout)
        logger.debug("steghide stderr: %s", result.stderr)

        stderr = result.stderr.lower()
        stdout = result.stdout.lower()

        # Detect wrong/missing password
        if "passphrase" in stderr or "passphrase" in stdout:
            return False, "wrong_password", True

        if "could not extract" in stderr or "could not extract" in stdout:
            return False, "No hidden content found in this file.", False

        if result.returncode != 0:
            return False, result.stderr.strip() or "Extraction failed.", False

        # Read the extracted content
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            with open(out_path, "r", errors="replace") as f:
                content = f.read().strip()
            if content:
                return True, content, False

        return False, "No hidden content found in this file.", False

    except subprocess.TimeoutExpired:
        return False, "Processing timed out.", False
    except FileNotFoundError:
        logger.error("steghide binary not found")
        return False, "steghide not installed on server.", False
    except Exception as e:
        logger.exception("Unexpected error in run_steghide")
        return False, str(e), False
    finally:
        try:
            if os.path.exists(out_path):
                os.unlink(out_path)
        except Exception:
            pass


def is_url(text):
    return bool(re.match(r"^https?://", text.strip()))


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    """Health check — also shows if steghide is installed"""
    try:
        result = subprocess.run(["steghide", "--version"], capture_output=True, text=True, timeout=5)
        steghide_ok = result.returncode == 0 or "steghide" in (result.stdout + result.stderr).lower()
        steghide_version = (result.stdout + result.stderr).strip().split("\n")[0]
    except FileNotFoundError:
        steghide_ok = False
        steghide_version = "NOT FOUND"
    except Exception as e:
        steghide_ok = False
        steghide_version = str(e)

    return jsonify({
        "status": "ok",
        "steghide": steghide_ok,
        "steghide_version": steghide_version
    })


@app.route("/extract", methods=["POST"])
def extract():
    try:
        if "image" not in request.files:
            return jsonify({"error": "No file uploaded."}), 400

        file = request.files["image"]
        password = request.form.get("password", "") or ""

        if file.filename == "":
            return jsonify({"error": "No file selected."}), 400

        if not allowed_file(file.filename):
            return jsonify({"error": "Only JPG, PNG, BMP files are supported."}), 400

        # Save uploaded file to temp location
        suffix = "." + file.filename.rsplit(".", 1)[1].lower()
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            file.save(tmp.name)
            tmp_path = tmp.name

        logger.debug("Saved upload to %s", tmp_path)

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
            try:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            except Exception:
                pass

    except Exception as e:
        logger.exception("Unhandled error in /extract")
        return jsonify({"error": "Server error: " + str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
