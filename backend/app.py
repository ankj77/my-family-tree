import json
import os
import re
from datetime import datetime, timedelta, timezone

import pymysql
from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

from backend import db
from family_tree import auth, kinship, links, naming, rules, views
from family_tree.permissions import RANK, Access
from family_tree.rules import RuleError, display

SESSION_COOKIE = "ft_session"
SESSION_DAYS = 30
LOCK_AFTER = 5
LOCK_MINUTES = 15
TEMP_LOGIN_MINUTES = (5, 10, 15)
UNUSED_TEMP_LOGIN_HOURS = 24
CHANGE_LOG_BATCH = 500
CHANGE_LOG_SCAN_MAX = 5000
WRITE_METHODS = ("POST", "PATCH", "DELETE")
GUEST_PREFIX = "guest:"
DUMMY_HASH = "pbkdf2_sha256$200000$d8e709509b359ebae9b0587035ee4238$5b559c05ce4a45f434d9532f086df0e8e7943db549b71005cdf351362ed4bb4f"

app = Flask(__name__)


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def allowed_origin():
    return os.environ.get("ALLOWED_ORIGIN", "https://jainparivar.online")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def conn():
    if "conn" not in g:
        g.conn = db.connect()
    return g.conn


@app.teardown_appcontext
def _close(_exc):
    connection = g.pop("conn", None)
    if connection is not None:
        try:
            connection.rollback()
        finally:
            connection.close()


@app.errorhandler(Exception)
def _error(e):
    if isinstance(e, ApiError):
        return jsonify(error=e.message), e.status
    if isinstance(e, RuleError):
        return jsonify(error=str(e)), 409
    if isinstance(e, pymysql.err.IntegrityError):
        return jsonify(error="That change clashes with data already saved"), 409
    if isinstance(e, HTTPException):
        return jsonify(error=e.description), e.code
    app.logger.exception(e)
    return jsonify(error="Something went wrong on the server"), 500


@app.before_request
def _guard():
    if request.method == "OPTIONS":
        return app.response_class(status=204)
    if request.method in WRITE_METHODS:
        if request.headers.get("Origin") != allowed_origin():
            raise ApiError(403, "Requests must come from %s" % allowed_origin())
        if request.method != "DELETE" and not request.is_json:
            raise ApiError(415, "Send JSON")
    return None


@app.after_request
def _cors(response):
    if request.headers.get("Origin") == allowed_origin():
        response.headers["Access-Control-Allow-Origin"] = allowed_origin()
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        response.headers["Vary"] = "Origin"
    return response


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "Send a JSON object")
    return data


def _dump(value):
    return None if value is None else json.dumps(value, ensure_ascii=False, default=str)


def log(cur, actor, person_id, action, before=None, after=None):
    cur.execute(
        "INSERT INTO change_log (actor_id, person_id, action, before_json, after_json) VALUES (%s, %s, %s, %s, %s)",
        (actor, person_id, action, _dump(before), _dump(after)),
    )


def drop_empty_families(cur):
    cur.execute("SELECT f.id, f.name, f.village_id FROM families f LEFT JOIN people p ON p.family_id = f.id "
                "WHERE p.id IS NULL")
    for family in cur.fetchall():
        cur.execute("DELETE FROM role_grants WHERE scope IN ('family', 'viewer') AND scope_id=%s", (family["id"],))
        cur.execute("DELETE FROM families WHERE id=%s", (family["id"],))
        log(cur, "system", None, "family_remove", family, None)


def commit_checked(cur):
    drop_empty_families(cur)
    graph, _ = db.load_graph(cur)
    rules.check(graph)
    conn().commit()


def name_of(graph, pid):
    return display(graph.people[pid]) if pid in graph.people else pid


def current_person():
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(401, "Please log in")
    cur = conn().cursor()
    cur.execute("SELECT person_id FROM sessions WHERE token_hash=%s AND expires_at > %s",
                (auth.token_hash(token), now()))
    row = cur.fetchone()
    if row is not None:
        return row["person_id"]
    cur.execute("SELECT username FROM guest_sessions WHERE token_hash=%s AND expires_at > %s",
                (auth.token_hash(token), now()))
    row = cur.fetchone()
    if row is None:
        raise ApiError(401, "Please log in")
    return GUEST_PREFIX + row["username"]


def is_guest(actor):
    return actor.startswith(GUEST_PREFIX)


def guest_row(actor):
    cur = conn().cursor()
    cur.execute("SELECT username, expires_at, temp_minutes, scope, family_id FROM guest_logins WHERE username=%s",
                (actor[len(GUEST_PREFIX):],))
    return cur.fetchone() or {"username": actor[len(GUEST_PREFIX):], "expires_at": None, "temp_minutes": None,
                              "scope": "family", "family_id": None}


def guest_me_json(actor):
    row = guest_row(actor)
    return {"id": None, "name": "Guest", "name_hi": None, "username": row["username"], "roles": [],
            "is_admin": False, "is_global": False, "home_family": row["family_id"], "guest": True,
            "login_ends": login_ends(row)}


def login_ends(row):
    if not row or row["temp_minutes"] or row["expires_at"] is None:
        return None
    return row["expires_at"].isoformat()


def context():
    actor = current_person()
    graph, grants = db.load_graph(conn().cursor())
    return actor, graph, Access(graph, grants, actor, guest_row(actor) if is_guest(actor) else None)


def me_json(pid):
    cur = conn().cursor()
    graph, grants = db.load_graph(cur)
    access = Access(graph, grants, pid)
    cur.execute("SELECT username, expires_at, temp_minutes FROM accounts WHERE person_id=%s", (pid,))
    account = cur.fetchone()
    row = graph.people[pid]
    return {
        "id": pid,
        "name": row.get("name"),
        "name_hi": row.get("name_hi"),
        "username": account["username"],
        "login_ends": login_ends(account),
        "roles": [{"id": g["id"], "scope": g["scope"], "scope_id": g["scope_id"]} for g in access.mine],
        "is_admin": access.is_admin(),
        "is_global": access.is_global,
        "home_family": graph.blood_family(pid),
    }


def _set_cookie(response, token, max_age):
    response.set_cookie(
        SESSION_COOKIE, token, max_age=max_age, path="/", httponly=True, samesite="Lax",
        secure=os.environ.get("COOKIE_SECURE", "1") == "1",
        domain=os.environ.get("COOKIE_DOMAIN") or None,
    )


