import ipaddress
import hmac
import json
import os
import re
import tempfile
import uuid
from functools import wraps
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from jinja2 import ChoiceLoader, FileSystemLoader
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash


ROOT = Path(__file__).resolve().parent
CONTENT_FILE = ROOT / "content.json"
UPLOAD_DIR = ROOT / "assets" / "uploads"
MAX_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_CONTENT_SIZE = 64 * 1024
CREDENTIALS_FILE = Path(
    os.environ.get("PORTFOLIO_DATA_DIR", Path.home() / ".jemir-portfolio")
) / "admin_credentials.json"
CONTENT_FIELDS = {
    "name": 80,
    "tagline": 180,
    "about": 700,
    "interests": 240,
    "email": 254,
    "linkedin": 300,
    "github": 300,
}
PROJECT_FIELDS = {
    "title": 100,
    "category": 60,
    "summary": 200,
    "purpose": 300,
    "tools": 120,
    "contribution": 300,
}
PROJECT_STORAGE_FIELDS = {"image": 300, "demoUrl": 100}
ACHIEVEMENT_FIELDS = {"title": 120, "description": 300}
ACHIEVEMENT_STORAGE_FIELDS = {"image": 300}
ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

app = Flask(__name__)
app.jinja_loader = ChoiceLoader([
    FileSystemLoader(ROOT),
    FileSystemLoader(ROOT / "templates"),
])
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
app.config.update(
    MAX_CONTENT_LENGTH=MAX_UPLOAD_SIZE + 64 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("ADMIN_COOKIE_SECURE") == "1",
    TEMPLATES_AUTO_RELOAD=True,
)


def csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = os.urandom(32).hex()
        session["csrf_token"] = token
    return token


def valid_csrf(supplied):
    expected = session.get("csrf_token", "")
    return bool(expected and supplied and hmac.compare_digest(expected, supplied))


def constant_time_equal(value, expected):
    return hmac.compare_digest(value.encode("utf-8"), expected.encode("utf-8"))


def read_admin_credentials():
    try:
        with CREDENTIALS_FILE.open(encoding="utf-8") as credentials_file:
            credentials = json.load(credentials_file)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as error:
        app.logger.exception("Could not read stored admin credentials.")
        raise RuntimeError("Stored admin credentials could not be read.") from error
    allowed_fields = {"username", "password_hash", "reset_code_hash"}
    if not isinstance(credentials, dict) or set(credentials) - allowed_fields:
        raise RuntimeError("Stored admin credentials have an invalid format.")
    if any(not isinstance(value, str) or not value for value in credentials.values()):
        raise RuntimeError("Stored admin credentials have an invalid format.")
    return credentials


def write_admin_credentials(credentials):
    temporary_path = None
    try:
        CREDENTIALS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=CREDENTIALS_FILE.parent,
            prefix=".admin-credentials-",
            suffix=".tmp",
            delete=False,
        ) as credentials_file:
            json.dump(credentials, credentials_file)
            credentials_file.write("\n")
            temporary_path = Path(credentials_file.name)
        if os.name != "nt":
            os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, CREDENTIALS_FILE)
    except OSError as error:
        app.logger.exception("Could not save admin credentials.")
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
        raise RuntimeError("Could not save admin credentials. Check the app data folder permissions.") from error


def is_loopback_request():
    try:
        return ipaddress.ip_address(request.remote_addr or "").is_loopback
    except ValueError:
        return False


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_authenticated"):
            if request.path.startswith("/api/"):
                return jsonify(error="Please log in to continue."), 401
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)

    return wrapped


def read_content():
    try:
        with CONTENT_FILE.open(encoding="utf-8") as content_file:
            return json.load(content_file)
    except (OSError, json.JSONDecodeError) as error:
        app.logger.exception("Could not read portfolio content.")
        raise RuntimeError("Portfolio content could not be loaded.") from error


