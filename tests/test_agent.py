import base64
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))

import core
import linkedin
import server
import site_guides
import writing


class WritingTests(unittest.TestCase):
    def test_personal_and_project_firsts_and_attendance(self):
        notes = {"notes": "دة اول هاكثون لي مشروع صغير واتشرفنا بحضور قامات علمية"}
        found, _ = writing.checks("Hackathon", "My first hackathon. I enjoyed attending sessions by scientists.",
                                  notes, "", category="hackathons")
        self.assertTrue(any(x.startswith("Cover the separate first") for x in found))
        self.assertTrue(any(x.startswith("Only the academics") for x in found))
        good, _ = writing.checks("Hackathon", "It was the first hackathon for both me and our project.",
                                 notes, "", category="hackathons")
        self.assertFalse(good)

    def test_site_skill_routes_only_relevant_hosts_and_preserves_source_roles(self):
        routes = site_guides.select(["https://github.com/a/b", "https://preview.example.org",
            "https://lnkd.in/example", "https://www.linkedin.com/in/member"],
            readme=True, demo="https://preview.example.org")
        self.assertEqual(routes, ["linkedin", "github", "deployment", "external"])
        self.assertEqual(site_guides.select(["https://github.com.unrelated.example/a"]), ["linkedin", "external"])
        self.assertEqual(site_guides.select(["https://www.credly.com/badges/demo", "https://event.devpost.com/"]),
                         ["linkedin", "credential", "competition"])
        self.assertEqual(site_guides.select([]), ["linkedin"])

    def test_mixed_reference_and_team_award(self):
        excerpt = "Our team won joint first place. " + "Shared background about the project. " * 8
        ctx = {"notes": "أول مشاركة لينا\n\n" + excerpt + "\n\nده البوست اللي صاحبي كتبه"}
        separated = writing.editorial_context(ctx)
        self.assertEqual(separated["reference"], excerpt.strip())
        self.assertIn("أول مشاركة", separated["notes"])
        self.assertNotIn("Our team", separated["notes"])
        issues, _ = writing.checks("Award", "I secured first place.", separated, "", category="hackathons")
        self.assertTrue(any("Credit the team" in i for i in issues))
        issues, _ = writing.checks("Award", "My team and I secured first place.", separated, "", category="hackathons")
        self.assertFalse(any("Credit the team" in i for i in issues))
        names, _ = writing.checks("Event", "I worked with Alfarouq, Ibrahim and Ahmed.",
                                  {"notes":"اعمل مينشن", "reference":"Alfarouq Ibrahim\nAhmed Sawy"}, "")
        self.assertEqual(len([x for x in names if "full spelling" in x]), 2)
        own = {"notes": "بكتب عن مشروعي\n\n" + excerpt}
        self.assertEqual(writing.editorial_context(own), own)

    def test_near_match_cannot_change_a_number_or_negation(self):
        source = "We did not finish among the top 37 teams."
        self.assertEqual(writing.match_excerpt("We did finish among the top 37 teams.", source), "")
        self.assertEqual(writing.match_excerpt("We did not finish among the top 27 teams.", source), "")

    def test_match_excerpt_normalizes_and_recovers_verbatim(self):
        src = 'We built "Raa’i": an AI system for livestock health at Suez University.'
        self.assertEqual(
            writing.match_excerpt('We built "Raa\'i": an AI system', src),
            'We built "Raa’i": an AI system',
        )
        recovered = writing.match_excerpt("an AI system for livestock health at Suez University", src)
        self.assertIn("Suez University", recovered)
        self.assertEqual(writing.match_excerpt("We won 5 million dollars in funding", src), "")

    def test_checks_catch_scope_joint_self_credit_cliches_solo_and_duplicates(self):
        sources = {
            "notes": "Competed among 37 teams and secured Joint First Place in the Agriculture Track.",
            "reference": "Teammates: Alfarouq Ibrahim, Zead Helal, Ahmed Sawy.",
        }
        fixable, _ = writing.checks(
            "First Place at Hackathon",
            "I am delighted to announce we competed against 37 teams and secured First Place alongside Zead Helal and @Alfarouq.",
            sources,
            "Zead Helal",
            category="hackathons",
        )
        joined = "\n".join(fixable)
        self.assertIn("Zead Helal", joined)
        self.assertIn("total count scope", joined)
        self.assertIn("Preserve joint/shared placement in the title", joined)
        self.assertIn("Preserve joint/shared placement in the caption", joined)
        self.assertIn("delighted to announce", joined)
        self.assertIn("without '@'", joined)

        # Solo achievement switching to "we" + duplicate sentence check
        solo_issues, _ = writing.checks(
            "Git presentation at the club",
            "I gave a short presentation about Git.\n\nWe used a practical example to show commit vs push. We used a practical example to show commit vs push.",
            {"notes": "قدمت عرض قصير للطلبة في النادي عن Git. شرحت الفرق بين commit وpush بمثال عملي."},
            "",
            category="other",
        )
        solo_joined = "\n".join(solo_issues)
        self.assertIn("first-person singular", solo_joined)
        self.assertIn("duplicated or repeated sentences", solo_joined)

    def test_checks_catch_certificate_negation_contest_conflict_and_roadmap(self):
        cert_issues, _ = writing.checks(
            "Certified Data Analyst",
            "I earned a professional certification and passed the exam with 95%.",
            {"notes": "حضرت ورشة Data Basics. ماخدتش شهادة ولا امتحنت.", "reference": "passed the exam with 95%"},
            "",
            category="certificates",
        )
        self.assertTrue(any("no certificate/exam" in i for i in cert_issues))
        self.assertTrue(any("95" in i for i in cert_issues))

        contest_issues, _ = writing.checks(
            "Second Place at Campus Design Cup",
            "We won second place at Campus Design Cup.",
            {"notes": "وصلنا النهائي في Campus Design Cup. مش متأكد النتيجة كانت تاني ولا تالت."},
            "",
            category="competitions",
            review="",
        )
        solo, _ = writing.checks("Final", "I reached the finals.", {"notes":"وصلنا النهائي"}, "", category="competitions")
        self.assertTrue(any("Credit the team" in i for i in solo))
        self.assertTrue(any("disputed/uncertain" in i for i in contest_issues))
        self.assertTrue(any("unresolved_questions_ar" in i for i in contest_issues))

        proj_issues, _ = writing.checks(
            "Shelf Log",
            "Shelf Log now supports CSV export and cloud sync out of the box.",
            {"notes": "عملت Shelf Log.", "README": "Title search is live.\nRoadmap: CSV export and cloud sync."},
            "",
            category="projects",
        )
        self.assertTrue(any("Roadmap/planned feature" in i for i in proj_issues))

    def test_compose_separates_reference_repairs_issues_and_strips_status_review(self):
        calls = []

        def fake_ask(system, context, fields, tokens=600, temperature=None):
            calls.append((system, context, list(fields)))
            if "facts" in fields:
                if "notes" in context["sources"]:
                    return {"facts": [
                        {"source": "notes", "kind": "result", "quote": "Secured Joint First Place among 37 teams."},
                        {"source": "reference", "kind": "credit", "quote": "Thanks to Zead Helal and Alfarouq."},
                    ]}
                return {"facts": [{"source": "revision", "kind": "request", "quote": "Keep it short"}]}
            self.assertIn("A shortened link", system)
            self.assertNotIn("A deployment URL", system)
            if "proposed" not in context:
                self.assertTrue(any(f["source"] == "notes" for f in context["evidence_excerpts"]))
                self.assertTrue(any(f["source"] == "reference" for f in context["reference_excerpts"]))
                return {
                    "title": "First Place at Hackathon.",
                    "caption": "**Our team** competed against 37 teams and won First Place alongside Zead Helal. #AI #ML",
                    "unresolved_questions_ar": "تمت إضافة التفاصيل المطلوبة.",
                }
            if len(calls) == 3:
                return {
                    "title": "Joint First Place at Hackathon.",
                    "caption": "Our team competed against 37 teams and secured Joint First Place alongside Alfarouq. #AI #ML",
                    "unresolved_questions_ar": "تمت إضافة التفاصيل المطلوبة.",
                }
            return {
                "title": "Joint First Place at Hackathon.",
                "caption": "Our team secured Joint First Place among 37 teams alongside Alfarouq. #AI #ML",
                "unresolved_questions_ar": "",
            }

        result = writing.compose(
            fake_ask,
            "hackathons",
            {"notes": "Secured Joint First Place among 37 teams.", "reference": "Thanks to Zead Helal and Alfarouq.", "readme": "", "evidence": []},
            "Zead Helal",
            1,
            ["https://example.org/demo"],
            tone="concise",
            length="short",
        )
        self.assertEqual(result["title"], "Joint First Place at Hackathon")
        self.assertIn("among 37 teams", result["caption"])
        self.assertNotIn("**", result["caption"])
        self.assertNotIn("#ML", result["caption"])
        self.assertTrue(result["caption"].endswith("https://example.org/demo"))
        self.assertEqual(result["review"], "")