@app.post("/login")
def login():
    data = body()
    username = str(data.get("username") or "").strip().lower()
    password = str(data.get("password") or "")
    cur = conn().cursor()
    purge_expired_accounts(cur)
    purge_expired_guests(cur)
    table, key, sessions = "accounts", "person_id", "sessions"
    cur.execute("SELECT person_id AS who, password_hash, failed_logins, locked_until, expires_at, temp_minutes "
                "FROM accounts WHERE username=%s", (username,))
    account = cur.fetchone()
    if account is None:
        table, key, sessions = "guest_logins", "username", "guest_sessions"
        cur.execute("SELECT username AS who, password_hash, failed_logins, locked_until, expires_at, temp_minutes "
                    "FROM guest_logins WHERE username=%s", (username,))
        account = cur.fetchone()
    if account is None:
        auth.check_hash(password, DUMMY_HASH)
        raise ApiError(401, "Wrong username or password")
    if account["locked_until"] and account["locked_until"] > now():
        raise ApiError(429, "Too many wrong passwords. Try again in %d minutes." % LOCK_MINUTES)
    who = account["who"]
    if not auth.check_hash(password, account["password_hash"]):
        cur.execute("UPDATE %s SET failed_logins = failed_logins + 1 WHERE %s=%%s" % (table, key), (who,))
        cur.execute("SELECT failed_logins FROM %s WHERE %s=%%s" % (table, key), (who,))
        if cur.fetchone()["failed_logins"] >= LOCK_AFTER:
            cur.execute("UPDATE %s SET locked_until=%%s, failed_logins=0 WHERE %s=%%s" % (table, key),
                        (now() + timedelta(minutes=LOCK_MINUTES), who))
        conn().commit()
        raise ApiError(401, "Wrong username or password")
    token = auth.new_token()
    cur.execute("UPDATE %s SET failed_logins=0, locked_until=NULL WHERE %s=%%s" % (table, key), (who,))
    cur.execute("DELETE FROM sessions WHERE expires_at < %s", (now(),))
    cur.execute("DELETE FROM guest_sessions WHERE expires_at < %s", (now(),))
    if account["temp_minutes"]:
        account["expires_at"] = now() + timedelta(minutes=account["temp_minutes"])
        cur.execute("UPDATE %s SET expires_at=%%s, temp_minutes=NULL WHERE %s=%%s" % (table, key),
                    (account["expires_at"], who))
    ends = min(now() + timedelta(days=SESSION_DAYS), account["expires_at"] or datetime.max)
    cur.execute("INSERT INTO %s (token_hash, %s, expires_at) VALUES (%%s, %%s, %%s)" % (sessions, key),
                (auth.token_hash(token), who, ends))
    if table == "accounts":
        log(cur, who, who, "login")
    else:
        log(cur, GUEST_PREFIX + who, None, "login")
    conn().commit()
    response = jsonify(me_json(who) if table == "accounts" else guest_me_json(GUEST_PREFIX + who))
    _set_cookie(response, token, int((ends - now()).total_seconds()))
    return response


@app.post("/logout")
def logout():
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        cur = conn().cursor()
        cur.execute("SELECT person_id FROM sessions WHERE token_hash=%s", (auth.token_hash(token),))
        row = cur.fetchone()
        cur.execute("SELECT username FROM guest_sessions WHERE token_hash=%s", (auth.token_hash(token),))
        guest = cur.fetchone()
        if row:
            log(cur, row["person_id"], row["person_id"], "logout")
        elif guest:
            log(cur, GUEST_PREFIX + guest["username"], None, "logout")
        cur.execute("DELETE FROM sessions WHERE token_hash=%s", (auth.token_hash(token),))
        cur.execute("DELETE FROM guest_sessions WHERE token_hash=%s", (auth.token_hash(token),))
        conn().commit()
    response = jsonify(status="logged out")
    _set_cookie(response, "", 0)
    return response


@app.get("/me")
def me():
    actor = current_person()
    return jsonify(guest_me_json(actor) if is_guest(actor) else me_json(actor))


@app.post("/me/password")
def change_password():
    actor = current_person()
    if is_guest(actor):
        raise ApiError(403, "A guest login cannot change its password")
    data = body()
    old, new = str(data.get("old") or ""), str(data.get("new") or "")
    cur = conn().cursor()
    cur.execute("SELECT password_hash FROM accounts WHERE person_id=%s", (actor,))
    if not auth.check_hash(old, cur.fetchone()["password_hash"]):
        raise ApiError(403, "The old password is wrong")
    if not auth.valid_password(new):
        raise RuleError("The new password must be exactly %d digits" % auth.PASSWORD_LENGTH)
    current = auth.token_hash(request.cookies.get(SESSION_COOKIE))
    cur.execute("UPDATE accounts SET password_hash=%s WHERE person_id=%s", (auth.make_hash(new), actor))
    cur.execute("DELETE FROM sessions WHERE person_id=%s AND token_hash<>%s", (actor, current))
    log(cur, actor, actor, "password_change")
    conn().commit()
    return jsonify(status="changed")


def person_extras(graph, access, pending, pid):
    mode = access.delete_mode(pid)
    blocker = rules.delete_blocker(graph, pid) if mode else None
    can_edit = access.can_edit(pid)
    row = graph.people[pid]
    return {
        "family_id": row.get("family_id"),
        "can_edit": can_edit,
        "can_move": access.is_admin_over(pid),
        "can_name_tree": can_name_tree(graph, access, pid),
        "names_tree": graph.families.get(row.get("family_id"), {}).get("known_as_id") == pid,
        "can_add_father": can_edit and not row.get("father_id") and graph.tree_parent(pid) is None,
        "can_delete": mode if mode and not blocker else False,
        "delete_reason": blocker,
        "delete_pending": pid in pending,
        "links": [link for link in views.family_links(graph, pid) if access.can_read_family(link["family_id"])],
        "parent_families": parent_families(graph, access, pid),
        "edit": {k: row.get(k) for k in rules.EDIT_FIELDS + rules.LINK_FIELDS} if can_edit else None,
    }


def parent_families(graph, access, pid):
    out = {}
    for key in ("father_id", "mother_id"):
        parent = graph.people[pid].get(key)
        family = graph.people[parent].get("family_id") if parent in graph.people else None
        if family is not None and access.can_read_family(family):
            out[key[:-3]] = {"id": parent, "family_id": family}
    return out


def require_known(fields, keys):
    for key in keys:
        if not fields.get(key):
            raise RuleError(rules.REQUIRED[key])


def clean_person_fields(graph, data, allowed):
    fields = rules.clean_fields(data, allowed)
    village = fields.get("origin_village_id")
    if village is not None and village not in graph.villages:
        raise ApiError(404, "No such village: %s" % village)
    return fields


