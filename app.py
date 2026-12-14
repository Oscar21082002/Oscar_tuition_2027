import os, re, sqlite3, datetime, uuid
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for, session, flash,
                   g, send_from_directory, abort, jsonify)
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB, UP = os.path.join(BASE, "oscar.db"), os.path.join(BASE, "uploads")
os.makedirs(UP, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "badilisha-ufunguo-huu-kabla-ya-kuweka-mtandaoni")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

ADMIN_PHONE, ADMIN_PASS = "+255634450593", "Oscar08"
INFO = {"jina": "Oscar Tuition Centre", "mahali": "Mpendae, Zanzibar", "oscar": "+255 634 450 593",
        "shamii": "+255 695 265 508", "email": "mattaosama770@gmail.com", "anza": "4 Januari 2027"}
KIDATO = ["Form 1", "Form 2", "Form 3", "Form 4"]
SOMO = ["Hisabati", "Kiswahili", "English", "Physics", "Chemistry", "Biology", "Geography", "History", "Civics"]
SIKU = ["Jumatatu", "Jumanne", "Jumatano", "Alhamisi", "Ijumaa", "Jumamosi", "Jumapili"]
MIEZI = ["Januari", "Februari", "Machi", "Aprili", "Mei", "Juni", "Julai", "Agosti", "Septemba", "Oktoba", "Novemba", "Desemba"]
ROLES = {"mwalimu": "Mwalimu", "mwanafunzi": "Mwanafunzi", "mzazi": "Mzazi", "admin": "Msimamizi"}

SCHEMA = """
create table if not exists users(id integer primary key, name text, phone text unique, pw text, role text,
  dob text, photo text, status text default 'pending', created text);
create table if not exists students(id integer primary key, name text, form text, parent_phone text,
  paid integer default 0, paid_on text, created text);
create table if not exists attendance(id integer primary key, student_id integer, day text, status text,
  unique(student_id, day));
create table if not exists results(id integer primary key, title text, form text, student text, file text, created text);
create table if not exists papers(id integer primary key, title text, form text, subject text, year text, file text, created text);
create table if not exists schedule(id integer primary key, day text, time text, form text, subject text, teacher text);
create table if not exists messages(id integer primary key, user_id integer, body text, created text);
create table if not exists feedback(id integer primary key, name text, message text, created text);
create table if not exists leaders(id integer primary key, name text, title text, photo text);
"""


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()


def init_db():
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    if not c.execute("select 1 from users where phone=?", (ADMIN_PHONE,)).fetchone():
        c.execute("insert into users(name,phone,pw,role,status,created) values(?,?,?,?,?,?)",
                  ("Oscar (Msimamizi)", ADMIN_PHONE, generate_password_hash(ADMIN_PASS), "admin", "approved", now()))
    c.commit()
    c.close()


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def norm_phone(p):
    p = re.sub(r"[\s\-]", "", p or "")
    if re.fullmatch(r"0\d{9}", p):
        p = "+255" + p[1:]
    return p if re.fullmatch(r"\+255\d{9}", p) else None


def age_of(dob):
    try:
        b = datetime.date.fromisoformat(dob)
    except (TypeError, ValueError):
        return ""
    t = datetime.date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


app.jinja_env.filters["age"] = age_of


def save_file(fl, exts):
    if not fl or not fl.filename or "." not in fl.filename:
        return None
    ext = fl.filename.rsplit(".", 1)[-1].lower()
    if ext not in exts:
        return None
    name = f"{uuid.uuid4().hex}.{ext}"
    fl.save(os.path.join(UP, name))
    return name


@app.before_request
def load_user():
    g.user = None
    if session.get("uid"):
        g.user = db().execute("select * from users where id=? and status='approved'", (session["uid"],)).fetchone()


@app.context_processor
def inject():
    return dict(INFO=INFO, KIDATO=KIDATO, SOMO=SOMO, SIKU=SIKU, ROLES=ROLES, user=g.get("user"),
                is_admin=bool(g.get("user") and g.user["role"] == "admin"), year=datetime.date.today().year)


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not g.user:
            flash("Tafadhali ingia kwanza kwa namba ya simu na nenosiri.")
            return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return w


def admin_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if g.user["role"] != "admin":
            abort(403)
        return f(*a, **k)
    return w


# ---------- Kurasa za wazi ----------
@app.route("/")
def home():
    return render_template("home.html")


@app.route("/kuhusu")
def about():
    return render_template("about.html")


