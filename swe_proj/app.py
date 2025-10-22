from flask import Flask, render_template, redirect, url_for, flash, request, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from supabase import create_client, Client
import os
import uuid

# ------------------ SUPABASE CONFIG ------------------ #
SUPABASE_URL = "https://wjgtktrobwbrymfrtdvh.supabase.co"  # Replace with your Supabase project URL
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6IndqZ3RrdHJvYndicnltZnJ0ZHZoIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NjExMjQ5MTgsImV4cCI6MjA3NjcwMDkxOH0.pp3e__xuiJ7C0nN-ijVHuW3Cq_E_8nQ1fw3x5E2MydU"  # Replace with your anon key
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# ------------------ FLASK CONFIG ------------------ #
app = Flask(__name__)
app.secret_key = "your_secret_key_here"
app.config["UPLOAD_FOLDER"] = "static/uploads"
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# ------------------ HELPER ------------------ #
def get_current_user():
    return session.get("user")

# ------------------ ROUTES ------------------ #

@app.route("/")
def index():
    return render_template("index.html")

@app.context_processor
def inject_user():
    """Makes `current_user` available in all templates like before."""
    return {'current_user': session.get('user')}
# -------- REGISTER -------- #
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        user_type = request.form["user_type"]

        # Check if user exists
        existing_user = supabase.table("users").select("*").eq("email", email).execute()
        if existing_user.data:
            flash("Email already registered", "danger")
            return redirect(url_for("register"))

        hashed_pw = generate_password_hash(password)
        supabase.table("users").insert({
            "email": email,
            "password": hashed_pw,
            "role": user_type
        }).execute()

        flash("Account created successfully! Please login.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


# -------- LOGIN -------- #
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        user = supabase.table("users").select("*").eq("email", email).execute()

        if not user.data:
            flash("Invalid credentials", "danger")
            return redirect(url_for("login"))

        user = user.data[0]
        if not check_password_hash(user["password"], password):
            flash("Invalid credentials", "danger")
            return redirect(url_for("login"))

        session["user"] = user
        flash("Logged in successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


# -------- LOGOUT -------- #
@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("Logged out successfully!", "info")
    return redirect(url_for("index"))


# -------- DASHBOARD -------- #
@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    if user["role"] == "recruiter":
        jobs = supabase.table("jobs").select("*").execute().data
        my_jobs = [j for j in jobs if j.get("recruiter_id") == user["id"]]
        return render_template("recruiter_dashboard.html", jobs=my_jobs)

    # Applicant side
    profile_data = supabase.table("applicants").select("*").eq("user_id", user["id"]).execute().data
    profile = profile_data[0] if profile_data else None

    company_filter = request.args.get("company", "").strip()
    role_filter = request.args.get("role", "").strip()
    skill_filter = request.args.get("skill", "").strip()

    query = supabase.table("jobs").select("*")

    if company_filter:
        query = query.ilike("company", f"%{company_filter}%")
    if role_filter:
        query = query.ilike("title", f"%{role_filter}%")
    if skill_filter:
        query = query.ilike("skills_required", f"%{skill_filter}%")

    jobs = query.execute().data

    return render_template(
        "applicant_dashboard.html",
        profile=profile,
        jobs=jobs,
        company_filter=company_filter,
        role_filter=role_filter,
        skill_filter=skill_filter
    )


# -------- APPLICANT PROFILE -------- #
import os
import uuid
from werkzeug.utils import secure_filename

@app.route("/applicant/profile", methods=["GET", "POST"])
def applicant_profile():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    if request.method == "POST":
        name = request.form["name"]
        qualification = request.form["qualification"]
        experience = request.form["experience"]
        skills = request.form["skills"]
        cv = request.files.get("cv")

        cv_url = None

        if cv and cv.filename:
            filename = secure_filename(cv.filename)
            unique_name = f"{uuid.uuid4()}_{filename}"
            temp_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
            cv.save(temp_path)

            try:
                with open(temp_path, "rb") as f:
                    # ✅ Use correct path format
                    file_path = f"{user['id']}/{unique_name}"
                    result = supabase.storage.from_("cvs").upload(file_path, f)

                # ✅ Get the public URL
                cv_url = supabase.storage.from_("cvs").get_public_url(file_path)

                print("✅ Uploaded successfully:", cv_url)

            except Exception as e:
                print("❌ Upload failed:", e)
                flash(f"Storage upload failed: {str(e)}", "danger")
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)

        # ✅ Check if user already has a profile
        existing = supabase.table("applicants").select("id").eq("user_id", user["id"]).execute()

        if existing.data:
            # Update existing record
            update_data = {
                "name": name,
                "qualification": qualification,
                "experience": experience,
                "skills": skills,
            }
            if cv_url:
                update_data["cv_filename"] = cv_url

            supabase.table("applicants").update(update_data).eq("user_id", user["id"]).execute()
        else:
            # Create new record
            supabase.table("applicants").insert({
                "user_id": user["id"],
                "name": name,
                "qualification": qualification,
                "experience": experience,
                "skills": skills,
                "cv_filename": cv_url,
            }).execute()

        flash("Profile updated successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("applicant_profile.html")


@app.route("/recruiter/job/<job_id>/applicants")
def view_applicants(job_id):
    user = get_current_user()
    if not user or user["role"] != "recruiter":
        flash("Unauthorized access.", "danger")
        return redirect(url_for("dashboard"))

    # Get applications for this job
    applications = (
        supabase.table("applications")
        .select("*")
        .eq("job_id", job_id)
        .execute()
        .data
    )

    applicant_profiles = []
    for app in applications:
        profile = (
            supabase.table("applicants")
            .select("*")
            .eq("id", app["applicant_id"])
            .execute()
            .data
        )
        if profile:
            applicant_profiles.append(profile[0])

    return render_template("view_applicants.html", applicants=applicant_profiles)


@app.route("/apply/<job_id>", methods=["POST"])
def apply_job(job_id):
    user = get_current_user()
    if not user:
        flash("Please login to apply for a job.", "warning")
        return redirect(url_for("login"))

    # Check if the user has a profile
    profile_data = (
        supabase.table("applicants")
        .select("*")
        .eq("user_id", user["id"])
        .execute()
        .data
    )
    if not profile_data:
        flash("Please complete your profile before applying.", "warning")
        return redirect(url_for("applicant_profile"))

    applicant = profile_data[0]

    # Check if already applied
    existing = (
        supabase.table("applications")
        .select("*")
        .eq("job_id", job_id)
        .eq("user_id", user["id"])
        .execute()
    )
    if existing.data:
        flash("You have already applied for this job.", "info")
        return redirect(url_for("dashboard"))

    # Insert the new application
    supabase.table("applications").insert({
        "job_id": job_id,  # UUID stays string
        "applicant_id": applicant["id"],
        "user_id": user["id"]
    }).execute()

    flash("Application submitted successfully!", "success")
    return redirect(url_for("dashboard"))




# -------- RECRUITER JOB POST -------- #
@app.route("/recruiter/post-job", methods=["GET", "POST"])
def post_job():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    if user["role"] != "recruiter":
        flash("Unauthorized access", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        title = request.form["title"]
        company = request.form["company"]
        description = request.form["description"]
        skills_required = request.form["skills_required"]
        experience_required = request.form["experience_required"]
        location = request.form["location"]

        supabase.table("jobs").insert({
            "recruiter_id": user["id"],
            "title": title,
            "company": company,
            "description": description,
            "skills_required": skills_required,
            "experience_required": experience_required,
            "location": location
        }).execute()

        flash("Job posted successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("post_job.html")





# ------------------ MAIN ------------------ #
if __name__ == "__main__":
    app.run(debug=True)