@app.get("/villages")
def list_villages():
    _, graph, access = context()
    readable = access.readable_families()
    out = []
    for village in graph.villages.values():
        families = [
            {"id": f["id"], "name": f["name"], "root_person_id": graph.roots[f["id"]],
             "root_name": name_of(graph, graph.roots[f["id"]]), "known_name": known_name(graph, f),
             "nickname": f.get("nickname")}
            for f in graph.families.values() if f["village_id"] == village["id"] and f["id"] in readable
        ]
        people_from = sum(1 for pid, row in graph.people.items()
                          if row.get("origin_village_id") == village["id"] and access.can_read_person(pid))
        out.append(dict(village, families=families, people_from=people_from))
    return jsonify(out)


def known_name(graph, family):
    pid = family.get("known_as_id")
    return name_of(graph, pid) if pid in graph.people else None


def can_name_tree(graph, access, pid):
    family_id = graph.people[pid].get("family_id")
    return family_id in graph.families and (access.is_global or family_id in access.admin_families())


def clean_nickname(value):
    nickname = " ".join(str(value or "").split()) or None
    if nickname is not None and len(nickname) > 100:
        raise RuleError("The nickname is longer than 100 characters")
    return nickname


@app.patch("/families/<family_id>")
def update_family(family_id):
    actor, graph, access = context()
    if family_id not in graph.families:
        raise ApiError(404, "No such family")
    if not (access.is_global or family_id in access.admin_families()):
        raise ApiError(403, "You cannot rename the %s family tree" % graph.families[family_id]["name"])
    data = body()
    change = {}
    if "known_as_id" in data:
        pid = data["known_as_id"] or None
        if pid is not None and graph.people.get(pid, {}).get("family_id") != family_id:
            raise RuleError("Only someone born in this family can be its known person")
        change["known_as_id"] = pid
    if "nickname" in data:
        change["nickname"] = clean_nickname(data["nickname"])
    if not change:
        raise RuleError("Send known_as_id or nickname")
    family = graph.families[family_id]
    before = {k: family.get(k) for k in change}
    cur = conn().cursor()
    cur.execute("UPDATE families SET %s WHERE id=%%s" % ", ".join("%s=%%s" % k for k in change),
                list(change.values()) + [family_id])
    who = change.get("known_as_id") or family.get("known_as_id")
    log(cur, actor, who, "family_known_as", dict(before, family_id=family_id), dict(change, family_id=family_id))
    conn().commit()
    return jsonify(dict(change, id=family_id))


@app.get("/people")
def list_people():
    _, graph, access = context()
    return jsonify([
        {"id": pid, "name": row.get("name"), "name_hi": row.get("name_hi"), "gender": row.get("gender"),
         "life": row.get("life"), "family_id": row.get("family_id"), "home_family": graph.home_family(pid),
         "has_account": pid in graph.account_ids}
        for pid, row in graph.people.items() if access.can_read_person(pid)
    ])


def member_graph():
    actor, graph, _ = context()
    if is_guest(actor):
        raise ApiError(403, "Guest logins cannot see links")
    return actor, graph


def link_person(graph, pid):
    row = graph.people[pid]
    village = links.birth_village(graph, pid) or graph.village_of(pid)
    return {"id": pid, "name": row.get("name"), "name_hi": row.get("name_hi"), "gender": row.get("gender"),
            "life": row.get("life"), "relation": links.relation_words(graph, pid), "home_family": graph.home_family(pid),
            "village_id": village,
            "village": graph.villages[village]["name"] if village in graph.villages else None}


def known_person(graph, pid):
    if pid not in graph.people:
        raise ApiError(404, "No such person")
    return pid


def known_village(graph, vid):
    if vid not in graph.villages:
        raise ApiError(404, "No such village")
    return vid


def village_ref(graph, vid):
    return {"village_id": vid, "village": graph.villages[vid]["name"]}


def couple_json(graph, couple):
    return {"husband": link_person(graph, couple[0]), "wife": link_person(graph, couple[1])}


@app.get("/directory")
def directory():
    _, graph = member_graph()
    return jsonify([link_person(graph, pid) for pid in sorted(graph.people)])


@app.get("/links/people")
def link_people():
    _, graph = member_graph()
    a = known_person(graph, request.args.get("a"))
    b = known_person(graph, request.args.get("b"))
    steps = links.person_path(graph, a, b)
    if steps is None:
        return jsonify({"found": False, "steps": [], "segments": [], "summary": kinship.describe(None)})
    return jsonify({"found": True, "steps": [dict(link_person(graph, s["id"]), rel=s["rel"]) for s in steps],
                    "segments": links.segments(steps), "summary": kinship.describe(steps)})


@app.get("/links/tree")
def link_tree():
    actor, graph = member_graph()
    a = known_person(graph, request.args.get("a"))
    if request.args.get("v"):
        steps = links.path_to_village(graph, a, known_village(graph, request.args.get("v")))
    else:
        steps = links.person_path(graph, a, known_person(graph, request.args.get("b")))
    if steps is None:
        return jsonify({"found": False, "steps": [], "summary": kinship.describe(None)})
    people = [graph.people[s["id"]] for s in steps]
    return jsonify({
        "found": True,
        "steps": [link_person(graph, s["id"]) for s in steps],
        "summary": kinship.describe(steps),
        "tree": {"id": "__link__", "hidden": True, "name": None, "name_hi": None, "spouses": [],
                 "placeholder": None, "child_groups": [], "children": links.chain_cards(graph, steps)},
        "edges": links.chain_edges(graph, steps),
        "unlinked": [],
        "counts": {"total": len(people), "generations": 0, "uncertain": 0, "needs_parent": 0,
                   "male": sum(p.get("gender") == "male" for p in people),
                   "female": sum(p.get("gender") == "female" for p in people)},
    })


@app.get("/links/person-village")
def link_person_village():
    _, graph = member_graph()
    a = known_person(graph, request.args.get("a"))
    vid = known_village(graph, request.args.get("v"))
    return jsonify([dict(link_person(graph, steps[-1]["id"]), summary=kinship.describe(steps), steps=len(steps) - 1)
                    for steps in links.paths_to_village(graph, a, vid)])


@app.get("/villages/<vid>/people")
def village_people(vid):
    _, graph, access = context()
    known_village(graph, vid)
    return jsonify(links.village_cards(graph, vid, access.can_read_person))


