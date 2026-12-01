from tests.apicase import ORIGIN, ApiCase


class TestAccounts(ApiCase):
    def test_list_in_scope(self):
        self.login("bash")
        listed = self.get("/accounts").get_json()
        self.assertEqual(next(a for a in listed if a["person_id"] == "rashmi")["relation"], "d/o Bash")
        ids = {a["person_id"] for a in listed}
        self.assertEqual(ids, {"bash", "rashmi"})
        self.post("/logout")
        self.login("amit")
        self.assertEqual(self.get("/accounts").status_code, 403)

    def test_create_and_use(self):
        self.login("mohan")
        r = self.post("/accounts", {"person_id": "neha"})
        self.assertEqual(r.status_code, 201, r.get_json())
        made = r.get_json()
        self.assertEqual(made["username"], "neha")
        self.assertEqual(len(made["password"]), 6)
        self.assertEqual(self.post("/accounts", {"person_id": "neha"}).status_code, 409)
        self.post("/logout")
        self.assertEqual(self.post("/login", {"username": "neha", "password": made["password"]}).status_code, 200)
        self.assertEqual([(r["scope"], r["scope_id"]) for r in self.get("/me").get_json()["roles"]],
                         [("family", "bakheta")])

    def test_temporary_login_ends_after_five_minutes(self):
        self.login("mohan")
        r = self.post("/accounts", {"person_id": "neha", "temporary": True})
        self.assertEqual(r.status_code, 201, r.get_json())
        made = r.get_json()
        self.assertEqual(made["minutes"], 5)
        self.assertEqual(made["username"], "t-neha")
        status = lambda: next(a for a in self.get("/accounts").get_json() if a["person_id"] == "neha")["temporary"]
        self.assertEqual(status(), {"unused_minutes": 5})
        neha = self.app_client()
        r = neha.post("/login", json={"username": made["username"], "password": made["password"]}, headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        self.assertLessEqual(int(r.headers["Set-Cookie"].split("Max-Age=")[1].split(";")[0]), 300)
        self.assertEqual(neha.get("/me", headers=ORIGIN).status_code, 200)
        self.assertIn("ends", status())
        self.assertTrue(neha.get("/me", headers=ORIGIN).get_json()["login_ends"])
        self.query("UPDATE accounts SET expires_at = UTC_TIMESTAMP() - INTERVAL 1 MINUTE WHERE person_id='neha'")
        self.query("UPDATE sessions SET expires_at = UTC_TIMESTAMP() - INTERVAL 1 MINUTE WHERE person_id='neha'")
        self.assertEqual(neha.get("/me", headers=ORIGIN).status_code, 401)
        r = neha.post("/login", json={"username": made["username"], "password": made["password"]}, headers=ORIGIN)
        self.assertEqual(r.status_code, 401)
        listed = self.get("/accounts").get_json()
        self.assertIsNone(next(a for a in listed if a["person_id"] == "neha")["username"])

    def test_temporary_login_with_chosen_username_password_and_length(self):
        self.login("mohan")
        bad = self.post("/accounts", {"person_id": "neha", "temporary": True, "minutes": 7})
        self.assertEqual(bad.status_code, 409)
        bad = self.post("/accounts", {"person_id": "neha", "temporary": True, "password": "abc"})
        self.assertEqual(bad.status_code, 409)
        r = self.post("/accounts", {"person_id": "neha", "temporary": True, "minutes": 15,
                                    "username": "guest.neha", "password": "246810"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json(), {"username": "guest.neha", "password": "246810", "minutes": 15, "unused_hours": 24})
        left = "SELECT TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), expires_at) AS s FROM accounts WHERE person_id='neha'"
        self.assertTrue(23 * 3600 < self.query(left)[0]["s"] <= 24 * 3600)
        self.post("/logout")
        self.assertEqual(self.post("/login", {"username": "guest.neha", "password": "246810"}).status_code, 200)
        self.assertTrue(14 * 60 < self.query(left)[0]["s"] <= 15 * 60)
        self.post("/logout")
        self.assertEqual(self.post("/login", {"username": "guest.neha", "password": "246810"}).status_code, 200)
        self.assertTrue(14 * 60 < self.query(left)[0]["s"] <= 15 * 60)

    def test_only_living(self):
        self.login("mohan")
        self.assertEqual(self.post("/accounts", {"person_id": "ram"}).status_code, 409)

    def test_out_of_scope(self):
        self.login("bash")
        self.assertEqual(self.post("/accounts", {"person_id": "neha"}).status_code, 403)

    def test_bad_username(self):
        self.login("mohan")
        self.assertEqual(self.post("/accounts", {"person_id": "neha", "username": "no way!"}).status_code, 409)
        self.assertEqual(self.post("/accounts", {"person_id": "neha", "username": "AMIT"}).status_code, 409)

    def test_reset_ends_sessions(self):
        rashmi = self.app_client()
        r = rashmi.post("/login", json={"username": "rashmi", "password": "pw-rashmi"}, headers=ORIGIN)
        self.assertEqual(r.status_code, 200)
        self.login("bash")
        r = self.post("/accounts/rashmi/password")
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(rashmi.get("/me").status_code, 401)
        self.post("/logout")
        self.assertEqual(self.post("/login", {"username": "rashmi", "password": r.get_json()["password"]}).status_code, 200)

    def test_cannot_reset_higher_role(self):
        self.login("bash")
        self.assertEqual(self.post("/accounts/mohan/password").status_code, 403)

    def test_rename(self):
        self.login("mohan")
        self.assertEqual(self.patch("/accounts/amit", {"username": "amit.jain"}).status_code, 200)
        self.post("/logout")
        self.assertEqual(self.post("/login", {"username": "amit.jain", "password": "pw-amit"}).status_code, 200)

    def test_last_global_admin_keeps_login(self):
        self.login("mohan")
        self.assertEqual(self.delete("/accounts/mohan").status_code, 409)

    def test_remove_login(self):
        self.login("mohan")
        self.assertEqual(self.delete("/accounts/amit").status_code, 200)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM accounts WHERE person_id='amit'")[0]["n"], 0)


class TestRoles(ApiCase):
    def test_grant_and_revoke(self):
        self.login("mohan")
        r = self.post("/role-grants", {"person_id": "amit", "scope": "family", "scope_id": "bakheta"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(self.post("/role-grants", {"person_id": "amit", "scope": "family",
                                                    "scope_id": "bakheta"}).status_code, 409)
        grants = self.get("/role-grants").get_json()
        made = next(g for g in grants if g["person_id"] == "amit")
        self.assertEqual(made["scope_name"], "Bakheta · Ram")
        r = self.post("/role-grants", {"person_id": "amit", "scope": "reader"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(self.delete("/role-grants/%d" % made["id"]).status_code, 200)

    def test_family_admin_limits(self):
        self.login("bash")
        self.assertEqual(self.post("/role-grants", {"person_id": "rashmi", "scope": "family",
                                                    "scope_id": "bakheta"}).status_code, 403)
        self.assertEqual(self.post("/role-grants", {"person_id": "rashmi", "scope": "reader"}).status_code, 403)
        self.assertEqual(self.post("/role-grants", {"person_id": "rashmi", "scope": "branch",
                                                    "scope_id": "rashmi"}).status_code, 409)
        self.assertEqual(self.post("/role-grants", {"person_id": "rashmi", "scope": "family",
                                                    "scope_id": "pugthala"}).status_code, 201)

    def test_cannot_give_roles_to_out_of_scope_person(self):
        self.login("bash")
        r = self.post("/role-grants", {"person_id": "amit", "scope": "family", "scope_id": "pugthala"})
        self.assertEqual(r.status_code, 403)

    def test_cannot_revoke_roles_of_higher_holder(self):
        self.query("INSERT INTO role_grants (person_id, scope, scope_id) VALUES ('mohan', 'family', 'pugthala')")
        self.conn.commit()
        self.login("bash")
        r = self.delete("/role-grants/%d" % self.query("SELECT id FROM role_grants WHERE person_id='mohan' AND scope='family'")[0]["id"])
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM role_grants WHERE person_id='mohan' AND scope='family'")[0]["n"], 1)

    def test_needs_a_login(self):
        self.login("mohan")
        r = self.post("/role-grants", {"person_id": "vikram", "scope": "family", "scope_id": "bakheta"})
        self.assertEqual(r.status_code, 409)

    def test_last_global_admin(self):
        self.login("mohan")
        mine = next(g for g in self.get("/role-grants").get_json() if g["scope"] == "global")
        self.assertEqual(self.delete("/role-grants/%d" % mine["id"]).status_code, 409)
        self.post("/role-grants", {"person_id": "amit", "scope": "global"})
        self.assertEqual(self.delete("/role-grants/%d" % mine["id"]).status_code, 200)


class TestVillagesAndFamilies(ApiCase):
    def test_village_create(self):
        self.login("mohan")
        r = self.post("/villages", {"name": "Bal Pabana", "district": "Karnal", "state": "Haryana"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["id"], "bal_pabana")
        self.assertEqual(self.post("/villages", {"name": "Panipat"}).status_code, 409)
        again = self.post("/villages", {"name": "bal  pabana", "state": "Haryana"})
        self.assertEqual((again.status_code, again.get_json()["id"]), (200, "bal_pabana"))
        self.post("/logout")
        self.login("jagdish")
        self.assertEqual(self.post("/villages", {"name": "Sonipat Kalan", "state": "Haryana"}).status_code, 201)
        self.post("/logout")
        self.login("amit")
        self.assertEqual(self.post("/villages", {"name": "X"}).status_code, 403)
        self.query("INSERT INTO role_grants (person_id, scope, scope_id) VALUES ('amit', 'reader', '')")
        self.assertEqual(self.post("/villages", {"name": "X", "state": "Haryana"}).status_code, 403)

    def test_family_left_empty_is_removed(self):
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO families (id, village_id, name) VALUES ('kakroi', 'kakroi', 'Kakroi')")
            cur.execute("INSERT INTO people (id, name, family_id, gender, life) VALUES ('lala', 'Lala', 'kakroi', 'male', 'living')")
        self.conn.commit()
        self.login("mohan")
        self.assertEqual(self.get("/families/kakroi/tree").get_json()["tree"]["name"], "Lala")
        self.assertEqual(self.patch("/people/lala", {"family_id": None}).status_code, 200)
        self.assertEqual(self.get("/families/kakroi/tree").status_code, 404)

    def test_global_admin_edits_and_deletes_villages(self):
        self.login("bash")
        self.assertEqual(self.patch("/villages/kakroi", {"name": "K", "state": "Haryana"}).status_code, 403)
        self.post("/logout")
        self.login("mohan")
        self.assertEqual(self.patch("/villages/bakheta", {"name": "Bakheta", "state": ""}).status_code, 409)
        self.assertEqual(self.patch("/villages/bakheta", {"name": "pugthala", "state": "Haryana"}).status_code, 409)
        r = self.patch("/villages/bakheta", {"name": "Bakhta", "district": "Sonipat", "state": "Haryana"})
        self.assertEqual(r.status_code, 200, r.get_json())
        village = next(v for v in self.get("/villages").get_json() if v["id"] == "bakheta")
        self.assertEqual((village["name"], village["district"], village["families"][0]["name"]),
                         ("Bakhta", "Sonipat", "Bakhta"))
        self.assertEqual(village["people_from"], 1)
        self.assertEqual(self.delete("/villages/bakheta").status_code, 409)
        self.assertEqual(self.delete("/villages/kakroi").status_code, 409)
        self.query("UPDATE people SET origin_village_id=NULL WHERE origin_village_id='kakroi'")
        self.assertEqual(self.delete("/villages/kakroi").status_code, 200)
        self.assertNotIn("kakroi", [v["id"] for v in self.get("/villages").get_json()])

    def test_accounts_show_roles(self):
        self.login("mohan")
        roles = {a["person_id"]: a["roles"] for a in self.get("/accounts").get_json()}
        self.assertEqual(roles["mohan"], ["Global admin"])
        self.assertEqual(roles["bash"], ["Family admin (Pugthala · Bash)"])
        self.assertEqual(roles["jagdish"], ["Family admin (Bakheta · Ram)"])
        self.assertEqual(roles["amit"], [])


class TestChangeLog(ApiCase):
    def test_logins_and_logouts_are_logged_and_filtered(self):
        self.login("amit")
        self.post("/logout")
        self.login("mohan")
        logins = self.get("/change-log?kind=logins&person_id=amit").get_json()
        self.assertEqual([e["action"] for e in logins], ["logout", "login"])
        self.assertEqual(logins[0]["actor_id"], "amit")
        self.patch("/people/amit", {"born": "1991"})
        changes = self.get("/change-log?kind=changes&person_id=amit").get_json()
        self.assertEqual([e["action"] for e in changes], ["update"])

    def test_admin_reads_log(self):
        self.login("mohan")
        self.patch("/people/amit", {"born": "1991"})
        entries = self.get("/change-log?limit=10").get_json()
        self.assertEqual(entries[0]["action"], "update")
        self.assertEqual(entries[0]["after"], {"born": "1991"})
        self.assertEqual(entries[0]["before"], {"born": None})
        self.post("/logout")
        self.login("amit")
        self.assertEqual(self.get("/change-log").status_code, 403)


class TestFinalFixes(ApiCase):
    def test_own_password_reset_refused(self):
        self.login("mohan")
        r = self.post("/accounts/mohan/password")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.get("/me").status_code, 200)

    def test_peer_family_admin_can_be_made_reader(self):
        self.conn.cursor().execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES ('rashmi', 'family', 'pugthala')")
        self.conn.commit()
        self.login("bash")
        grant = self.query("SELECT id FROM role_grants WHERE person_id='rashmi'")[0]["id"]
        self.assertEqual(self.delete("/role-grants/%d" % grant).status_code, 200)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM role_grants WHERE person_id='rashmi'")[0]["n"], 0)

    def test_global_reader_is_out_of_family_admin_reach(self):
        self.conn.cursor().execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES ('rashmi', 'reader', '')")
        self.conn.commit()
        self.login("bash")
        self.assertEqual(self.delete("/accounts/rashmi").status_code, 403)
        self.assertEqual(self.delete("/people/rashmi").status_code, 403)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM accounts WHERE person_id='rashmi'")[0]["n"], 1)

    def test_global_reader_childless_person_delete_refused(self):
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO people (id, name, family_id, father_id, gender, life) "
                        "VALUES ('kaka', 'Kaka', 'pugthala', 'bash', 'male', 'living')")
            cur.execute("INSERT INTO accounts (person_id, username, password_hash) VALUES ('kaka', 'kaka', 'x')")
            cur.execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES ('kaka', 'reader', '')")
        self.conn.commit()
        self.login("bash")
        self.assertEqual(self.delete("/people/kaka").status_code, 403)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM people WHERE id='kaka'")[0]["n"], 1)

    def test_family_admin_delete_is_a_request_seen_in_log(self):
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO people (id, name, family_id, father_id, gender, life) "
                        "VALUES ('kaka', 'Kaka', 'pugthala', 'bash', 'male', 'living')")
        self.conn.commit()
        self.login("bash")
        self.assertEqual(self.delete("/people/kaka").status_code, 202)
        actions = [(e["action"], e["person_id"]) for e in self.get("/change-log?limit=1").get_json()]
        self.assertEqual(actions, [("delete_request", "kaka")])
        self.post("/logout")
        self.login("amit")
        self.assertEqual(self.get("/change-log").status_code, 403)

    def test_log_limit_applies_after_filtering(self):
        self.login("mohan")
        self.patch("/people/amit", {"born": "1991"})
        for n in range(3):
            self.patch("/people/bash", {"born": "190%d" % n})
        self.post("/logout")
        self.login("bash")
        entries = self.get("/change-log?limit=2").get_json()
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(e["person_id"] == "bash" for e in entries))


class TestGuests(ApiCase):
    def make(self, data=None):
        self.login("mohan")
        r = self.post("/guests", data or {"minutes": 10, "scope": "family", "family_id": "bakheta"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.post("/logout")
        return r.get_json()

    def test_guest_sees_tree_without_addresses_and_cannot_change_anything(self):
        self.query("UPDATE people SET address_city='Delhi', note='private' WHERE id='amit'")
        made = self.make({"username": "demo1", "password": "135790", "minutes": 15, "scope": "family",
                          "family_id": "bakheta"})
        self.assertEqual(made, {"username": "demo1", "password": "135790", "minutes": 15, "unused_hours": 24})
        r = self.post("/login", {"username": "demo1", "password": "135790"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(r.get_json()["guest"])
        self.assertTrue(self.get("/me").get_json()["guest"])
        self.assertEqual(self.get("/me").get_json()["home_family"], "bakheta")
        self.assertEqual(self.get("/families/pugthala/tree").status_code, 403)
        tree = self.get("/families/bakheta/tree").get_json()["tree"]
        self.assertNotIn("Delhi", str(tree))
        self.assertNotIn("private", str(tree))
        self.assertEqual(self.post("/people", {"as": "child", "parent_id": "amit", "name": "X"}).status_code, 403)
        self.assertEqual(self.patch("/people/amit", {"born": "1990"}).status_code, 403)
        self.assertEqual(self.delete("/people/neha").status_code, 403)
        self.assertEqual(self.post("/villages", {"name": "Fake"}).status_code, 403)
        self.assertEqual(self.post("/me/password", {"old": "135790", "new": "111111"}).status_code, 403)
        self.assertEqual(self.get("/accounts").status_code, 403)
        self.assertEqual(self.get("/guests").status_code, 403)

    def test_guest_login_expires_and_can_be_removed(self):
        made = self.make()
        self.assertTrue(made["username"].startswith("guest"))
        self.assertEqual(len(made["password"]), 6)
        self.assertEqual(self.post("/login", made).status_code, 200)
        self.query("UPDATE guest_logins SET expires_at = UTC_TIMESTAMP() - INTERVAL 1 MINUTE")
        self.query("UPDATE guest_sessions SET expires_at = UTC_TIMESTAMP() - INTERVAL 1 MINUTE")
        self.assertEqual(self.get("/me").status_code, 401)
        self.assertEqual(self.post("/login", made).status_code, 401)
        second = self.make({"minutes": 5, "scope": "reader"})
        self.login("mohan")
        self.assertEqual([(g["username"], g["covers"]) for g in self.get("/guests").get_json()],
                         [(second["username"], "All families")])
        self.assertEqual(self.delete("/guests/" + second["username"]).status_code, 200)
        self.assertEqual(self.get("/guests").get_json(), [])

    def test_only_global_admin_and_names_do_not_clash(self):
        self.login("bash")
        self.assertEqual(self.post("/guests", {"minutes": 5}).status_code, 403)
        self.post("/logout")
        self.login("mohan")
        self.assertEqual(self.post("/guests", {"username": "amit", "minutes": 5}).status_code, 409)
        self.assertEqual(self.post("/guests", {"minutes": 20}).status_code, 409)
        self.assertEqual(self.post("/guests", {"username": "demo2", "minutes": 5, "scope": "family"}).status_code, 409)
        self.assertEqual(self.post("/guests", {"username": "demo2", "minutes": 5, "scope": "reader"}).status_code, 201)
        self.assertEqual(self.post("/accounts", {"person_id": "neha", "username": "demo2"}).status_code, 409)


class TestRoleMigration(ApiCase):
    def test_logins_without_a_role_become_family_admins(self):
        from db.migrate_roles import migrate
        self.assertEqual(migrate(self.conn.cursor()), (0, 2, 0))
        rows = self.query("SELECT person_id, scope, scope_id FROM role_grants WHERE person_id IN ('amit', 'rashmi', 'bash') "
                          "ORDER BY person_id")
        self.assertEqual([(r["person_id"], r["scope"], r["scope_id"]) for r in rows],
                         [("amit", "family", "bakheta"), ("bash", "family", "pugthala"), ("rashmi", "family", "pugthala")])
        self.assertEqual(migrate(self.conn.cursor()), (0, 0, 0))


class TestOwnVillage(ApiCase):
    def test_husband_of_a_daughter_starts_his_own_village(self):
        self.login("mohan")
        made = self.post("/accounts", {"person_id": "vikram"}).get_json()
        self.post("/logout")
        self.assertEqual(self.post("/login", {"username": made["username"], "password": made["password"]}).status_code, 200)
        me = self.get("/me").get_json()
        self.assertIsNone(me["home_family"])
        self.assertEqual(me["roles"], [])
        r = self.post("/me/family", {"name": "kakroi", "state": "Haryana", "nickname": "Vikram wale"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["family_id"], "kakroi")
        me = self.get("/me").get_json()
        self.assertEqual(me["home_family"], "kakroi")
        self.assertEqual(self.get("/families/kakroi/tree").get_json()["family"]["nickname"], "Vikram wale")
        self.assertEqual([(g["scope"], g["scope_id"]) for g in me["roles"]], [("family", "kakroi")])
        self.assertEqual(self.post("/me/family", {"name": "Other", "state": "Haryana"}).status_code, 409)

    def test_wrong_role_on_husband_with_no_family_is_taken_back(self):
        from db.migrate_roles import migrate
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO accounts (person_id, username, password_hash) VALUES ('vikram', 'vikram', 'x')")
            cur.execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES ('vikram', 'family', 'bakheta')")
            cur.execute("INSERT INTO change_log (actor_id, person_id, action) VALUES ('system', 'vikram', 'role_grant')")
        self.conn.commit()
        self.assertEqual(migrate(self.conn.cursor())[2], 1)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM role_grants WHERE person_id='vikram'")[0]["n"], 0)


class TestCanAlsoView(ApiCase):
    def test_global_admin_lets_a_reader_view_one_more_family(self):
        self.login("amit")
        self.assertEqual(self.get("/families/pugthala/tree").status_code, 403)
        self.post("/logout")
        self.login("mohan")
        r = self.post("/role-grants", {"person_id": "amit", "scope": "viewer", "scope_id": "pugthala"})
        self.assertEqual(r.status_code, 201, r.get_json())
        roles = {a["person_id"]: a["roles"] for a in self.get("/accounts").get_json()}
        self.assertEqual(roles["amit"], ["Can also view (Pugthala · Bash)"])
        self.post("/logout")
        self.login("amit")
        self.assertEqual(self.get("/families/pugthala/tree").status_code, 200)
        self.assertEqual(self.post("/villages", {"name": "X", "state": "Haryana"}).status_code, 403)


class TestNewVillageTree(ApiCase):
    def test_global_admin_starts_a_village_tree_with_its_eldest_ancestor(self):
        self.login("bash")
        self.assertEqual(self.post("/families", {"name": "Sonipat", "state": "Haryana", "root_name": "Lala Ji"}).status_code, 403)
        self.post("/logout")
        self.login("mohan")
        self.assertEqual(self.post("/families", {"name": "Sonipat", "state": "Haryana"}).status_code, 409)
        r = self.post("/families", {"name": "Sonipat", "district": "", "state": "Haryana", "root_name": "Lala Ji",
                                    "nickname": " Lala ji  wale "})
        self.assertEqual(r.status_code, 201, r.get_json())
        made = r.get_json()
        tree = self.get("/families/%s/tree" % made["family_id"]).get_json()
        self.assertEqual((tree["tree"]["id"], tree["tree"]["name"]), (made["root_id"], "Lala Ji"))
        self.assertEqual(tree["family"]["village"], "Sonipat")
        self.assertEqual(tree["family"]["nickname"], "Lala ji wale")
        self.assertEqual(tree["tree"]["life"], "deceased")