class CoreAndServerTests(unittest.TestCase):
    def test_ocr_on_sample_certificate(self):
        cert = ROOT / "tests/fixtures/certificate.png"
        if cert.is_file():
            kind, text = core.evidence(cert)
            self.assertEqual(kind, "ocr")
            self.assertIn("Intro to Robotics", text)
            self.assertIn("Orbit Academy", text)

    def test_pii_detection_and_file_order_suggestion(self):
        text = "Contact: zead@example.com | Phone: 01012345678 | National ID: 30101011234567 | Credential ID: ABC-99"
        warnings = core.pii_warnings(text)
        self.assertEqual(warnings, ["بريد إلكتروني", "رقم هاتف", "رقم قومي", "رقم تحقق/شهادة"])

        ordered = core.suggest_file_order(
            ["01-cert.png", "02-demo.png", "03-stage.png"],
            {
                "01-cert.png": "Certificate issued by Orbit Academy",
                "02-demo.png": "Software interface dashboard",
                "03-stage.png": "Team standing on stage at Hackathon",
            },
        )
        self.assertEqual(ordered, ["03-stage.png", "02-demo.png", "01-cert.png"])

    @patch.object(core, "notify_draft", lambda draft: None)
    def test_upload_dedup_intake_resilience_and_http_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            orig = (
                core.DATA, core.ARCHIVE, core.INBOX, core.CATEGORIES,
                core.DRAFTS, core.SETTINGS, core.FINAL, core.ask,
                server.PORT, server.ORIGIN,
            )
            httpd = None
            try:
                core.DATA = tmp_path / "container"
                core.ARCHIVE = core.DATA / "archive"
                core.INBOX = core.ARCHIVE / "add"
                core.CATEGORIES = core.ARCHIVE / "categories"
                core.DRAFTS = core.ARCHIVE / "drafts"
                core.SETTINGS = core.ARCHIVE / "settings"
                core.FINAL = core.DATA / "final post"
                core.init()

                # Add a corrupted draft directory to confirm state() stays resilient
                bad_draft = core.DRAFTS / ("0" * 32)
                bad_draft.mkdir(parents=True)
                (bad_draft / "post.json").write_text("{broken json", encoding="utf-8")

                group = core.INBOX / "workshop"
                group.mkdir()
                (group / "notes.txt").write_bytes(b"a unique nested achievement")
                (group / "duplicate.txt").write_bytes(b"a unique nested achievement")
                (group / "original.bin").write_bytes(b"keep unsupported original")
                core.intake_inbox(min_age=0)
                kept = core.ARCHIVE / "original imports" / "workshop"
                self.assertEqual((kept / "original.bin").read_bytes(), b"keep unsupported original")
                self.assertEqual((kept / "notes.txt").read_bytes(), (kept / "duplicate.txt").read_bytes())
                staged = [f for f in core.INBOX.iterdir() if f.is_file()]
                self.assertEqual([f.read_bytes() for f in staged], [b"a unique nested achievement"])
                # Add a zip + subdir in inbox
                zpath = core.INBOX / "pack.zip"
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as zf:
                    zf.writestr("../../evil.txt", "bad")
                    zf.writestr("sub/good.md", "Built an edge AI detector")
                zpath.write_bytes(buf.getvalue())
                core.intake_inbox(min_age=0)
                names = [Path(p).name for p in core.assets(core.INBOX)]
                self.assertIn("good.md", names)
                self.assertNotIn("evil.txt", names)
                self.assertEqual((core.ARCHIVE / "original imports" / "pack.zip").read_bytes(), buf.getvalue())

                # Mock ask for classify, rescan, draft, revise, profile
                def mock_ask(system, context, fields, tokens=600, temperature=None):
                    if "category" in fields and "facts" in fields:
                        return {"category": "projects", "facts": "Built an edge AI detector"}
                    if list(fields) == ["facts"]:
                        return {"facts": "Rescanned: edge AI detector"}
                    if "headline" in fields:
                        return {"headline": "AI Student", "about": "I build edge AI systems.", "featured": "Edge AI Detector"}
                    if "facts" in fields:
                        if "notes" in context["sources"]:
                            return {"facts": [{"source": "notes", "kind": "work", "quote": "Built Shelf Log"}]}
                        return {"facts": [{"source": "revision", "kind": "request", "quote": "Make intro shorter"}]}
                    if "current_caption" in context:
                        return {"title": "Shelf Log", "caption": "Short intro: Built Shelf Log. #Python", "unresolved_questions_ar": ""}
                    return {"title": "Shelf Log", "caption": "I built Shelf Log to search books quickly. #Python #CLI", "unresolved_questions_ar": ""}

                core.ask = mock_ask

                httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
                port = httpd.server_address[1]
                server.PORT = port
                server.ORIGIN = f"http://127.0.0.1:{port}"
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()

                def call(path, payload=None, host=f"127.0.0.1:{port}"):
                    headers = {"Host": host}
                    data = None
                    if payload is not None:
                        data = json.dumps(payload).encode()
                        headers["Content-Type"] = "application/json"
                        headers["Origin"] = server.ORIGIN
                    req = Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers)
                    with urlopen(req, timeout=5) as resp:
                        ct = resp.headers.get("Content-Type", "")
                        body = resp.read()
                        return resp.status, json.loads(body) if "application/json" in ct else body

                def wait_job(path, payload):
                    _, started = call(path, payload)
                    jid = started["job"]
                    for _ in range(50):
                        _, j = call(f"/api/job?id={jid}")
                        if j["state"] == "done":
                            return j["result"]
                        if j["state"] == "error":
                            raise AssertionError(j["error"])
                        time.sleep(0.05)
                    raise AssertionError("Job timed out")

                # Static assets & host guard
                status, html = call("/")
                self.assertEqual(status, 200)
                self.assertIn(b"LinkedIn Agent", html)
                with self.assertRaises(HTTPError) as ctx:
                    call("/api/state", host="evil.example.com")
                self.assertEqual(ctx.exception.code, 403)
                ctx.exception.close()

                # Preferences API
                _, prefs = call("/api/preferences", {"author_name": "Zead Helal", "tone": "technical", "length": "short", "hashtag_limit": 2})
                self.assertEqual(prefs["author_name"], "Zead Helal")

                # Upload deduplication via API
                blob_b64 = base64.b64encode(b"unique certificate bytes with test@example.com").decode()
                wait_job("/api/upload", {"files": [{"name": "cert.txt", "data": blob_b64}, {"name": "cert-dup.txt", "data": blob_b64}]})
                # Classify inbox items manually via core (skipping 3s age check)
                for p in list(core.INBOX.iterdir()):
                    if p.is_file() and not p.name.startswith("."):
                        core.classify(p)

                _, st = call("/api/state")
                proj_assets = st["categories"]["projects"]
                self.assertGreaterEqual(len(proj_assets), 1)
                first_asset = proj_assets[0]
                self.assertIn(first_asset, st["asset_meta"])

                # Preview non-image asset via API
                _, preview = call("/api/asset/preview?path=" + first_asset)
                self.assertIn("content", preview)

                # Rescan & check PII warning propagation into draft review
                rescanned = wait_job("/api/asset/rescan", {"path": first_asset})
                self.assertIn("Rescanned", rescanned["facts"])

                # Draft -> Save (with custom title) -> Revise -> Restore -> Approve -> Record -> Profile -> Snooze
                draft = wait_job("/api/draft", {"notes": "Built Shelf Log", "writing_category": "projects", "files": proj_assets, "links": "https://example.org/app"})
                self.assertEqual(draft["tone"], "technical")
                self.assertEqual(draft["site_guides"], ["linkedin", "external"])
                if any("test@example.com" in (core.asset_path(a).read_text(errors="ignore")) for a in proj_assets):
                    self.assertIn("تنبيه خصوصية", draft["review"])

                revised = wait_job("/api/revise", {"id": draft["id"], "version": draft["version"], "caption": draft["caption"], "revision": "Make intro shorter"})
                self.assertEqual(len(revised["history"]), 1)

                restored = wait_job("/api/draft/restore", {"id": draft["id"], "version": revised["version"], "history_index": 0})
                self.assertIn("I built Shelf Log", restored["caption"])

                approved = wait_job("/api/save", {"id": draft["id"], "version": restored["version"], "title": "Shelf Log v1", "caption": restored["caption"], "files": [], "approve": True})
                self.assertEqual(approved["status"], "approved")
                self.assertEqual(approved["title"], "Shelf Log v1")
                self.assertEqual(approved["history"][-1]["caption"], restored["caption"])
                self.assertEqual(approved["history"][-1]["facts"], restored["facts"])

                recorded = wait_job("/api/record", {"id": draft["id"], "version": approved["version"], "url": "https://www.linkedin.com/posts/zead_shelf-activity-123"})
                self.assertEqual(recorded["id"], draft["id"])

                prof = wait_job("/api/profile", {"notes": "AI student", "include_published": True})
                self.assertEqual(prof["headline"], "AI Student")
                _, st2 = call("/api/state")
                self.assertEqual(st2["profile"]["headline"], "AI Student")

                _, snoozed = call("/api/reminder/snooze", {})
                self.assertFalse(snoozed["due"])

                deleted = wait_job("/api/asset/delete", {"path": first_asset})
                self.assertEqual(deleted["deleted"], first_asset)
            finally:
                if httpd:
                    httpd.shutdown()
                    httpd.server_close()
                (
                    core.DATA, core.ARCHIVE, core.INBOX, core.CATEGORIES,
                    core.DRAFTS, core.SETTINGS, core.FINAL, core.ask,
                    server.PORT, server.ORIGIN,
                ) = orig


if __name__ == "__main__":
    unittest.main()