@app.get("/villages/<vid>/links")
def village_link_list(vid):
    _, graph = member_graph()
    known_village(graph, vid)
    return jsonify([dict(village_ref(graph, row["village_id"]), marriages=row["marriages"])
                    for row in links.village_links(graph, vid)])


@app.get("/links/villages")
def link_villages():
    _, graph = member_graph()
    pair = links.village_pair(graph, known_village(graph, request.args.get("a")),
                              known_village(graph, request.args.get("b")))
    chain = pair["chain"] and [
        {"from": village_ref(graph, hop["from"]), "to": village_ref(graph, hop["to"]),
         "couple": couple_json(graph, hop["couple"])} for hop in pair["chain"]]
    return jsonify({"couples": [couple_json(graph, c) for c in pair["couples"]], "chain": chain})


@app.get("/families/<family_id>/tree")
def family_tree(family_id):
    actor, graph, access = context()
    if family_id not in graph.families:
        raise ApiError(404, "No such family")
    if not access.can_read_family(family_id):
        raise ApiError(403, "You cannot see the %s family tree" % graph.families[family_id]["name"])
    cur = conn().cursor()
    cur.execute("SELECT person_id FROM delete_requests WHERE status='pending'")
    pending = {r["person_id"] for r in cur.fetchall()}
    data = views.family_json(graph, family_id, lambda pid: person_extras(graph, access, pending, pid))
    family = graph.families[family_id]
    data["family"].update(known_name=known_name(graph, family), nickname=family.get("nickname"),
                          can_name=access.is_global or family_id in access.admin_families())
    if is_guest(actor):
        for card in [data["tree"]] + data["unlinked"]:
            hide_private(card)
    return jsonify(data)


def hide_private(card):
    card.pop("address", None)
    card.pop("note", None)
    for other in card.get("spouses", []) + card.get("children", []):
        hide_private(other)


def child_links(graph, parent_id):
    parent = graph.people[parent_id]
    spouse = graph.spouse.get(parent_id)
    wives = {w for _, w in graph.marriages}
    is_mother = parent_id in wives or (spouse is None and parent.get("gender") == "female")
    if is_mother:
        links = {"mother_id": parent_id, "father_id": spouse}
    else:
        links = {"father_id": parent_id, "mother_id": spouse}
    father = graph.people.get(links["father_id"])
    links["family_id"] = father.get("family_id") if father else graph.home_family(parent_id)
    return links


@app.post("/people")
def create_person():
    actor, graph, access = context()
    data = dict(body())
    kind = data.pop("as", None)
    if kind == "child":
        anchor = data.pop("parent_id", None)
    elif kind == "spouse":
        anchor = data.pop("spouse_id", None)
    else:
        raise ApiError(400, 'Say "as": "child" or "as": "spouse"')
    if anchor not in graph.people:
        raise ApiError(404, "No such person")
    if not access.can_edit(anchor):
        raise ApiError(403, "You cannot edit %s" % name_of(graph, anchor))
    allowed = rules.EDIT_FIELDS + (("family_id",) if kind == "spouse" else ())
    fields = clean_person_fields(graph, data, allowed)
    require_known(fields, ("gender", "life") if kind == "child" else ("life",))
    if kind == "child":
        fields.update(child_links(graph, anchor))
    else:
        if anchor in graph.spouse:
            raise RuleError("%s already has a spouse: %s" % (name_of(graph, anchor), name_of(graph, graph.spouse[anchor])))
        if fields.get("family_id") is not None and fields["family_id"] not in graph.families:
            raise ApiError(404, "No such family")
        if fields.get("family_id") is not None:
            fields["status"] = "needs-parent"
        anchor_gender = graph.people[anchor].get("gender")
        if not fields.get("gender"):
            fields["gender"] = {"male": "female", "female": "male"}.get(anchor_gender)
        if fields.get("gender") is None or fields["gender"] == anchor_gender:
            raise RuleError("Choose the spouse's gender; husband and wife must differ")
    pid = naming.slug(fields.get("name") or fields.get("name_hi") or "", set(graph.people))
    fields.update(id=pid, updated_by=actor)
    cur = conn().cursor()
    db.insert_rows(cur, "people", [fields])
    if kind == "spouse":
        husband, wife = (pid, anchor) if fields["gender"] == "male" else (anchor, pid)
        db.insert_rows(cur, "marriages", [{"husband_id": husband, "wife_id": wife}])
        cur.execute("UPDATE people SET mother_id=%s WHERE father_id=%s AND mother_id IS NULL", (wife, husband))
        cur.execute("UPDATE people SET father_id=%s WHERE mother_id=%s AND father_id IS NULL", (husband, wife))
    log(cur, actor, pid, "create", None, fields)
    commit_checked(cur)
    return jsonify(id=pid), 201


@app.post("/people/<pid>/father")
def add_father(pid):
    actor, graph, access = context()
    if pid not in graph.people:
        raise ApiError(404, "No such person")
    if not access.can_edit(pid):
        raise ApiError(403, "You cannot edit %s" % name_of(graph, pid))
    child = graph.people[pid]
    if child.get("father_id"):
        raise RuleError("%s already has a father" % name_of(graph, pid))
    if graph.tree_parent(pid) is not None:
        raise RuleError("%s is linked through the mother; add the father as her husband" % name_of(graph, pid))
    fields = clean_person_fields(graph, body(), rules.EDIT_FIELDS)
    cur = conn().cursor()
    family_id = child.get("family_id")
    if family_id is None:
        village_id = child.get("origin_village_id")
        if village_id is None:
            raise RuleError("Set the home village of %s first; the new family needs a village" % name_of(graph, pid))
        name = graph.villages[village_id]["name"]
        family_id = naming.slug(name, set(graph.families), fallback="family")
        db.insert_rows(cur, "families", [{"id": family_id, "village_id": village_id, "name": name}])
        log(cur, actor, None, "family_create", None, {"family": family_id, "name": name, "village": village_id})
    require_known(fields, ("life",))
    father = naming.slug(fields.get("name") or fields.get("name_hi") or "", set(graph.people))
    fields.update(id=father, gender="male", family_id=family_id, status=child.get("status"), updated_by=actor)
    db.insert_rows(cur, "people", [fields])
    log(cur, actor, father, "create", None, fields)
    change = {"father_id": father, "family_id": family_id, "status": None}
    cur.execute("UPDATE people SET father_id=%s, family_id=%s, status=%s, updated_by=%s WHERE id=%s",
                (father, family_id, None, actor, pid))
    log(cur, actor, pid, "update", {k: child.get(k) for k in change}, change)
    commit_checked(cur)
    return jsonify(id=father, family_id=family_id), 201