@app.route("/uongozi")
def leaders():
    d = db()
    return render_template("leaders.html", leaders=d.execute("select * from leaders order by id").fetchall(),
                           teachers=d.execute("select * from users where role='mwalimu' and status='approved' order by name").fetchall())


@app.route("/ujumbe", methods=["GET", "POST"])
def feedback():
    d = db()
    if request.method == "POST" and request.form.get("message", "").strip():
        name = request.form.get("name", "").strip() or (g.user["name"] if g.user else "Mgeni")
        d.execute("insert into feedback(name,message,created) values(?,?,?)", (name, request.form["message"].strip(), now()))
        d.commit()
        flash("Asante! Ujumbe wako umepokelewa.")
        return redirect(url_for("feedback"))
    rows = d.execute("select * from feedback order by id desc limit 40").fetchall() if g.user and g.user["role"] == "admin" else []
    return render_template("feedback.html", rows=rows)


@app.route("/picha/<name>")
def picha(name):
    if not name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        abort(404)
    return send_from_directory(UP, name)


@app.route("/pdf/<name>")
@login_required
def pdf(name):
    if not name.lower().endswith(".pdf"):
        abort(404)
    return send_from_directory(UP, name, as_attachment=request.args.get("pakua") == "1")


# ---------- Akaunti ----------
@app.route("/jiunge", methods=["GET", "POST"])
def join():
    if request.method == "POST":
        f = request.form
        phone = norm_phone(f.get("phone"))
        try:
            dob = f"{int(f['mwaka'])}-{int(f['mwezi']):02d}-{int(f['siku']):02d}"
            if age_of(dob) == "" or age_of(dob) < 0:
                raise ValueError
        except Exception:
            dob = None
        photo = save_file(request.files.get("photo"), {"png", "jpg", "jpeg", "webp"})
        err = (not f.get("name", "").strip() and "Andika jina lako kamili.") or \
              (f.get("role") not in ("mwalimu", "mwanafunzi", "mzazi") and "Chagua unajiunga kama nani.") or \
              (not phone and "Namba ya simu iwe katika mfumo +255XXXXXXXXX.") or \
              (not dob and "Tarehe ya kuzaliwa si sahihi.") or \
              (len(f.get("pw", "")) < 6 and "Nenosiri liwe na herufi 6 au zaidi.") or \
              (f.get("pw") != f.get("pw2") and "Nenosiri hazilingani.") or \
              (not photo and "Weka picha yako (PNG, JPG au WEBP).")
        if not err and db().execute("select 1 from users where phone=?", (phone,)).fetchone():
            err = "Namba hii ya simu imeshasajiliwa."
        if err:
            flash(err)
            return render_template("join.html", f=f, **date_opts())
        db().execute("insert into users(name,phone,pw,role,dob,photo,status,created) values(?,?,?,?,?,?,'pending',?)",
                     (f["name"].strip(), phone, generate_password_hash(f["pw"]), f["role"], dob, photo, now()))
        db().commit()
        return render_template("join_done.html", name=f["name"])
    return render_template("join.html", f={}, **date_opts())


def date_opts():
    return dict(siku=range(1, 32), miezi=MIEZI, miaka=range(datetime.date.today().year, 1939, -1))