def validate_text_fields(data, fields, label):
    if not isinstance(data, dict) or set(data) != set(fields):
        raise ValueError(f"{label} has missing or unexpected fields.")
    validated = {}
    for field, max_length in fields.items():
        value = data[field]
        if not isinstance(value, str):
            raise ValueError(f"{label} field '{field}' must be text.")
        value = value.strip()
        if not value or len(value) > max_length:
            raise ValueError(f"{label} field '{field}' must contain 1 to {max_length} characters.")
        validated[field] = value
    return validated


def validate_asset_path(value, label):
    if not isinstance(value, str) or len(value) > 300:
        raise ValueError(f"{label} must be a local image path.")
    value = value.strip()
    if value and (
        not value.startswith("/assets/")
        or ".." in value
        or "\\" in value
    ):
        raise ValueError(f"{label} must use a local /assets/ path.")
    return value


def image_extension(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def validate_content(data):
    if not isinstance(data, dict) or set(data) != {
        "profile", "projects", "achievements"
    }:
        raise ValueError("Content has missing or unexpected sections.")

    profile_data = data["profile"]
    if not isinstance(profile_data, dict) or set(profile_data) != {*CONTENT_FIELDS, "photo"}:
        raise ValueError("Profile has missing or unexpected fields.")
    profile = validate_text_fields(
        {field: profile_data[field] for field in CONTENT_FIELDS},
        CONTENT_FIELDS,
        "Profile",
    )
    profile["photo"] = validate_asset_path(profile_data["photo"], "Profile photo")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", profile["email"]):
        raise ValueError("Enter a valid contact email address.")
    for field in ("linkedin", "github"):
        if not profile[field].startswith("https://") or any(char.isspace() for char in profile[field]):
            raise ValueError(f"{field.title()} URL must start with https://.")

    projects = data["projects"]
    if not isinstance(projects, list) or len(projects) > 12:
        raise ValueError("Add no more than 12 projects.")
    validated_projects = []
    seen_ids = set()
    for project in projects:
        if not isinstance(project, dict) or set(project) != {
            "id", *PROJECT_FIELDS, *PROJECT_STORAGE_FIELDS
        }:
            raise ValueError("Each project must include an id and all project fields.")
        project_id = project["id"]
        if not isinstance(project_id, str) or not ID_PATTERN.fullmatch(project_id) or project_id in seen_ids:
            raise ValueError("Project IDs must be unique and contain only letters, numbers, hyphens, or underscores.")
        seen_ids.add(project_id)
        storage_fields = {}
        for field, max_length in PROJECT_STORAGE_FIELDS.items():
            value = project[field]
            if not isinstance(value, str) or len(value) > max_length:
                raise ValueError(f"Project field '{field}' must be text of at most {max_length} characters.")
            storage_fields[field] = value.strip()
        storage_fields["image"] = validate_asset_path(storage_fields["image"], "Project image")
        if storage_fields["demoUrl"] and storage_fields["demoUrl"] not in {
            "/demos/campus-event-finder/",
            "/demos/barangay-services-portal/",
            "/demos/study-buddy-planner/",
        }:
            raise ValueError("Project demo URL is not recognized.")
        validated_projects.append({
            "id": project_id,
            **validate_text_fields({key: project[key] for key in PROJECT_FIELDS}, PROJECT_FIELDS, "Project"),
            **storage_fields,
        })

    achievements = data["achievements"]
    if not isinstance(achievements, list) or len(achievements) > 12:
        raise ValueError("Add no more than 12 achievements.")
    validated_achievements = []
    seen_ids.clear()
    for achievement in achievements:
        if not isinstance(achievement, dict) or set(achievement) != {
            "id", *ACHIEVEMENT_FIELDS, *ACHIEVEMENT_STORAGE_FIELDS
        }:
            raise ValueError("Each achievement must include an id, title, description, and image path.")
        achievement_id = achievement["id"]
        if not isinstance(achievement_id, str) or not ID_PATTERN.fullmatch(achievement_id) or achievement_id in seen_ids:
            raise ValueError("Achievement IDs must be unique and contain only letters, numbers, hyphens, or underscores.")
        seen_ids.add(achievement_id)
        image = validate_asset_path(achievement["image"], "Certificate image")
        validated_achievements.append({
            "id": achievement_id,
            **validate_text_fields(
                {key: achievement[key] for key in ACHIEVEMENT_FIELDS},
                ACHIEVEMENT_FIELDS,
                "Achievement",
            ),
            "image": image,
        })
    return {
        "profile": profile,
        "projects": validated_projects,
        "achievements": validated_achievements,
    }


@app.route("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/access")
def access():
    return send_from_directory(ROOT / "access", "index.html")


@app.route("/admin", methods=["GET"])
def admin():
    if not session.get("admin_authenticated"):
        return redirect(url_for("admin_login"))
    return render_template("admin.html", csrf_token=csrf_token())


@app.route("/setup-admin", methods=["GET", "POST"])
@app.route("/register", methods=["GET", "POST"])
@app.route("/registration.html", methods=["GET", "POST"])
def setup_admin():
    if not is_loopback_request():
        abort(403)
    try:
        credentials = read_admin_credentials()
    except RuntimeError as error:
        abort(500, description=str(error))

    username = os.environ.get("ADMIN_USERNAME", "").strip() or credentials.get("username", "")
    configured = bool(
        username and (credentials.get("password_hash") or os.environ.get("ADMIN_PASSWORD"))
    )
    if configured:
        if request.path in {"/register", "/registration.html"}:
            return render_template(
                "registration.html",
                csrf_token=csrf_token(),
                initial_username=username,
                message=None,
                registration_closed=True,
            )
        return redirect(url_for("admin_login"))

    message = None
    if request.method == "POST":
        if not valid_csrf(request.form.get("csrf_token")):
            abort(400, description="Your setup session expired. Reload the page and try again.")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        password_confirmation = request.form.get("confirm_password", "")

        if not username or len(username) > 120:
            message = "Enter a username between 1 and 120 characters."
        elif len(password) < 8 or len(password) > 128:
            message = "Use a password between 8 and 128 characters; 12 or more is recommended."
        elif password != password_confirmation:
            message = "The passwords do not match."
        else:
            try:
                write_admin_credentials({
                    "username": username,
                    "password_hash": generate_password_hash(password),
                })
            except RuntimeError as error:
                message = str(error)
            else:
                session.clear()
                session["admin_authenticated"] = True
                csrf_token()
                return redirect(url_for("admin"))

    return render_template(
        "registration.html",
        csrf_token=csrf_token(),
        initial_username=os.environ.get("ADMIN_USERNAME", "").strip(),
        message=message,
        registration_closed=False,
    )


@app.route("/login", methods=["GET", "POST"])
@app.route("/admin/login", methods=["GET", "POST"])
@app.route("/loginpage.html", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_authenticated"):
        return redirect(url_for("admin"))

    try:
        credentials = read_admin_credentials()
    except RuntimeError as error:
        credentials = {}
        credentials_error = str(error)
    else:
        credentials_error = None
    username = (
        os.environ.get("ADMIN_USERNAME", "").strip()
        or credentials.get("username", "")
    )
    initial_password = os.environ.get("ADMIN_PASSWORD", "")
    password_hash = credentials.get("password_hash")
    setup_ready = bool(username and (password_hash or initial_password) and not credentials_error)
    message = credentials_error
    if request.method == "POST":
        if not valid_csrf(request.form.get("csrf_token")):
            abort(400, description="Your login session expired. Reload the page and try again.")
        if credentials_error:
            message = credentials_error
        elif not setup_ready:
            message = "Set up the admin account on this computer before logging in."
        else:
            supplied_username = request.form.get("username", "")
            supplied_password = request.form.get("password", "")
            username_matches = constant_time_equal(supplied_username, username)
            password_matches = (
                constant_time_equal(supplied_password, initial_password)
                if initial_password
                else check_password_hash(password_hash, supplied_password)
            )
            if username_matches and password_matches:
                session.clear()
                session["admin_authenticated"] = True
                csrf_token()
                return redirect(url_for("admin"))
            message = "Incorrect username or password."
    return render_template(
        "loginpage.html",
        csrf_token=csrf_token(),
        setup_ready=setup_ready,
        message=message,
    )


@app.post("/admin/logout")
@admin_required
def admin_logout():
    if not valid_csrf(request.form.get("csrf_token")):
        abort(400, description="Your session expired. Reload the page and try again.")
    session.clear()
    return redirect(url_for("admin_login"))


@app.get("/api/content")
def get_content():
    try:
        content = read_content()
    except RuntimeError as error:
        return jsonify(error=str(error)), 500
    return jsonify(content)


@app.get("/api/session")
def get_session_status():
    return jsonify(admin_authenticated=bool(session.get("admin_authenticated")))


@app.get("/content.json")
def static_content():
    return send_from_directory(ROOT, "content.json")


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(error):
    return jsonify(error="Image uploads are limited to 5 MB."), 413


@app.post("/api/uploads")
@admin_required
def upload_image():
    if not valid_csrf(request.headers.get("X-CSRF-Token")):
        return jsonify(error="Your session expired. Reload the admin page and try again."), 400
    if request.form.get("kind") not in {"profile", "project", "certificate"}:
        return jsonify(error="Choose a supported image type."), 400
    image = request.files.get("image")
    if image is None or not image.filename:
        return jsonify(error="Choose an image to upload."), 400

    data = image.stream.read(MAX_UPLOAD_SIZE + 1)
    if len(data) > MAX_UPLOAD_SIZE:
        return jsonify(error="Choose an image smaller than 5 MB."), 413
    extension = image_extension(data)
    if extension is None:
        return jsonify(error="Use a PNG, JPEG, or WebP image file."), 400

    filename = f"{uuid.uuid4().hex}{extension}"
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        (UPLOAD_DIR / filename).write_bytes(data)
    except OSError:
        app.logger.exception("Could not save uploaded image.")
        return jsonify(error="Could not save the image. Check the upload folder permissions."), 500
    return jsonify(url=f"/assets/uploads/{filename}")


@app.put("/api/content")
@admin_required
def update_content():
    if not valid_csrf(request.headers.get("X-CSRF-Token")):
        return jsonify(error="Your session expired. Reload the admin page and try again."), 400
    if request.content_length and request.content_length > MAX_CONTENT_SIZE:
        return jsonify(error="Portfolio text and image references must be under 64 KB."), 413
    try:
        validated = validate_content(request.get_json(silent=True))
    except (TypeError, ValueError) as error:
        return jsonify(error=str(error)), 400

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=CONTENT_FILE.parent,
            prefix=".portfolio-content-",
            suffix=".tmp",
            delete=False,
        ) as content_file:
            json.dump(validated, content_file, ensure_ascii=False, indent=2)
            content_file.write("\n")
            temporary_path = Path(content_file.name)
        os.replace(temporary_path, CONTENT_FILE)
    except OSError:
        app.logger.exception("Could not save portfolio content.")
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        return jsonify(error="Could not save the content file. Check the server's write permissions."), 500
    return jsonify(validated)


@app.route("/css/<path:filename>")
def css(filename):
    return send_from_directory(ROOT / "css", filename)


@app.route("/admin.css")
def admin_stylesheet():
    return send_from_directory(ROOT / "css", "admin.css")


@app.route("/loginpage.css")
def loginpage_stylesheet():
    return send_from_directory(ROOT / "css", "loginpage.css")


@app.route("/registration.css")
def registration_stylesheet():
    return send_from_directory(ROOT / "css", "registration.css")


@app.route("/js/<path:filename>")
def javascript(filename):
    return send_from_directory(ROOT / "js", filename)


@app.route("/assets/<path:filename>")
def assets(filename):
    return send_from_directory(ROOT / "assets", filename)


@app.route("/demos/<project>/")
def project_demo(project):
    if project not in {
        "campus-event-finder",
        "barangay-services-portal",
        "study-buddy-planner",
    }:
        abort(404)
    return send_from_directory(ROOT / "demos" / project, "index.html")


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