@app.patch("/people/<pid>")
def update_person(pid):
    actor, graph, access = context()
    if pid not in graph.people:
        raise ApiError(404, "No such person")
    if not access.can_edit(pid):
        raise ApiError(403, "You cannot edit %s" % name_of(graph, pid))
    data = body()
    if set(data) & set(rules.LINK_FIELDS) and not access.is_admin_over(pid):
        raise ApiError(403, "Only an admin can move a person to other parents or another family")
    fields = clean_person_fields(graph, data, rules.EDIT_FIELDS + rules.LINK_FIELDS)
    for key in ("father_id", "mother_id"):
        if fields.get(key) is not None and fields[key] not in graph.people:
            raise ApiError(404, "No such person: %s" % fields[key])
    if fields.get("family_id") is not None and fields["family_id"] not in graph.families:
        raise ApiError(404, "No such family")
    for key in ("father_id", "mother_id"):
        if fields.get(key) is not None and not access.is_admin_over(fields[key]):
            raise ApiError(403, "You cannot move %s under %s" % (name_of(graph, pid), name_of(graph, fields[key])))
    family_id = fields.get("family_id")
    if family_id is not None and not (access.is_global or family_id in access.admin_families()):
        raise ApiError(403, "You cannot move people into the %s family" % graph.families[family_id]["name"])
    if not fields:
        return jsonify(id=pid)
    before = {k: graph.people[pid].get(k) for k in fields}
    assignments = ", ".join("%s=%%s" % k for k in fields)
    cur = conn().cursor()
    cur.execute("UPDATE people SET %s, updated_by=%%s WHERE id=%%s" % assignments,
                list(fields.values()) + [actor, pid])
    log(cur, actor, pid, "update", before, fields)
    commit_checked(cur)
    return jsonify(id=pid)


def is_last_global(grants, pid):
    return {g["person_id"] for g in grants if g["scope"] == "global"} == {pid}


def require_can_remove_roles(graph, access, pid):
    if not all(access.can_grant(g["scope"], g["scope_id"]) for g in access.grants if g["person_id"] == pid):
        raise ApiError(403, "%s holds a role you cannot remove" % name_of(graph, pid))


def delete_guard(graph, access, pid):
    require_can_remove_roles(graph, access, pid)
    if access.rank_of(pid) > 0 and not access.can_manage_account(pid):
        raise ApiError(403, "%s holds a role you cannot remove" % name_of(graph, pid))
    if is_last_global(access.grants, pid):
        raise RuleError("%s is the only global admin; make someone else global admin first" % name_of(graph, pid))


def delete_person(cur, graph, actor, pid, action):
    log(cur, actor, pid, action, graph.people[pid], None)
    cur.execute("DELETE FROM people WHERE id=%s", (pid,))


@app.delete("/people/<pid>")
def remove_person(pid):
    actor, graph, access = context()
    if pid not in graph.people:
        raise ApiError(404, "No such person")
    mode = access.delete_mode(pid)
    if mode is None:
        raise ApiError(403, "You cannot delete %s" % name_of(graph, pid))
    delete_guard(graph, access, pid)
    blocker = rules.delete_blocker(graph, pid)
    if blocker:
        raise RuleError(blocker)
    cur = conn().cursor()
    if mode == "request":
        cur.execute("SELECT id FROM delete_requests WHERE person_id=%s AND status='pending'", (pid,))
        if cur.fetchone() is None:
            cur.execute("INSERT INTO delete_requests (person_id, requested_by) VALUES (%s, %s)", (pid, actor))
            log(cur, actor, pid, "delete_request")
        conn().commit()
        return jsonify(status="requested"), 202
    delete_person(cur, graph, actor, pid, "delete")
    commit_checked(cur)
    return jsonify(status="deleted")


@app.get("/delete-requests")
def list_delete_requests():
    _, graph, access = context()
    if not access.is_global:
        raise ApiError(403, "Only global admins decide delete requests")
    cur = conn().cursor()
    cur.execute("SELECT id, person_id, requested_by, created_at FROM delete_requests "
                "WHERE status='pending' ORDER BY created_at, id")
    return jsonify([
        {"id": r["id"], "person_id": r["person_id"], "person": name_of(graph, r["person_id"]),
         "requested_by": name_of(graph, r["requested_by"]), "created_at": r["created_at"].isoformat()}
        for r in cur.fetchall()
    ])


@app.post("/delete-requests/<int:request_id>/<decision>")
def decide_delete(request_id, decision):
    if decision not in ("approve", "reject"):
        raise ApiError(404, "Not found")
    actor, graph, access = context()
    cur = conn().cursor()
    cur.execute("SELECT person_id FROM delete_requests WHERE id=%s AND status='pending'", (request_id,))
    row = cur.fetchone()
    if row is None:
        raise ApiError(404, "No such pending request")
    pid = row["person_id"]
    if not access.is_global:
        raise ApiError(403, "Only global admins decide delete requests")
    if decision == "approve":
        delete_guard(graph, access, pid)
    if decision == "reject":
        cur.execute("UPDATE delete_requests SET status='rejected', decided_by=%s, decided_at=%s WHERE id=%s",
                    (actor, now(), request_id))
        log(cur, actor, pid, "delete_reject")
        conn().commit()
        return jsonify(status="rejected")
    blocker = rules.delete_blocker(graph, pid)
    if blocker:
        raise RuleError(blocker)
    delete_person(cur, graph, actor, pid, "delete_approve")
    commit_checked(cur)
    return jsonify(status="deleted")


USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")


def clean_username(value):
    name = str(value or "").strip().lower()
    if not USERNAME_RE.match(name):
        raise RuleError("A username needs 3 to 64 letters, digits, dots, dashes or underscores")
    return name


def usernames(cur):
    cur.execute("SELECT person_id, username FROM accounts")
    return {r["person_id"]: r["username"] for r in cur.fetchall()}


def guest_usernames(cur):
    cur.execute("SELECT username FROM guest_logins")
    return {r["username"] for r in cur.fetchall()}


def temporary_password(data):
    password = str(data.get("password") or "") or auth.new_password()
    if not auth.valid_password(password):
        raise RuleError("The password must be exactly %d digits" % auth.PASSWORD_LENGTH)
    return password


def temporary_minutes(data):
    minutes = data.get("minutes", TEMP_LOGIN_MINUTES[0])
    if minutes not in TEMP_LOGIN_MINUTES:
        raise RuleError("A temporary login lasts %s minutes" % " or ".join(map(str, TEMP_LOGIN_MINUTES)))
    return minutes


