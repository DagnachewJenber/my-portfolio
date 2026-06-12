# UPDATE THESE TWO PATHS AT THE TOP OF YOUR APP.PY FILE:
DATABASE = "/opt/render/project/src/data_disk/database.db"
UPLOAD_FOLDER = "/opt/render/project/src/data_disk/static/uploads"

from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os

app = Flask(__name__)
app.secret_key = "secure_production_level_secret_key_12345"
DATABASE = "database.db"

# --- Image Upload Configurations ---
UPLOAD_FOLDER = os.path.join('static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
# Limit maximum file upload size to 2 Megabytes to protect server space
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- Database Initialization Engine ---

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS site_settings (
                user_id INTEGER,
                key TEXT,
                value TEXT,
                PRIMARY KEY (user_id, key),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.commit()

# --- Helper Functions ---

def load_user_site(user_id):
    with get_db() as conn:
        rows = conn.execute("SELECT key, value FROM site_settings WHERE user_id = ?", (user_id,)).fetchall()
    
    if not rows:
        defaults = {
            "title": "My Portfolio",
            "bio": "Welcome to my custom landing page!",
            "bg_color": "#ffffff",
            "text_color": "#2d3748",
            "button_text": "Contact Me",
            "profile_image": "" # Empty by default until they upload one
        }
        with get_db() as conn:
            for k, v in defaults.items():
                conn.execute("INSERT OR REPLACE INTO site_settings (user_id, key, value) VALUES (?, ?, ?)", (user_id, k, v))
            conn.commit()
        return defaults
        
    return {row["key"]: row["value"] for row in rows}

# --- Authentication Web Routes ---

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username").strip().lower()
        password = request.form.get("password")
        
        if not username or not password:
            flash("All fields are required!", "error")
            return redirect(url_for("signup"))
            
        hashed_password = generate_password_hash(password)
        try:
            with get_db() as conn:
                conn.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, hashed_password))
                conn.commit()
            flash("Account created! Please sign in below.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That username is already taken!", "error")
    return render_template("signup.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username").strip().lower()
        password = request.form.get("password")
        
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid username or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# --- Upgraded Core App Builder Routes ---

@app.route("/")
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    site_data = load_user_site(session["user_id"])
    return render_template("dashboard.html", settings=site_data, username=session["username"])

@app.route("/save-property", methods=["POST"])
def save_property():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    key = request.form.get("key") # This now comes from our clean dropdown select element
    value = request.form.get("value").strip()
    
    if key and value:
        with get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO site_settings (user_id, key, value) VALUES (?, ?, ?)", 
                         (session["user_id"], key, value))
            conn.commit()
        flash(f"Updated '{key}' successfully!", "success")
    return redirect(url_for("dashboard"))

@app.route("/upload-image", methods=["POST"])
def upload_image():
    """Handles parsing and saving incoming profile picture file attachments."""
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    if 'image_file' not in request.files:
        flash('No file detected in submission form.', 'error')
        return redirect(url_for('dashboard'))
        
    file = request.files['image_file']
    if file.filename == '':
        flash('No selected file.', 'error')
        return redirect(url_for('dashboard'))
        
    if file and allowed_file(file.filename):
        # Prefix the filename with user_id to prevent users from overwriting each other's files
        filename = secure_filename(f"user_{session['user_id']}_{file.filename}")
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        # Save the web accessible route URL path directly into our configuration engine
        web_url_path = f"/static/uploads/{filename}"
        with get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO site_settings (user_id, key, value) VALUES (?, 'profile_image', ?)", 
                         (session["user_id"], web_url_path))
            conn.commit()
            
        flash('Profile image uploaded and applied successfully!', 'success')
    else:
        flash('Invalid file type! Allowed extension types: PNG, JPG, JPEG, GIF', 'error')
        
    return redirect(url_for('dashboard'))

@app.route("/site/<username>")
def view_public_site(username):
    username = username.lower()
    with get_db() as conn:
        user = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if not user:
        return "<h1>404 Page Not Found</h1>", 404
    site_data = load_user_site(user["id"])
    return render_template("public_site.html", settings=site_data, username=username)

if __name__ == "__main__":
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    if not os.path.exists(DATABASE):
        init_db()
    app.run(debug=True)