@app.route("/ingia", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        phone = norm_phone(request.form.get("phone"))
        u = db().execute("select * from users where phone=?", (phone,)).fetchone() if phone else None
        if not u or not check_password_hash(u["pw"], request.form.get("pw", "")):
            flash("Namba ya simu au nenosiri si sahihi.")
        elif u["status"] == "pending":
            flash("Akaunti yako bado inasubiri kukubaliwa na msimamizi.")
        elif u["status"] == "rejected":
            flash("Samahani, ombi lako la kujiunga halikukubaliwa. Wasiliana nasi kwa msaada.")
        else:
            session["uid"] = u["id"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") else url_for("home"))
    return render_template("login.html")


@app.route("/toka")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/akaunti", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        if not check_password_hash(g.user["pw"], request.form["old"]):
            flash("Nenosiri la sasa si sahihi.")
        elif len(request.form["new"]) < 6:
            flash("Nenosiri jipya liwe na herufi 6 au zaidi.")
        else:
            db().execute("update users set pw=? where id=?", (generate_password_hash(request.form["new"]), g.user["id"]))
            db().commit()
            flash("Nenosiri limebadilishwa.")
    return render_template("account.html")


# ---------- Maudhui kwa walioingia (admin anapakia) ----------
def listing(table, tpl, order, extra=""):
    f = request.args.get("form", "")
    rows = db().execute(f"select * from {table}" + (" where form=?" if f else "") + f" order by {order}", (f,) if f else ()).fetchall()
    return render_template(tpl, rows=rows, f=f)


@app.route("/matokeo", methods=["GET", "POST"])
@login_required
def results():
    if request.method == "POST":
        return upload("results", ("title", "form", "student"))
    return listing("results", "results.html", "id desc")


@app.route("/past-papers", methods=["GET", "POST"])
@login_required
def papers():
    if request.method == "POST":
        return upload("papers", ("title", "form", "subject", "year"))
    return listing("papers", "papers.html", "year desc, id desc")


def upload(table, fields):
    if g.user["role"] != "admin":
        abort(403)
    name = save_file(request.files.get("file"), {"pdf"})
    if not name:
        flash("Chagua faili la PDF.")
    else:
        vals = [request.form.get(k, "").strip() for k in fields]
        db().execute(f"insert into {table}({','.join(fields)},file,created) values({','.join('?' * len(fields))},?,?)", (*vals, name, now()))
        db().commit()
        flash("Faili limepakiwa.")
    return redirect(request.path)


@app.route("/ratiba", methods=["GET", "POST"])
@login_required
def schedule():
    d = db()
    if request.method == "POST":
        if g.user["role"] != "admin":
            abort(403)
        d.execute("insert into schedule(day,time,form,subject,teacher) values(?,?,?,?,?)",
                  tuple(request.form.get(k, "").strip() for k in ("day", "time", "form", "subject", "teacher")))
        d.commit()
        return redirect(url_for("schedule"))
    rows = d.execute("select * from schedule").fetchall()
    by = {s: sorted([r for r in rows if r["day"] == s], key=lambda r: r["time"]) for s in SIKU}
    return render_template("schedule.html", by=by)


@app.route("/uongozi/ongeza", methods=["POST"])
@admin_required
def leader_add():
    d = db()
    d.execute("insert into leaders(name,title,photo) values(?,?,?)", (request.form["name"].strip(), request.form["title"].strip(),
              save_file(request.files.get("photo"), {"png", "jpg", "jpeg", "webp"})))
    d.commit()
    return redirect(url_for("leaders"))


# ---------- Chat Zone ----------
@app.route("/chat")
@login_required
def chat():
    return render_template("chat.html")


@app.route("/chat/ujumbe")
@login_required
def chat_list():
    after = request.args.get("after", 0, type=int)
    q = "select m.id,m.body,m.created,u.name,u.role,u.photo,u.id as uid from messages m join users u on u.id=m.user_id "
    if after:
        rows = db().execute(q + "where m.id>? order by m.id limit 100", (after,)).fetchall()
    else:
        rows = db().execute(q + "order by m.id desc limit 60").fetchall()[::-1]
    return jsonify([dict(r) for r in rows])


@app.route("/chat/tuma", methods=["POST"])
@login_required
def chat_send():
    body = (request.form.get("body") or "").strip()[:500]
    if body:
        db().execute("insert into messages(user_id,body,created) values(?,?,?)", (g.user["id"], body, now()))
        db().commit()
    return jsonify(ok=True)


# ---------- Msimamizi ----------
@app.route("/admin")
@admin_required
def admin():
    d = db()
    c = lambda q: d.execute(q).fetchone()[0]
    stats = dict(subiri=c("select count(*) from users where status='pending'"), watumiaji=c("select count(*) from users where status='approved'"),
                 wanafunzi=c("select count(*) from students"), hawajalipa=c("select count(*) from students where paid=0"))
    return render_template("admin_dash.html", stats=stats,
                           pending=d.execute("select * from users where status='pending' order by id").fetchall())


@app.route("/admin/watumiaji")
@admin_required
def admin_users():
    s = request.args.get("status", "")
    rows = db().execute("select * from users" + (" where status=?" if s else "") + " order by id desc", (s,) if s else ()).fetchall()
    return render_template("admin_users.html", rows=rows, s=s)


@app.route("/admin/mtumiaji/<int:i>/<act>", methods=["POST"])
@admin_required
def user_action(i, act):
    if act not in ("kubali", "kataa"):
        abort(404)
    db().execute("update users set status=? where id=? and role!='admin'", ("approved" if act == "kubali" else "rejected", i))
    db().commit()
    return redirect(request.referrer or url_for("admin"))


@app.route("/admin/wasimamizi", methods=["GET", "POST"])
@admin_required
def admin_admins():
    d = db()
    if request.method == "POST":
        phone, name, pw = norm_phone(request.form.get("phone")), request.form.get("name", "").strip(), request.form.get("pw", "")
        u = d.execute("select * from users where phone=?", (phone,)).fetchone() if phone else None
        if not phone:
            flash("Namba iwe katika mfumo +255XXXXXXXXX.")
        elif u:
            d.execute("update users set role='admin', status='approved' where id=?", (u["id"],))
            flash(f"{u['name']} sasa ni msimamizi.")
        elif not name or len(pw) < 6:
            flash("Mtu huyu hana akaunti. Andika jina na nenosiri (herufi 6+) ili kumuundia.")
        else:
            d.execute("insert into users(name,phone,pw,role,status,created) values(?,?,?,'admin','approved',?)",
                      (name, phone, generate_password_hash(pw), now()))
            flash("Msimamizi mpya ameongezwa.")
        d.commit()
        return redirect(url_for("admin_admins"))
    return render_template("admin_admins.html", rows=d.execute("select * from users where role='admin' order by id").fetchall(), main=ADMIN_PHONE)


@app.route("/admin/wanafunzi", methods=["GET", "POST"])
@admin_required
def admin_students():
    d = db()
    if request.method == "POST":
        d.execute("insert into students(name,form,parent_phone,created) values(?,?,?,?)",
                  (request.form["name"].strip(), request.form["form"], request.form.get("parent_phone", "").strip(), now()))
        d.commit()
        return redirect(url_for("admin_students", form=request.form["form"]))
    f, p = request.args.get("form", ""), request.args.get("paid", "")
    cond, args = [], []
    if f:
        cond.append("form=?"); args.append(f)
    if p in ("0", "1"):
        cond.append("paid=?"); args.append(int(p))
    rows = d.execute("select * from students" + (" where " + " and ".join(cond) if cond else "") + " order by form, name", args).fetchall()
    return render_template("admin_students.html", rows=rows, f=f, p=p)


@app.route("/admin/ada/<int:i>", methods=["POST"])
@admin_required
def toggle_fee(i):
    db().execute("update students set paid=1-paid, paid_on=? where id=?", (datetime.date.today().isoformat(), i))
    db().commit()
    return redirect(request.referrer or url_for("admin_students"))


@app.route("/admin/mahudhurio", methods=["GET", "POST"])
@admin_required
def admin_attendance():
    d = db()
    day = request.values.get("tarehe") or datetime.date.today().isoformat()
    form = request.values.get("form", "")
    sts = d.execute("select * from students" + (" where form=?" if form else "") + " order by name", (form,) if form else ()).fetchall()
    if request.method == "POST" and request.form.get("save"):
        for s in sts:
            v = request.form.get(f"s_{s['id']}")
            if v in ("present", "absent", "excuse"):
                d.execute("insert into attendance(student_id,day,status) values(?,?,?) on conflict(student_id,day) do update set status=excluded.status",
                          (s["id"], day, v))
        d.commit()
        flash("Mahudhurio yamehifadhiwa.")
        return redirect(url_for("admin_attendance", tarehe=day, form=form))
    cur = {r["student_id"]: r["status"] for r in d.execute("select student_id,status from attendance where day=?", (day,))}
    cnt = {k: sum(1 for v in cur.values() if v == k) for k in ("present", "absent", "excuse")}
    return render_template("admin_attendance.html", sts=sts, cur=cur, day=day, form=form, cnt=cnt)


@app.route("/futa/<table>/<int:i>", methods=["POST"])
@admin_required
def delete(table, i):
    if table not in ("students", "users", "results", "papers", "schedule", "feedback", "leaders", "messages"):
        abort(404)
    d = db()
    if table == "users" and d.execute("select 1 from users where id=? and (phone=? or id=?)", (i, ADMIN_PHONE, g.user["id"])).fetchone():
        flash("Huwezi kumfuta msimamizi mkuu au wewe mwenyewe.")
        return redirect(request.referrer or url_for("admin"))
    col = {"results": "file", "papers": "file", "leaders": "photo", "users": "photo"}.get(table)
    if col:
        r = d.execute(f"select {col} from {table} where id=?", (i,)).fetchone()
        if r and r[0] and os.path.exists(os.path.join(UP, r[0])):
            os.remove(os.path.join(UP, r[0]))
    if table == "students":
        d.execute("delete from attendance where student_id=?", (i,))
    if table == "users":
        d.execute("delete from messages where user_id=?", (i,))
    d.execute(f"delete from {table} where id=?", (i,))
    d.commit()
    return redirect(request.referrer or url_for("admin"))


init_db()
if __name__ == "__main__":
    app.run(debug=True)