def temp_status(row):
    if row["temp_minutes"]:
        return {"unused_minutes": row["temp_minutes"]}
    return {"ends": row["expires_at"].isoformat()}


def unused_deadline():
    return now() + timedelta(hours=UNUSED_TEMP_LOGIN_HOURS)


def purge_expired_guests(cur):
    cur.execute("DELETE FROM guest_logins WHERE expires_at <= %s", (now(),))
    conn().commit()


def require_global(access):
    if not access.is_global:
        raise ApiError(403, "Only a global admin can manage guest logins")


@app.get("/guests")
def list_guests():
    cur = conn().cursor()
    purge_expired_guests(cur)
    _, _, access = context()
    require_global(access)
    _, graph, _ = context()
    cur.execute("SELECT username, expires_at, temp_minutes, scope, family_id FROM guest_logins ORDER BY expires_at")
    return jsonify([dict(temp_status(r), username=r["username"], scope=r["scope"],
                         covers=family_label(graph, r["family_id"]) if r["scope"] == "family" else "All families")
                    for r in cur.fetchall()])


@app.post("/guests")
def create_guest():
    actor, graph, access = context()
    require_global(access)
    data = body()
    scope = data.get("scope", "family")
    if scope not in ("family", "reader"):
        raise RuleError("A guest is a family reader or a global reader")
    family_id = data.get("family_id") if scope == "family" else None
    if scope == "family" and family_id not in graph.families:
        raise RuleError("Choose the family this guest can see")
    cur = conn().cursor()
    purge_expired_guests(cur)
    taken = set(usernames(cur).values()) | guest_usernames(cur)
    if data.get("username"):
        username = clean_username(data["username"])
        if username in taken:
            raise RuleError("The username %s is taken" % username)
    else:
        username = naming.username("guest", taken)
    minutes = temporary_minutes(data)
    password = temporary_password(data)
    db.insert_rows(cur, "guest_logins", [{"username": username, "password_hash": auth.make_hash(password),
                                         "expires_at": unused_deadline(), "temp_minutes": minutes,
                                         "scope": scope, "family_id": family_id, "created_by": actor}])
    log(cur, actor, None, "guest_create", None,
        {"username": username, "minutes": minutes, "scope": scope, "family_id": family_id})
    conn().commit()
    return jsonify(username=username, password=password, minutes=minutes, unused_hours=UNUSED_TEMP_LOGIN_HOURS), 201


@app.delete("/guests/<username>")
def delete_guest(username):
    actor, _, access = context()
    require_global(access)
    cur = conn().cursor()
    cur.execute("DELETE FROM guest_logins WHERE username=%s", (username,))
    log(cur, actor, None, "guest_delete", {"username": username}, None)
    conn().commit()
    return jsonify(status="deleted")


def require_admin(access):
    if not access.is_admin():
        raise ApiError(403, "Only admins can do this")


def manageable(graph, access, pid):
    if pid not in graph.account_ids:
        raise ApiError(404, "%s has no login" % name_of(graph, pid))
    if not access.can_manage_account(pid):
        raise ApiError(403, "You cannot manage %s's login" % name_of(graph, pid))


def purge_expired_accounts(cur):
    cur.execute("SELECT person_id FROM accounts WHERE expires_at IS NOT NULL AND expires_at <= %s", (now(),))
    for row in cur.fetchall():
        cur.execute("DELETE FROM accounts WHERE person_id=%s", (row["person_id"],))
        log(cur, row["person_id"], row["person_id"], "temporary_login_ended")
    conn().commit()


@app.get("/accounts")
def list_accounts():
    cur = conn().cursor()
    purge_expired_accounts(cur)
    _, graph, access = context()
    require_admin(access)
    names = usernames(cur)
    cur.execute("SELECT person_id, expires_at, temp_minutes FROM accounts WHERE expires_at IS NOT NULL")
    temporary = {r["person_id"]: temp_status(r) for r in cur.fetchall()}
    return jsonify([
        {"person_id": pid, "name": row.get("name"), "name_hi": row.get("name_hi"),
         "family_id": graph.blood_family(pid), "username": names.get(pid), "temporary": temporary.get(pid),
         "relation": views.relation_text(graph, pid),
         "roles": [role_text(graph, g) for g in access.grants if g["person_id"] == pid],
         "can_manage": access.can_manage_account(pid)}
        for pid, row in graph.people.items()
        if (row.get("life") == "living" or pid in names) and access.is_admin_over(pid)
    ])


@app.post("/accounts")
def create_account():
    actor, graph, access = context()
    data = body()
    pid = data.get("person_id")
    if pid not in graph.people:
        raise ApiError(404, "No such person")
    if not access.can_manage_account(pid):
        raise ApiError(403, "You cannot make a login for %s" % name_of(graph, pid))
    if pid in graph.account_ids:
        raise RuleError("%s already has a login" % name_of(graph, pid))
    if graph.people[pid].get("life") != "living":
        raise RuleError("Only living people get a login; mark %s as living first" % name_of(graph, pid))
    cur = conn().cursor()
    taken = set(usernames(cur).values()) | guest_usernames(cur)
    temporary = data.get("temporary") is True
    prefix = "t-" if temporary else ""
    username = clean_username(data["username"]) if data.get("username") else naming.username(name_of(graph, pid), taken, prefix)
    if username in taken:
        raise RuleError("The username %s is taken" % username)
    minutes = temporary_minutes(data) if temporary else None
    password = temporary_password(data) if temporary else auth.new_password()
    expires_at = unused_deadline() if temporary else None
    db.insert_rows(cur, "accounts", [{"person_id": pid, "username": username, "password_hash": auth.make_hash(password),
                                      "expires_at": expires_at, "temp_minutes": minutes}])
    log(cur, actor, pid, "account_create", None, {"username": username, "temporary": temporary})
    if graph.blood_family(pid) is not None:
        give_family_admin(cur, actor, pid, graph.blood_family(pid))
    commit_checked(cur)
    out = {"username": username, "password": password}
    if temporary:
        out["minutes"] = minutes
        out["unused_hours"] = UNUSED_TEMP_LOGIN_HOURS
    return jsonify(out), 201


def give_family_admin(cur, actor, pid, family_id):
    cur.execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES (%s, 'family', %s)", (pid, family_id))
    log(cur, actor, pid, "role_grant", None, {"scope": "family", "scope_id": family_id})


@app.patch("/accounts/<pid>")
def rename_account(pid):
    actor, graph, access = context()
    manageable(graph, access, pid)
    username = clean_username(body().get("username"))
    cur = conn().cursor()
    names = usernames(cur)
    if username in (set(names.values()) | guest_usernames(cur)) - {names[pid]}:
        raise RuleError("The username %s is taken" % username)
    cur.execute("UPDATE accounts SET username=%s WHERE person_id=%s", (username, pid))
    log(cur, actor, pid, "account_rename", {"username": names[pid]}, {"username": username})
    conn().commit()
    return jsonify(username=username)


@app.post("/accounts/<pid>/password")
def reset_password(pid):
    actor, graph, access = context()
    manageable(graph, access, pid)
    if pid == actor:
        raise RuleError("Use Change password for your own login")
    password = auth.new_password()
    cur = conn().cursor()
    cur.execute("UPDATE accounts SET password_hash=%s, failed_logins=0, locked_until=NULL WHERE person_id=%s",
                (auth.make_hash(password), pid))
    cur.execute("DELETE FROM sessions WHERE person_id=%s", (pid,))
    log(cur, actor, pid, "password_reset")
    conn().commit()
    return jsonify(username=usernames(cur)[pid], password=password)


@app.delete("/accounts/<pid>")
def delete_account(pid):
    actor, graph, access = context()
    manageable(graph, access, pid)
    require_can_remove_roles(graph, access, pid)
    if is_last_global(access.grants, pid):
        raise RuleError("%s is the only global admin; make someone else global admin first" % name_of(graph, pid))
    cur = conn().cursor()
    cur.execute("DELETE FROM accounts WHERE person_id=%s", (pid,))
    log(cur, actor, pid, "account_delete")
    conn().commit()
    return jsonify(status="deleted")


def family_label(graph, family_id):
    family = graph.families.get(family_id)
    if family is None:
        return family_id
    known = known_name(graph, family)
    label = family.get("nickname") or ("★ " + known if known else name_of(graph, graph.roots[family_id]))
    return "%s · %s" % (family["name"], label)


ROLE_NAMES = {"global": "Global admin", "family": "Family admin", "reader": "Global reader",
              "viewer": "Can also view"}


def role_text(graph, grant):
    if grant["scope"] in ("family", "viewer"):
        return "%s (%s)" % (ROLE_NAMES[grant["scope"]], scope_name(graph, grant))
    return ROLE_NAMES[grant["scope"]]


def scope_name(graph, grant):
    if grant["scope"] in ("family", "viewer"):
        return family_label(graph, grant["scope_id"])
    if grant["scope"] == "reader":
        return "All families (read only)"
    return "Everything"


@app.get("/role-grants")
def list_grants():
    _, graph, access = context()
    require_admin(access)
    return jsonify([
        {"id": g["id"], "person_id": g["person_id"], "person": name_of(graph, g["person_id"]),
         "scope": g["scope"], "scope_id": g["scope_id"], "scope_name": scope_name(graph, g)}
        for g in access.grants
    ])


@app.post("/role-grants")
def create_grant():
    actor, graph, access = context()
    data = body()
    pid, scope = data.get("person_id"), data.get("scope")
    scope_id = "" if scope in ("global", "reader") else str(data.get("scope_id") or "")
    if scope not in RANK:
        raise RuleError("scope must be global, family, viewer or reader")
    if pid not in graph.people:
        raise ApiError(404, "No such person")
    if pid not in graph.account_ids:
        raise RuleError("%s needs a login before getting a role" % name_of(graph, pid))
    if scope in ("family", "viewer") and scope_id not in graph.families:
        raise ApiError(404, "No such family")
    if not access.can_manage_account(pid):
        raise ApiError(403, "You cannot give roles to %s" % name_of(graph, pid))
    if not access.can_grant(scope, scope_id):
        raise ApiError(403, "You cannot give that role")
    if any(g["person_id"] == pid and g["scope"] == scope and g["scope_id"] == scope_id for g in access.grants):
        raise RuleError("%s already has that role" % name_of(graph, pid))
    cur = conn().cursor()
    cur.execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES (%s, %s, %s)", (pid, scope, scope_id))
    grant_id = cur.lastrowid
    log(cur, actor, pid, "role_grant", None, {"scope": scope, "scope_id": scope_id})
    conn().commit()
    return jsonify(id=grant_id), 201


@app.delete("/role-grants/<int:grant_id>")
def delete_grant(grant_id):
    actor, graph, access = context()
    grant = next((g for g in access.grants if g["id"] == grant_id), None)
    if grant is None:
        raise ApiError(404, "No such role")
    if not access.can_manage_account(grant["person_id"]):
        raise ApiError(403, "You cannot change %s's roles" % name_of(graph, grant["person_id"]))
    if not access.can_grant(grant["scope"], grant["scope_id"]):
        raise ApiError(403, "You cannot remove that role")
    if grant["scope"] == "global" and is_last_global(access.grants, grant["person_id"]):
        raise RuleError("This is the only global admin; make someone else global admin first")
    cur = conn().cursor()
    cur.execute("DELETE FROM role_grants WHERE id=%s", (grant_id,))
    log(cur, actor, grant["person_id"], "role_revoke", {"scope": grant["scope"], "scope_id": grant["scope_id"]}, None)
    conn().commit()
    return jsonify(status="removed")


def required_text(data, key, label):
    value = str(data.get(key) or "").strip()
    if not value:
        raise RuleError("%s is required" % label)
    if len(value) > 200:
        raise RuleError("%s is longer than 200 characters" % label)
    return value


def same_place(a, b):
    return "".join(a.lower().split()) == "".join(b.lower().split())


@app.post("/villages")
def create_village():
    actor, graph, access = context()
    if not any(g["scope"] in ("global", "family") for g in access.mine):
        raise ApiError(403, "Only people who can edit the tree can add villages")
    vid, made = find_or_add_village(conn().cursor(), actor, graph, body())
    if not made:
        return jsonify(id=vid, existing=True)
    conn().commit()
    return jsonify(id=vid), 201


def find_or_add_village(cur, actor, graph, data):
    name = required_text(data, "name", "Village name")
    state = required_text(data, "state", "State")
    same = [v for v in graph.villages.values() if same_place(v["name"], name)]
    if same:
        return same[0]["id"], False
    district = str(data.get("district") or "").strip()
    if len(district) > 200:
        raise RuleError("District is longer than 200 characters")
    extra = {"district": district or None, "state": state}
    vid = naming.slug(name, set(graph.villages), fallback="village")
    db.insert_rows(cur, "villages", [dict(extra, id=vid, name=name)])
    log(cur, actor, None, "village_create", None, dict(extra, id=vid, name=name))
    return vid, True


@app.post("/families")
def create_family():
    actor, graph, access = context()
    if not access.is_global:
        raise ApiError(403, "Only a global admin can start a new village tree")
    data = body()
    root = clean_person_fields(graph, {"name": data.get("root_name"), "gender": "male", "life": "deceased"},
                               rules.EDIT_FIELDS)
    if not root.get("name"):
        raise RuleError("Enter the name of the eldest ancestor")
    cur = conn().cursor()
    vid, _ = find_or_add_village(cur, actor, graph, data)
    cur.execute("SELECT name FROM villages WHERE id=%s", (vid,))
    name = cur.fetchone()["name"]
    family_id = naming.slug(name, set(graph.families), fallback="family")
    db.insert_rows(cur, "families", [{"id": family_id, "village_id": vid, "name": name,
                                       "nickname": clean_nickname(data.get("nickname"))}])
    log(cur, actor, None, "family_create", None, {"family": family_id, "name": name, "village": vid})
    pid = naming.slug(root["name"], set(graph.people))
    root.update(id=pid, family_id=family_id, origin_village_id=vid, updated_by=actor)
    db.insert_rows(cur, "people", [root])
    log(cur, actor, pid, "create", None, root)
    commit_checked(cur)
    return jsonify(family_id=family_id, root_id=pid), 201


@app.post("/me/family")
def create_own_family():
    actor, graph, access = context()
    if is_guest(actor):
        raise ApiError(403, "A guest cannot start a family tree")
    if graph.blood_family(actor) is not None:
        raise RuleError("You are already in the %s family tree" % graph.families[graph.blood_family(actor)]["name"])
    cur = conn().cursor()
    data = body()
    vid, _ = find_or_add_village(cur, actor, graph, data)
    cur.execute("SELECT name FROM villages WHERE id=%s", (vid,))
    name = cur.fetchone()["name"]
    family_id = naming.slug(name, set(graph.families), fallback="family")
    db.insert_rows(cur, "families", [{"id": family_id, "village_id": vid, "name": name,
                                       "nickname": clean_nickname(data.get("nickname"))}])
    log(cur, actor, None, "family_create", None, {"family": family_id, "name": name, "village": vid})
    change = {"family_id": family_id, "origin_village_id": vid}
    cur.execute("UPDATE people SET family_id=%s, origin_village_id=%s, updated_by=%s WHERE id=%s",
                (family_id, vid, actor, actor))
    log(cur, actor, actor, "update", {k: graph.people[actor].get(k) for k in change}, change)
    give_family_admin(cur, actor, actor, family_id)
    commit_checked(cur)
    return jsonify(family_id=family_id), 201


def village_for_global(vid):
    actor, graph, access = context()
    if not access.is_global:
        raise ApiError(403, "Only a global admin can change villages")
    if vid not in graph.villages:
        raise ApiError(404, "No such village")
    return actor, graph


@app.patch("/villages/<vid>")
def update_village(vid):
    actor, graph = village_for_global(vid)
    data = body()
    name = required_text(data, "name", "Village name")
    state = required_text(data, "state", "State")
    if any(same_place(v["name"], name) for v in graph.villages.values() if v["id"] != vid):
        raise RuleError("A village called %s already exists" % name)
    district = str(data.get("district") or "").strip()
    if len(district) > 200:
        raise RuleError("District is longer than 200 characters")
    change = {"name": name, "district": district or None, "state": state}
    before = {k: graph.villages[vid].get(k) for k in change}
    cur = conn().cursor()
    cur.execute("UPDATE villages SET name=%s, district=%s, state=%s WHERE id=%s", (name, district or None, state, vid))
    cur.execute("UPDATE families SET name=%s WHERE village_id=%s AND name=%s", (name, vid, before["name"]))
    log(cur, actor, None, "village_update", dict(before, id=vid), dict(change, id=vid))
    conn().commit()
    return jsonify(id=vid)


@app.delete("/villages/<vid>")
def delete_village(vid):
    actor, graph = village_for_global(vid)
    village = graph.villages[vid]
    if any(f["village_id"] == vid for f in graph.families.values()):
        raise RuleError("%s still has a family tree; move or remove its people first" % village["name"])
    from_here = [name_of(graph, pid) for pid, row in graph.people.items() if row.get("origin_village_id") == vid]
    if from_here:
        raise RuleError("%s is the home village of %s; change theirs first" % (village["name"], ", ".join(from_here[:5])))
    cur = conn().cursor()
    cur.execute("DELETE FROM villages WHERE id=%s", (vid,))
    log(cur, actor, None, "village_delete", village, None)
    conn().commit()
    return jsonify(status="deleted")


def _loads(value):
    return json.loads(value) if isinstance(value, str) else value


def change_visible(graph, access, row):
    if access.is_global:
        return True
    if row["person_id"] in graph.people:
        return access.is_admin_over(row["person_id"])
    for snapshot in (_loads(row["before_json"]), _loads(row["after_json"])):
        family_id = (snapshot or {}).get("family_id")
        if family_id in graph.families:
            return family_id in access.admin_families()
    return False


@app.get("/change-log")
def change_log():
    _, graph, access = context()
    require_admin(access)
    try:
        limit = max(1, min(int(request.args.get("limit", 100)), 500))
    except ValueError:
        raise ApiError(400, "limit must be a number")
    person_id = request.args.get("person_id")
    kind = request.args.get("kind")
    cur = conn().cursor()
    sql = "SELECT id, at, actor_id, person_id, action, before_json, after_json FROM change_log"
    where, args = [], []
    if person_id:
        where.append("person_id=%s")
        args.append(person_id)
    if kind in ("logins", "changes"):
        where.append("action %s IN ('login', 'logout')" % ("" if kind == "logins" else "NOT"))
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY at DESC, id DESC LIMIT %d OFFSET %%s" % CHANGE_LOG_BATCH
    out = []
    offset = 0
    while len(out) < limit and offset < CHANGE_LOG_SCAN_MAX:
        cur.execute(sql, args + [offset])
        rows = cur.fetchall()
        for r in rows:
            if len(out) < limit and change_visible(graph, access, r):
                out.append({"id": r["id"], "at": r["at"].isoformat(), "actor_id": r["actor_id"],
                            "person_id": r["person_id"], "action": r["action"],
                            "before": _loads(r["before_json"]), "after": _loads(r["after_json"])})
        if len(rows) < CHANGE_LOG_BATCH:
            break
        offset += CHANGE_LOG_BATCH
    return jsonify(out)
