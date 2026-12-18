import atexit
import os
import sqlite3
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pyotp
_BATON_TEST_DIR = tempfile.TemporaryDirectory()
atexit.register(_BATON_TEST_DIR.cleanup)
os.environ["BATON_DATABASE_PATH"] = str(Path(_BATON_TEST_DIR.name) / "baton.db")

from app import app, get_db, initialize_database
from baton_integration import (
    AgendaItem,
    Duty,
    HealthCheckIn,
    HealthReminder,
    IcebreakerAnswer,
    Item,
    Member,
    MeetingNote,
    Project,
    QuizAnswer,
    WerewolfGame,
    WerewolfPlayer,
    baton_db,
    daily_quiz,
)
from werkzeug.security import check_password_hash


class HackathonPagesTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.config.update(
            TESTING=True,
            SECRET_KEY="test-secret",
            WTF_CSRF_ENABLED=False,
            DATABASE=str(Path(self.temp_dir.name) / "test.db"),
        )
        with app.app_context():
            for model in (
                HealthCheckIn,
                HealthReminder,
                IcebreakerAnswer,
                QuizAnswer,
                WerewolfPlayer,
                WerewolfGame,
                Item,
                MeetingNote,
                AgendaItem,
                Duty,
                Member,
                Project,
            ):
                model.query.delete()
            baton_db.session.commit()
        self.client = app.test_client()
        self.client.get("/")
        self.seed_result = app.test_cli_runner().invoke(args=["seed"])
        self.assertEqual(self.seed_result.exit_code, 0, self.seed_result.output)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            self.internal_event_id = connection.execute(
                "SELECT id FROM Taikai WHERE title = ?",
                ("サンプル：地域課題解決ハッカソン",),
            ).fetchone()[0]
            self.external_event_id = connection.execute(
                "SELECT id FROM Taikaikizon WHERE title = ?",
                ("サンプル：オープンデータ活用ハッカソン",),
            ).fetchone()[0]

    def tearDown(self):
        self.temp_dir.cleanup()

    def register_and_login(self, email="participant@example.com", client=None):
        client = client or self.client
        password = "test-password-123"
        registration = {
            "name": "参加者",
            "email": email,
            "password": password,
            "password_confirm": password,
        }
        registered = client.post("/register", data=registration)
        self.assertEqual(registered.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            secret = connection.execute(
                "SELECT totp_secret FROM users WHERE email = ?",
                (email,),
            ).fetchone()[0]
        setup = client.post(
            "/two-factor/setup",
            data={"code": pyotp.TOTP(secret).now()},
        )
        self.assertEqual(setup.status_code, 200)
        with client.session_transaction() as user_session:
            return user_session["user_id"]

    def set_admin(self, email):
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                "UPDATE users SET role = 'admin' WHERE email = ?",
                (email,),
            )

    def test_login_attempt_limit_and_security_headers(self):
        for _ in range(5):
            response = self.client.post(
                "/login",
                data={"email": "rate-limit@example.com", "password": "wrong-password"},
            )
            self.assertEqual(response.status_code, 200)

        limited = self.client.post(
            "/login",
            data={"email": "rate-limit@example.com", "password": "wrong-password"},
        )
        self.assertIn("試行回数が上限に達しました".encode(), limited.data)
        self.assertEqual(limited.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(limited.headers["X-Frame-Options"], "DENY")

    def create_team(self, name):
        response = self.client.post(
            "/teams/create",
            data={
                "event_key": f"internal:{self.internal_event_id}",
                "name": name,
                "is_recruiting": "y",
            },
        )
        self.assertEqual(response.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            return connection.execute(
                "SELECT id FROM teams WHERE name = ?",
                (name,),
            ).fetchone()[0]

    def test_searches_both_event_sources_and_filters_by_type(self):
        response = self.client.get("/?q=ハッカソン")
        self.assertIn("地域課題解決ハッカソン".encode(), response.data)
        self.assertIn("オープンデータ活用ハッカソン".encode(), response.data)
        self.assertIn("何をしたいですか？".encode(), response.data)
        self.assertIn("大会を見つけて申し込む".encode(), response.data)
        self.assertIn("チームを探す・作る".encode(), response.data)
        self.assertIn("大会を主催する".encode(), response.data)

        internal = self.client.get("/?type=internal")
        self.assertIn("地域課題解決ハッカソン".encode(), internal.data)
        self.assertNotIn("オープンデータ活用ハッカソン".encode(), internal.data)

        detail = self.client.get(f"/hackathons/external/{self.external_event_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("公式ページを開く".encode(), detail.data)
        self.assertIn("外部大会への参加申込".encode(), detail.data)
        self.assertIn("大会参加の手順".encode(), detail.data)

        internal_detail = self.client.get(
            f"/hackathons/internal/{self.internal_event_id}"
        )
        self.assertEqual(internal_detail.status_code, 200)
        self.assertIn("エントリー欄へ進む".encode(), internal_detail.data)
        self.assertIn("アカウントを作成".encode(), internal_detail.data)

    def test_organizer_detail_directs_to_event_management(self):
        user_id = self.register_and_login(email="organizer@example.com")
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                "UPDATE Taikai SET organizer_id = ? WHERE id = ?",
                (user_id, self.internal_event_id),
            )

        response = self.client.get(
            f"/hackathons/internal/{self.internal_event_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("大会管理へ進む".encode(), response.data)
        self.assertIn(
            f"/organizer/events/{self.internal_event_id}".encode(),
            response.data,
        )

    def test_beginner_guide_explains_participant_and_organizer_flows(self):
        response = self.client.get("/guide")

        self.assertEqual(response.status_code, 200)
        self.assertIn("大会に参加する方".encode(), response.data)
        self.assertIn("大会を主催する方".encode(), response.data)
        self.assertIn("外部大会".encode(), response.data)
        self.assertIn("申請中".encode(), response.data)

    def test_search_filters_by_format_date_theme_technology_and_prize(self):
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                """
                UPDATE Taikai
                SET hizuke = '2026-04-15', event_format = 'online',
                    theme = 'Clean energy', technologies = 'Python, Flask',
                    has_prize = 0
                WHERE id = ?
                """,
                (self.internal_event_id,),
            )
            connection.execute(
                """
                UPDATE Taikaikizon
                SET hizuke = '2026-04-20', event_format = 'offline',
                    theme = 'Public health', technologies = 'JavaScript',
                    has_prize = 0
                WHERE id = ?
                """,
                (self.external_event_id,),
            )

        internal = self.client.get(
            "/?format=online&date_from=2026-04-01&date_to=2026-04-30"
            "&theme=clean&technology=flask&prize=yes"
        )
        self.assertIn("地域課題解決ハッカソン".encode(), internal.data)
        self.assertNotIn("オープンデータ活用ハッカソン".encode(), internal.data)

        external = self.client.get(
            "/?type=external&format=offline&date_from=2026-04-01"
            "&date_to=2026-04-30&theme=health&technology=javascript&prize=no"
        )
        self.assertIn("オープンデータ活用ハッカソン".encode(), external.data)
        self.assertNotIn("地域課題解決ハッカソン".encode(), external.data)
        self.assertEqual(self.client.get("/?date_from=2026-05-01&date_to=2026-04-01").status_code, 400)
        self.assertEqual(self.client.get("/?format=invalid").status_code, 400)

    def test_team_list_shows_joined_teams_separately_from_search_results(self):
        self.register_and_login()
        self.create_team("自分の参加チーム")
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                "UPDATE teams SET is_recruiting = 0 WHERE name = ?",
                ("自分の参加チーム",),
            )

        response = self.client.get("/teams?type=external&q=見つからない")

        self.assertEqual(response.status_code, 200)
        self.assertIn("参加中のチーム".encode(), response.data)
        self.assertIn("自分の参加チーム".encode(), response.data)
        self.assertIn("チーム内の役割：リーダー".encode(), response.data)

    def test_baton_workspace_is_team_scoped_and_requires_membership(self):
        self.register_and_login()
        first_team = self.create_team("バトンテストA")
        second_team = self.create_team("バトンテストB")

        page = self.client.get(f"/baton/{first_team}/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("バトン".encode(), page.data)
        token = re.search(rb'data-csrf-token="([^"]+)"', page.data).group(1).decode()
        stylesheet = self.client.get("/baton/static/css/base.css")
        self.assertEqual(stylesheet.status_code, 200)
        stylesheet.close()

        anonymous = app.test_client().get(f"/api/state?workspace={first_team}")
        self.assertEqual(anonymous.status_code, 401)

        first_state = self.client.get(
            f"/api/state?workspace={first_team}",
        ).get_json()
        self.assertEqual(first_state["project"]["name"], "バトンテストA")
        self.assertEqual(len(first_state["members"]), 1)

        missing_csrf = self.client.post(
            f"/api/items?workspace={first_team}",
            json={"k": "todo", "tx": "APIと画面をつなぐ"},
        )
        self.assertEqual(missing_csrf.status_code, 400)

        created = self.client.post(
            f"/api/items?workspace={first_team}",
            json={"k": "todo", "tx": "APIと画面をつなぐ"},
            headers={"X-CSRFToken": token},
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            self.client.get(f"/api/state?workspace={second_team}").get_json()["items"],
            [],
        )
        self.assertEqual(
            self.client.get(f"/api/state?workspace={first_team}").get_json()["items"][0]["tx"],
            "APIと画面をつなぐ",
        )
        other_created = self.client.post(
            f"/api/items?workspace={second_team}",
            json={"k": "todo", "tx": "別チームの記録"},
            headers={"X-CSRFToken": token},
        )
        self.assertEqual(other_created.status_code, 201)
        reset = self.client.post(
            f"/api/reset?workspace={first_team}",
            headers={"X-CSRFToken": token},
        )
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/state?workspace={first_team}").get_json()["items"],
            [],
        )
        self.assertEqual(
            self.client.get(f"/api/state?workspace={second_team}").get_json()["items"][0]["tx"],
            "別チームの記録",
        )

        outsider = app.test_client()
        self.register_and_login("outsider@example.com", client=outsider)
        self.assertEqual(outsider.get(f"/baton/{first_team}/").status_code, 403)
        self.assertEqual(
            outsider.get(f"/api/state?workspace={first_team}").status_code,
            403,
        )

        member_client = app.test_client()
        member_id = self.register_and_login(
            "member@example.com",
            client=member_client,
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                """
                INSERT INTO team_members (team_id, user_id, role, status)
                VALUES (?, ?, 'member', 'joined')
                """,
                (first_team, member_id),
            )
        member_page = member_client.get(f"/baton/{first_team}/")
        member_token = re.search(
            rb'data-csrf-token="([^"]+)"',
            member_page.data,
        ).group(1).decode()
        member_reset = member_client.post(
            f"/api/reset?workspace={first_team}",
            headers={"X-CSRFToken": member_token},
        )
        self.assertEqual(member_reset.status_code, 403)

    def test_baton_health_records_and_reminders_are_shared_only_with_team(self):
        self.register_and_login("health-owner@example.com")
        team_id = self.create_team("健康管理チーム")
        page = self.client.get(f"/baton/{team_id}/health")
        self.assertEqual(page.status_code, 200)
        self.assertIn("チームの参加者に共有されます".encode(), page.data)
        csrf_token = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            page.data,
        ).group(1).decode()

        rejected = self.client.post(
            f"/baton/{team_id}/health",
            data={
                "action": "checkin",
                "condition": "good",
                "mood": "normal",
                "sleep_hours": "7",
                "water_cups": "4",
                "work_minutes": "120",
                "break_minutes": "15",
            },
        )
        self.assertEqual(rejected.status_code, 400)

        saved = self.client.post(
            f"/baton/{team_id}/health",
            data={
                "csrf_token": csrf_token,
                "action": "checkin",
                "condition": "tired",
                "mood": "normal",
                "sleep_hours": "6.5",
                "water_cups": "5",
                "work_minutes": "180",
                "break_minutes": "20",
            },
        )
        self.assertEqual(saved.status_code, 302)
        health_page = self.client.get(f"/baton/{team_id}/health")
        self.assertIn("疲れ気味".encode(), health_page.data)
        self.assertIn("6.5時間".encode(), health_page.data)

        other_team_id = self.create_team("別の健康管理チーム")
        other_team_page = self.client.get(f"/baton/{other_team_id}/health")
        self.assertIn("今日はまだ記録がありません".encode(), other_team_page.data)

        reminder_page = self.client.post(
            f"/baton/{team_id}/health",
            data={
                "csrf_token": csrf_token,
                "action": "reminder",
                "reminder_type": "break",
            },
        )
        self.assertEqual(reminder_page.status_code, 302)
        reminder_state = self.client.get(
            f"/api/state?workspace={team_id}"
        ).get_json()["latestReminder"]
        self.assertEqual(reminder_state["name"], "参加者")
        self.assertEqual(reminder_state["text"], "チームのみんなで休憩しましょう。")

        member_client = app.test_client()
        member_id = self.register_and_login(
            "health-member@example.com",
            client=member_client,
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                """
                INSERT INTO team_members (team_id, user_id, role, status)
                VALUES (?, ?, 'member', 'joined')
                """,
                (team_id, member_id),
            )
        shared_page = member_client.get(f"/baton/{team_id}/health")
        self.assertIn("疲れ気味".encode(), shared_page.data)

        outsider = app.test_client()
        self.register_and_login("health-outsider@example.com", client=outsider)
        self.assertEqual(outsider.get(f"/baton/{team_id}/health").status_code, 403)

        delete = self.client.post(
            f"/baton/{team_id}/health",
            data={
                "csrf_token": csrf_token,
                "action": "delete",
            },
        )
        self.assertEqual(delete.status_code, 302)
        deleted_page = self.client.get(f"/baton/{team_id}/health")
        self.assertIn("今日はまだ記録がありません".encode(), deleted_page.data)

    def test_baton_icebreaker_is_shared_live_and_scoped_to_team(self):
        self.register_and_login("icebreaker-owner@example.com")
        team_id = self.create_team("アイスブレイクチーム")
        page = self.client.get(f"/baton/{team_id}/icebreaker")
        self.assertEqual(page.status_code, 200)
        self.assertIn("共通点さがしゲーム".encode(), page.data)
        csrf_token = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            page.data,
        ).group(1).decode()

        rejected = self.client.post(
            f"/baton/{team_id}/icebreaker",
            data={"action": "answer", "response": "最初の回答"},
        )
        self.assertEqual(rejected.status_code, 400)

        submitted = self.client.post(
            f"/baton/{team_id}/icebreaker",
            data={
                "csrf_token": csrf_token,
                "action": "answer",
                "response": "使う人が笑顔になるものを作りたい",
            },
        )
        self.assertEqual(submitted.status_code, 302)
        game_state = self.client.get(
            f"/api/state?workspace={team_id}"
        ).get_json()["icebreaker"]
        self.assertEqual(len(game_state["answers"]), 1)
        self.assertEqual(
            game_state["answers"][0]["response"],
            "使う人が笑顔になるものを作りたい",
        )

        member_client = app.test_client()
        member_id = self.register_and_login(
            "icebreaker-member@example.com",
            client=member_client,
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                """
                INSERT INTO team_members (team_id, user_id, role, status)
                VALUES (?, ?, 'member', 'joined')
                """,
                (team_id, member_id),
            )
        member_page = member_client.get(f"/baton/{team_id}/icebreaker")
        self.assertIn("使う人が笑顔になるものを作りたい".encode(), member_page.data)
        member_token = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            member_page.data,
        ).group(1).decode()
        member_client.post(
            f"/baton/{team_id}/icebreaker",
            data={
                "csrf_token": member_token,
                "action": "pass",
            },
        )
        updated_state = member_client.get(
            f"/api/state?workspace={team_id}"
        ).get_json()["icebreaker"]
        self.assertEqual(len(updated_state["answers"]), 2)
        self.assertTrue(updated_state["answers"][1]["isSelf"])
        self.assertEqual(updated_state["prompt"], game_state["prompt"])

        other_team_id = self.create_team("別のアイスブレイクチーム")
        other_state = self.client.get(
            f"/api/state?workspace={other_team_id}"
        ).get_json()["icebreaker"]
        self.assertEqual(other_state["answers"], [])

        outsider = app.test_client()
        self.register_and_login("icebreaker-outsider@example.com", client=outsider)
        self.assertEqual(
            outsider.get(f"/baton/{team_id}/icebreaker").status_code,
            403,
        )

    def test_baton_daily_quiz_scores_once_and_shows_team_results(self):
        self.register_and_login("quiz-player@example.com")
        team_id = self.create_team("クイズチーム")
        hub = self.client.get(f"/baton/{team_id}/games")
        self.assertIn("今日のチームクイズ".encode(), hub.data)
        quiz_page = self.client.get(f"/baton/{team_id}/quiz")
        self.assertEqual(quiz_page.status_code, 200)
        self.assertNotIn("正解：".encode(), quiz_page.data)
        csrf_token = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            quiz_page.data,
        ).group(1).decode()
        questions = daily_quiz(
            team_id,
            datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat(),
        )
        answer_data = {
            "csrf_token": csrf_token,
            **{
                f"question_{question['id']}": str(question["correct_index"])
                for question in questions
            },
        }

        submitted = self.client.post(
            f"/baton/{team_id}/quiz",
            data=answer_data,
        )
        self.assertEqual(submitted.status_code, 302)
        result = self.client.get(f"/baton/{team_id}/quiz")
        self.assertIn("5 / 5問正解".encode(), result.data)
        self.assertIn("今日のチームランキング".encode(), result.data)

        self.client.post(f"/baton/{team_id}/quiz", data=answer_data)
        repeated = self.client.get(f"/baton/{team_id}/quiz")
        self.assertIn("5 / 5問正解".encode(), repeated.data)
        with app.app_context():
            self.assertEqual(
                QuizAnswer.query.filter_by(
                    workspace_id=team_id,
                    day=datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat(),
                ).count(),
                5,
            )

    def test_baton_werewolf_hides_roles_until_all_votes(self):
        host_client = self.client
        host_id = self.register_and_login("werewolf-host@example.com")
        team_id = self.create_team("人狼チーム")
        lobby = host_client.get(f"/baton/{team_id}/werewolf")
        csrf_token = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            lobby.data,
        ).group(1).decode()
        created = host_client.post(
            f"/baton/{team_id}/werewolf",
            data={"csrf_token": csrf_token, "action": "create"},
        )
        self.assertEqual(created.status_code, 302)

        player_clients = {host_id: host_client}
        for email in ("werewolf-player2@example.com", "werewolf-player3@example.com"):
            client = app.test_client()
            user_id = self.register_and_login(email, client=client)
            with sqlite3.connect(app.config["DATABASE"]) as connection:
                connection.execute(
                    """
                    INSERT INTO team_members (team_id, user_id, role, status)
                    VALUES (?, ?, 'member', 'joined')
                    """,
                    (team_id, user_id),
                )
            player_clients[user_id] = client
            join_page = client.get(f"/baton/{team_id}/werewolf")
            join_token = re.search(
                rb'name="csrf_token" value="([^"]+)"',
                join_page.data,
            ).group(1).decode()
            joined = client.post(
                f"/baton/{team_id}/werewolf",
                data={"csrf_token": join_token, "action": "join"},
            )
            self.assertEqual(joined.status_code, 302)

        host_lobby = host_client.get(f"/baton/{team_id}/werewolf")
        host_token = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            host_lobby.data,
        ).group(1).decode()
        started = host_client.post(
            f"/baton/{team_id}/werewolf",
            data={"csrf_token": host_token, "action": "start"},
        )
        self.assertEqual(started.status_code, 302)
        with app.app_context():
            game = WerewolfGame.query.filter_by(workspace_id=team_id).one()
            roles = {
                player.user_id: player.role
                for player in WerewolfPlayer.query.filter_by(game_id=game.id).all()
            }
        host_role = roles[host_id]
        host_page = host_client.get(f"/baton/{team_id}/werewolf")
        self.assertIn(
            f"あなたの役職：{dict(werewolf='人狼', villager='村人')[host_role]}".encode(),
            host_page.data,
        )
        different_role_user = next(
            user_id for user_id, role in roles.items() if role != host_role
        )
        different_role_page = player_clients[different_role_user].get(
            f"/baton/{team_id}/werewolf"
        )
        self.assertNotIn(
            f"あなたの役職：{dict(werewolf='人狼', villager='村人')[host_role]}".encode(),
            different_role_page.data,
        )

        player_ids = list(player_clients)
        for index, (user_id, client) in enumerate(player_clients.items()):
            vote_page = client.get(f"/baton/{team_id}/werewolf")
            vote_token = re.search(
                rb'name="csrf_token" value="([^"]+)"',
                vote_page.data,
            ).group(1).decode()
            target_id = player_ids[(index + 1) % len(player_ids)]
            vote = client.post(
                f"/baton/{team_id}/werewolf",
                data={
                    "csrf_token": vote_token,
                    "action": "vote",
                    "target_user_id": str(target_id),
                },
            )
            self.assertEqual(vote.status_code, 302)

        result = host_client.get(f"/baton/{team_id}/werewolf")
        self.assertIn("結果発表".encode(), result.data)
        self.assertIn("人狼".encode(), result.data)
        with app.app_context():
            game = WerewolfGame.query.filter_by(workspace_id=team_id).one()
            self.assertEqual(game.status, "finished")
            self.assertIn(game.winner, {"villagers", "werewolves"})

    def test_event_forms_save_search_metadata(self):
        self.register_and_login("organizer@example.com")
        internal_form = self.client.get("/organizer/events/new")
        self.assertEqual(internal_form.status_code, 200)
        self.assertIn("開催形式".encode(), internal_form.data)
        internal = self.client.post(
            "/organizer/events/new",
            data={
                "title": "検索条件付き主催大会",
                "hizuke": "2026-05-01",
                "zikann": "09:00",
                "demoday": "2026-05-02",
                "submission_deadline": "2026-05-01T12:00",
                "is_published": "y",
                "event_format": "hybrid",
                "theme": "地域課題",
                "technologies": "Python, Flask",
                "has_prize": "y",
                "syou": "賞金あり",
                "taikai_ruuru": "参加条件",
                "gaiyou": "大会概要",
            },
        )
        self.assertEqual(internal.status_code, 302)

        self.set_admin("organizer@example.com")
        external_form = self.client.get("/organizer/external/new")
        self.assertEqual(external_form.status_code, 200)
        self.assertIn("使用技術".encode(), external_form.data)
        external = self.client.post(
            "/organizer/external/new",
            data={
                "title": "検索条件付き外部大会",
                "external_url": "https://example.com/hackathon",
                "hizuke": "2026-06-01",
                "zikann": "10:00",
                "demoday": "2026-06-02",
                "event_format": "offline",
                "theme": "防災",
                "technologies": "JavaScript",
                "has_prize": "y",
                "syou": "賞品あり",
                "taikai_ruuru": "公式ページを確認",
                "gaiyou": "外部大会概要",
            },
        )
        self.assertEqual(external.status_code, 302)

        with sqlite3.connect(app.config["DATABASE"]) as connection:
            internal_metadata = connection.execute(
                """
                SELECT event_format, theme, technologies, has_prize
                FROM Taikai WHERE title = ?
                """,
                ("検索条件付き主催大会",),
            ).fetchone()
            external_metadata = connection.execute(
                """
                SELECT event_format, theme, technologies, has_prize
                FROM Taikaikizon WHERE title = ?
                """,
                ("検索条件付き外部大会",),
            ).fetchone()
        self.assertEqual(internal_metadata, ("hybrid", "地域課題", "Python, Flask", 1))
        self.assertEqual(external_metadata, ("offline", "防災", "JavaScript", 1))

    def test_existing_database_migration_preserves_events(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        with sqlite3.connect(legacy_path) as connection:
            connection.executescript(
                """
                CREATE TABLE Taikai (
                    id INTEGER PRIMARY KEY,
                    organizer_id INTEGER,
                    title TEXT NOT NULL,
                    hizuke TEXT NOT NULL,
                    zikann TEXT NOT NULL,
                    demoday TEXT NOT NULL,
                    syou TEXT NOT NULL,
                    taikai_ruuru TEXT NOT NULL,
                    gaiyou TEXT NOT NULL
                );
                CREATE TABLE Taikaikizon (
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    external_url TEXT,
                    hizuke TEXT NOT NULL,
                    zikann TEXT,
                    demoday TEXT,
                    syou TEXT,
                    taikai_ruuru TEXT,
                    gaiyou TEXT NOT NULL
                );
                INSERT INTO Taikai
                    (id, title, hizuke, zikann, demoday, syou, taikai_ruuru, gaiyou)
                VALUES (1, '既存大会', '2026-07-01', '09:00', '2026-07-02',
                        '賞', '規則', '概要');
                INSERT INTO Taikaikizon
                    (id, title, hizuke, gaiyou)
                VALUES (1, '既存外部大会', '2026-08-01', '概要');
                """
            )

        original_database = app.config["DATABASE"]
        app.config["DATABASE"] = str(legacy_path)
        try:
            with app.app_context():
                initialize_database()
        finally:
            app.config["DATABASE"] = original_database

        with sqlite3.connect(legacy_path) as connection:
            internal = connection.execute(
                """
                SELECT title, event_format, theme, technologies, has_prize,
                       submission_deadline, is_published
                FROM Taikai WHERE id = 1
                """
            ).fetchone()
            external = connection.execute(
                """
                SELECT title, event_format, theme, technologies, has_prize,
                       created_by
                FROM Taikaikizon WHERE id = 1
                """
            ).fetchone()
        self.assertEqual(
            internal,
            ("既存大会", None, None, None, 0, None, 1),
        )
        self.assertEqual(
            external,
            ("既存外部大会", None, None, None, 0, None),
        )

    def test_individual_entry_requires_login_and_prevents_duplicates(self):
        anonymous = self.client.post(f"/hackathons/{self.internal_event_id}/entries")
        self.assertEqual(anonymous.status_code, 302)
        self.assertIn("/login", anonymous.location)

        user_id = self.register_and_login()
        data = {"entry_category": "individual", "motivation": "参加したい"}
        first = self.client.post(
            f"/hackathons/{self.internal_event_id}/entries",
            data=data,
        )
        self.assertEqual(first.status_code, 302)
        duplicate = self.client.post(
            f"/hackathons/{self.internal_event_id}/entries",
            data=data,
            follow_redirects=True,
        )
        self.assertIn("すでにエントリー済み".encode(), duplicate.data)

        with sqlite3.connect(app.config["DATABASE"]) as connection:
            entries = connection.execute(
                "SELECT user_id, entry_category FROM entries WHERE taikai_id = ?",
                (self.internal_event_id,),
            ).fetchall()
        self.assertEqual(entries, [(user_id, "individual")])

    def test_registration_requires_totp_and_recovery_codes_are_one_time(self):
        password = "test-password-123"
        registered = self.client.post(
            "/register",
            data={
                "name": "二段階認証ユーザー",
                "email": "totp@example.com",
                "password": password,
                "password_confirm": password,
                "role": "admin",
            },
        )
        self.assertEqual(registered.status_code, 302)
        with self.client.session_transaction() as user_session:
            self.assertNotIn("user_id", user_session)
            self.assertIn("totp_setup_user_id", user_session)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            user_id, secret, enabled, role = connection.execute(
                """
                SELECT id, totp_secret, totp_enabled, role
                FROM users WHERE email = 'totp@example.com'
                """
            ).fetchone()
        self.assertEqual((enabled, role), (0, "participant"))

        setup = self.client.post(
            "/two-factor/setup",
            data={"code": pyotp.TOTP(secret).now()},
        )
        self.assertEqual(setup.status_code, 200)
        recovery_code = re.search(
            rb'<li class="list-group-item"><code>([A-F0-9]+)</code>',
            setup.data,
        ).group(1).decode()
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            enabled, code_hash = connection.execute(
                """
                SELECT users.totp_enabled, totp_recovery_codes.code_hash
                FROM users
                JOIN totp_recovery_codes ON users.id = totp_recovery_codes.user_id
                WHERE users.id = ?
                ORDER BY totp_recovery_codes.id LIMIT 1
                """,
                (user_id,),
            ).fetchone()
        self.assertEqual(enabled, 1)
        self.assertNotEqual(code_hash, recovery_code)
        self.assertTrue(check_password_hash(code_hash, recovery_code))

        self.client.post("/logout")
        password_login = self.client.post(
            "/login",
            data={"email": "totp@example.com", "password": password},
        )
        self.assertIn("/login/two-factor", password_login.location)
        with self.client.session_transaction() as user_session:
            self.assertNotIn("user_id", user_session)
        verified = self.client.post(
            "/login/two-factor",
            data={"code": recovery_code},
        )
        self.assertEqual(verified.status_code, 302)
        with self.client.session_transaction() as user_session:
            self.assertEqual(user_session["user_id"], user_id)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            used_at = connection.execute(
                """
                SELECT used_at FROM totp_recovery_codes
                WHERE user_id = ? AND code_hash = ?
                """,
                (user_id, code_hash),
            ).fetchone()[0]
        self.assertIsNotNone(used_at)

        self.client.post("/logout")
        self.client.post(
            "/login",
            data={"email": "totp@example.com", "password": password},
        )
        rejected = self.client.post(
            "/login/two-factor",
            data={"code": recovery_code},
        )
        self.assertEqual(rejected.status_code, 200)
        with self.client.session_transaction() as user_session:
            self.assertNotIn("user_id", user_session)

    def test_profile_edit_and_logout(self):
        user_id = self.register_and_login("profile@example.com")
        updated = self.client.post(
            "/account/profile",
            data={
                "name": "新しい表示名",
                "bio": "プロフィール文",
                "skills": "Python",
                "github_url": "https://github.com/example",
                "portfolio_url": "",
            },
        )
        self.assertEqual(updated.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            profile = connection.execute(
                "SELECT name, bio, skills FROM users WHERE email = 'profile@example.com'"
            ).fetchone()
        self.assertEqual(profile, ("新しい表示名", "プロフィール文", "Python"))
        profile_page = self.client.get("/account/profile")
        self.assertIn("新しい表示名".encode(), profile_page.data)
        self.assertIn("プロフィール文".encode(), profile_page.data)
        self.assertIn("他の利用者に公開されます".encode(), profile_page.data)
        public_profile = self.client.get(f"/members/{user_id}")
        self.assertEqual(public_profile.status_code, 200)
        self.assertIn("プロフィール文".encode(), public_profile.data)
        self.assertNotIn("profile@example.com".encode(), public_profile.data)
        self.assertEqual(self.client.get("/account/security").status_code, 200)
        logged_out = self.client.post("/logout")
        self.assertEqual(logged_out.status_code, 302)
        self.assertIn("/login", self.client.get("/account/profile").location)

    def test_member_directory_searches_profiles_and_team_links_to_member(self):
        viewer_id = self.register_and_login("viewer@example.com")
        teammate_client = app.test_client()
        teammate_id = self.register_and_login(
            "teammate@example.com",
            client=teammate_client,
        )
        teammate_client.post(
            "/account/profile",
            data={
                "name": "Python仲間",
                "bio": "データ分析を一緒にしたいです",
                "skills": "Python, SQL",
                "github_url": "https://github.com/python-friend",
                "portfolio_url": "",
            },
        )

        results = self.client.get("/members?q=データ分析")
        self.assertEqual(results.status_code, 200)
        self.assertIn("Python仲間".encode(), results.data)
        self.assertNotIn("teammate@example.com".encode(), results.data)
        self.assertNotIn("viewer@example.com".encode(), results.data)

        profile = self.client.get(f"/members/{teammate_id}")
        self.assertEqual(profile.status_code, 200)
        self.assertIn("Python, SQL".encode(), profile.data)
        self.assertIn("https://github.com/python-friend".encode(), profile.data)

        team_id = self.create_team("仲間プロフィール確認チーム")
        team_page = self.client.get(f"/teams/{team_id}")
        self.assertIn(
            f'href="/members/{viewer_id}"'.encode(),
            team_page.data,
        )

    def test_old_authenticated_session_is_cleared(self):
        self.register_and_login("old-session@example.com")
        with self.client.session_transaction() as user_session:
            user_session.pop("auth_version")
        self.client.get("/")
        with self.client.session_transaction() as user_session:
            self.assertNotIn("user_id", user_session)

    def test_draft_visibility_and_submission_deadline(self):
        self.register_and_login("draft-owner@example.com")
        self.client.post(
            "/organizer/events/new",
            data={
                "title": "非公開テスト大会",
                "hizuke": "2020-01-01",
                "zikann": "10:00",
                "demoday": "2020-01-02",
                "syou": "賞",
                "taikai_ruuru": "規則",
                "gaiyou": "非公開の概要",
            },
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            event_id = connection.execute(
                "SELECT id FROM Taikai WHERE title = '非公開テスト大会'"
            ).fetchone()[0]
        self.assertNotIn("非公開テスト大会".encode(), self.client.get("/").data)
        participant = app.test_client()
        self.register_and_login("draft-participant@example.com", participant)
        self.assertEqual(
            participant.get(f"/hackathons/internal/{event_id}").status_code,
            404,
        )
        self.assertEqual(
            participant.post(f"/hackathons/{event_id}/entries").status_code,
            404,
        )

        published = self.client.post(
            f"/organizer/events/{event_id}/edit",
            data={
                "title": "非公開テスト大会",
                "hizuke": "2020-01-01",
                "zikann": "10:00",
                "demoday": "2020-01-02",
                "submission_deadline": "2020-01-02T12:00",
                "is_published": "y",
                "syou": "賞",
                "taikai_ruuru": "規則",
                "gaiyou": "公開した概要",
            },
        )
        self.assertEqual(published.status_code, 302)
        self.assertIn("非公開テスト大会".encode(), participant.get("/").data)
        participant.post(
            f"/hackathons/{event_id}/entries",
            data={"entry_category": "individual"},
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            entry_id = connection.execute(
                "SELECT id FROM entries WHERE taikai_id = ?",
                (event_id,),
            ).fetchone()[0]
        self.client.post(
            f"/organizer/events/{event_id}/entries/{entry_id}/status",
            data={"status": "approved"},
        )
        closed_page = participant.get(f"/entries/{entry_id}/submission")
        self.assertEqual(closed_page.status_code, 200)
        self.assertIn("提出締切を過ぎている".encode(), closed_page.data)
        late_submission = participant.post(
            f"/entries/{entry_id}/submission",
            data={"product_title": "遅延作品", "summary": "提出不可"},
        )
        self.assertEqual(late_submission.status_code, 403)

    def test_judge_access_is_scoped_to_assigned_event(self):
        self.register_and_login("judge-owner@example.com")
        self.client.post(
            "/organizer/events/new",
            data={
                "title": "審査テスト大会",
                "hizuke": "2027-03-01",
                "zikann": "10:00",
                "demoday": "2027-03-02",
                "is_published": "y",
                "syou": "賞",
                "taikai_ruuru": "規則",
                "gaiyou": "概要",
            },
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            event_id = connection.execute(
                "SELECT id FROM Taikai WHERE title = '審査テスト大会'"
            ).fetchone()[0]

        judge_client = app.test_client()
        judge_id = self.register_and_login("judge@example.com", judge_client)
        self.client.post(
            f"/organizer/events/{event_id}/prizes",
            data={
                "title": "審査賞",
                "prize_type": "gift",
                "winner_count": "1",
            },
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            prize_id = connection.execute(
                "SELECT id FROM hackathon_prizes WHERE taikai_id = ?",
                (event_id,),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO entries (taikai_id, entry_category, user_id, status)
                VALUES (?, 'individual', ?, 'approved')
                """,
                (event_id, judge_id),
            )
            entry_id = connection.execute(
                "SELECT id FROM entries WHERE taikai_id = ? AND user_id = ?",
                (event_id, judge_id),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO submissions (taikai_id, entry_id, product_title, summary)
                VALUES (?, ?, '審査対象作品', '概要')
                """,
                (event_id, entry_id),
            )
            submission_id = connection.execute(
                "SELECT id FROM submissions WHERE entry_id = ?",
                (entry_id,),
            ).fetchone()[0]
            connection.commit()

        self.assertEqual(
            self.client.post(
                f"/organizer/events/{event_id}/judges",
                data={"email": "judge@example.com"},
            ).status_code,
            302,
        )
        self.assertEqual(judge_client.get(f"/organizer/events/{event_id}").status_code, 200)
        self.assertEqual(
            judge_client.get(f"/organizer/events/{event_id}/edit").status_code,
            403,
        )
        self.assertEqual(
            judge_client.post(
                f"/organizer/events/{event_id}/prizes",
                data={
                    "title": "権限外の賞",
                    "prize_type": "gift",
                    "winner_count": "1",
                },
            ).status_code,
            403,
        )
        awarded = judge_client.post(
            f"/organizer/events/{event_id}/awards",
            data={
                "prize_id": str(prize_id),
                "submission_id": str(submission_id),
                "comment": "審査員コメント",
            },
        )
        self.assertEqual(awarded.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM prize_winners WHERE prize_id = ?",
                    (prize_id,),
                ).fetchone()[0],
                1,
            )
        self.client.post(
            f"/organizer/events/{event_id}/judges/{judge_id}/remove",
            data={"submit": "送信"},
        )
        self.assertEqual(judge_client.get(f"/organizer/events/{event_id}").status_code, 403)

    def test_event_delete_requires_exact_title_confirmation(self):
        self.register_and_login("delete-owner@example.com")
        self.client.post(
            "/organizer/events/new",
            data={
                "title": "削除確認大会",
                "hizuke": "2027-06-01",
                "zikann": "10:00",
                "demoday": "2027-06-02",
                "is_published": "y",
                "syou": "賞",
                "taikai_ruuru": "規則",
                "gaiyou": "削除確認",
            },
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            event_id = connection.execute(
                "SELECT id FROM Taikai WHERE title = '削除確認大会'"
            ).fetchone()[0]
        mismatch = self.client.post(
            f"/organizer/events/{event_id}/delete",
            data={"title": "違う大会名"},
        )
        self.assertEqual(mismatch.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            self.assertIsNotNone(
                connection.execute(
                    "SELECT id FROM Taikai WHERE id = ?",
                    (event_id,),
                ).fetchone()
            )
        other_client = app.test_client()
        self.register_and_login("delete-other@example.com", other_client)
        self.assertEqual(
            other_client.post(
                f"/organizer/events/{event_id}/delete",
                data={"title": "削除確認大会"},
            ).status_code,
            403,
        )
        deleted = self.client.post(
            f"/organizer/events/{event_id}/delete",
            data={"title": "削除確認大会"},
        )
        self.assertEqual(deleted.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            self.assertIsNone(
                connection.execute(
                    "SELECT id FROM Taikai WHERE id = ?",
                    (event_id,),
                ).fetchone()
            )

    def test_team_entry_requires_joined_team_membership(self):
        user_id = self.register_and_login()
        with app.app_context():
            connection = get_db()
            connection.execute(
                "INSERT INTO teams (taikai_id, name) VALUES (?, ?)",
                (self.internal_event_id, "参加チーム"),
            )
            joined_team_id = connection.execute(
                "SELECT id FROM teams WHERE name = '参加チーム'"
            ).fetchone()["id"]
            connection.execute(
                """
                INSERT INTO team_members (team_id, user_id, role, status)
                VALUES (?, ?, 'leader', 'joined')
                """,
                (joined_team_id, user_id),
            )
            connection.execute(
                "INSERT INTO teams (taikai_id, name) VALUES (?, ?)",
                (self.internal_event_id, "未所属チーム"),
            )
            unjoined_team_id = connection.execute(
                "SELECT id FROM teams WHERE name = '未所属チーム'"
            ).fetchone()["id"]
            connection.execute(
                """
                INSERT INTO Taikai
                    (title, hizuke, zikann, demoday, syou, taikai_ruuru, gaiyou)
                VALUES ('別大会', '2027-01-01', '10:00', '2027-01-02', '賞', '規則', '概要')
                """
            )
            other_event_id = connection.execute(
                "SELECT id FROM Taikai WHERE title = '別大会'"
            ).fetchone()["id"]
            connection.execute(
                "INSERT INTO teams (taikai_id, name) VALUES (?, ?)",
                (other_event_id, "別大会のチーム"),
            )
            other_event_team_id = connection.execute(
                "SELECT id FROM teams WHERE name = '別大会のチーム'"
            ).fetchone()["id"]
            connection.commit()

        for invalid_team_id in (unjoined_team_id, other_event_team_id):
            denied = self.client.post(
                f"/hackathons/{self.internal_event_id}/entries",
                data={"entry_category": "team", "team_id": invalid_team_id},
                follow_redirects=True,
            )
            self.assertIn("入力内容を確認してください。".encode(), denied.data)

        accepted = self.client.post(
            f"/hackathons/{self.internal_event_id}/entries",
            data={"entry_category": "team", "team_id": joined_team_id},
        )
        self.assertEqual(accepted.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            entry = connection.execute(
                """
                SELECT team_id, entry_category, user_id FROM entries
                WHERE taikai_id = ?
                """,
                (self.internal_event_id,),
            ).fetchone()
        self.assertEqual(entry, (joined_team_id, "team", None))

    def test_team_creation_join_request_approval_and_leader_controls(self):
        leader_id = self.register_and_login("leader@example.com")
        self.assertEqual(self.client.get("/teams/create").status_code, 200)
        self.assertEqual(self.client.get("/teams/join").status_code, 200)
        create_response = self.client.post(
            "/teams/create",
            data={
                "event_key": f"internal:{self.internal_event_id}",
                "name": "テストチーム",
                "description": "プロダクト開発チーム",
                "is_recruiting": "y",
                "recruiting_role": "デザイナー",
            },
        )
        self.assertEqual(create_response.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            team_id, invite_code = connection.execute(
                "SELECT id, invite_code FROM teams WHERE name = 'テストチーム'"
            ).fetchone()
            leader_member = connection.execute(
                "SELECT role, status FROM team_members WHERE team_id = ? AND user_id = ?",
                (team_id, leader_id),
            ).fetchone()
        self.assertEqual(leader_member, ("leader", "joined"))
        detail = self.client.get(f"/teams/{team_id}")
        self.assertIn(invite_code.encode(), detail.data)

        applicant_client = app.test_client()
        applicant_id = self.register_and_login("applicant@example.com", applicant_client)
        self.assertGreater(applicant_id, 0)
        team_list = applicant_client.get("/teams")
        self.assertIn("テストチーム".encode(), team_list.data)
        requested = applicant_client.post(f"/teams/{team_id}/request")
        self.assertEqual(requested.status_code, 302)
        pending = self.client.get(f"/teams/{team_id}")
        self.assertIn("参加者".encode(), pending.data)

        denied_manager = applicant_client.post(
            f"/teams/{team_id}/requests/{applicant_id}/approve"
        )
        self.assertEqual(denied_manager.status_code, 403)
        approved = self.client.post(
            f"/teams/{team_id}/requests/{applicant_id}/approve"
        )
        self.assertEqual(approved.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            status = connection.execute(
                "SELECT status FROM team_members WHERE team_id = ? AND user_id = ?",
                (team_id, applicant_id),
            ).fetchone()[0]
        self.assertEqual(status, "joined")

        part = self.client.post(
            f"/teams/{team_id}/members/{applicant_id}/part",
            data={"part": "Frontend"},
        )
        self.assertEqual(part.status_code, 302)
        settings = self.client.post(
            f"/teams/{team_id}/settings",
            data={"recruiting_role": "Backend"},
        )
        self.assertEqual(settings.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            role, recruiting = connection.execute(
                "SELECT recruiting_role, is_recruiting FROM teams WHERE id = ?",
                (team_id,),
            ).fetchone()
            member_part = connection.execute(
                "SELECT part FROM team_members WHERE team_id = ? AND user_id = ?",
                (team_id, applicant_id),
            ).fetchone()[0]
        self.assertEqual((role, recruiting, member_part), ("Backend", 0, "Frontend"))

        transferred = self.client.post(
            f"/teams/{team_id}/members/{applicant_id}/role",
            data={"role": "leader"},
        )
        self.assertEqual(transferred.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            roles = connection.execute(
                "SELECT user_id, role FROM team_members WHERE team_id = ? ORDER BY user_id",
                (team_id,),
            ).fetchall()
        self.assertEqual(dict(roles), {leader_id: "member", applicant_id: "leader"})
        self.assertEqual(
            self.client.post(
                f"/teams/{team_id}/settings",
                data={"recruiting_role": "Unauthorized"},
            ).status_code,
            403,
        )
        regenerated = applicant_client.post(
            f"/teams/{team_id}/invite-code/regenerate",
            data={"submit": "送信"},
        )
        self.assertEqual(regenerated.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            new_invite_code = connection.execute(
                "SELECT invite_code FROM teams WHERE id = ?",
                (team_id,),
            ).fetchone()[0]
        self.assertNotEqual(new_invite_code, invite_code)
        removed = applicant_client.post(
            f"/teams/{team_id}/members/{leader_id}/remove",
            data={"submit": "送信"},
        )
        self.assertEqual(removed.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM team_members WHERE team_id = ? AND user_id = ?",
                    (team_id, leader_id),
                ).fetchone()
            )

    def test_invite_code_adds_user_to_team(self):
        self.register_and_login("leader@example.com")
        self.client.post(
            "/teams/create",
            data={
                "event_key": f"external:{self.external_event_id}",
                "name": "外部大会チーム",
                "is_recruiting": "",
            },
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            team_id, invite_code = connection.execute(
                "SELECT id, invite_code FROM teams WHERE name = '外部大会チーム'"
            ).fetchone()

        member_client = app.test_client()
        member_id = self.register_and_login("invited@example.com", member_client)
        joined = member_client.post(
            "/teams/join",
            data={"invite_code": invite_code},
        )
        self.assertEqual(joined.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            team_id_saved, role, status = connection.execute(
                "SELECT team_id, role, status FROM team_members WHERE user_id = ?",
                (member_id,),
            ).fetchone()
        self.assertEqual((team_id_saved, role, status), (team_id, "member", "joined"))

    def test_organizer_event_entry_submission_and_award_flow(self):
        self.register_and_login("organizer@example.com")
        self.assertEqual(self.client.get("/organizer").status_code, 200)
        self.assertEqual(self.client.get("/organizer/events/new").status_code, 200)
        created = self.client.post(
            "/organizer/events/new",
            data={
                "title": "主催テスト大会",
                "hizuke": "2027-03-01",
                "zikann": "10:00",
                "demoday": "2027-03-02",
                "is_published": "y",
                "syou": "最優秀賞",
                "taikai_ruuru": "期間内に作品を提出してください。",
                "gaiyou": "新しい大会の概要",
            },
        )
        self.assertEqual(created.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            event_id, organizer_id = connection.execute(
                "SELECT id, organizer_id FROM Taikai WHERE title = '主催テスト大会'"
            ).fetchone()
        self.assertGreater(organizer_id, 0)
        self.assertEqual(self.client.get(f"/organizer/events/{event_id}").status_code, 200)
        self.assertEqual(
            self.client.get(f"/organizer/events/{event_id}/edit").status_code,
            200,
        )
        edited_event = self.client.post(
            f"/organizer/events/{event_id}/edit",
            data={
                "title": "主催テスト大会",
                "hizuke": "2027-03-01",
                "zikann": "10:00",
                "demoday": "2027-03-02",
                "is_published": "y",
                "syou": "最優秀賞",
                "taikai_ruuru": "期間内に作品を提出してください。",
                "gaiyou": "更新した大会概要",
            },
        )
        self.assertEqual(edited_event.status_code, 302)

        participant = app.test_client()
        self.register_and_login("submitter@example.com", participant)
        created_team = participant.post(
            "/teams/create",
            data={
                "event_key": f"internal:{event_id}",
                "name": "作品テストチーム",
                "description": "継続開発のテストチーム",
            },
        )
        self.assertEqual(created_team.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            team_id = connection.execute(
                "SELECT id FROM teams WHERE name = '作品テストチーム'"
            ).fetchone()[0]
        participant.post(
            f"/hackathons/{event_id}/entries",
            data={"entry_category": "team", "team_id": str(team_id)},
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            entry_id = connection.execute(
                "SELECT id FROM entries WHERE taikai_id = ?",
                (event_id,),
            ).fetchone()[0]

        forbidden = participant.get(f"/organizer/events/{event_id}")
        self.assertEqual(forbidden.status_code, 403)
        approved = self.client.post(
            f"/organizer/events/{event_id}/entries/{entry_id}/status",
            data={"status": "approved"},
        )
        self.assertEqual(approved.status_code, 302)
        self.assertEqual(participant.get(f"/entries/{entry_id}/submission").status_code, 200)

        submitted = participant.post(
            f"/entries/{entry_id}/submission",
            data={
                "product_title": "テスト作品",
                "summary": "作品の概要です。",
                "repo_url": "https://github.com/example/project",
                "demo_url": "https://example.com/demo",
            },
        )
        self.assertEqual(submitted.status_code, 302)
        updated = participant.post(
            f"/entries/{entry_id}/submission",
            data={
                "product_title": "更新後のテスト作品",
                "summary": "更新した概要です。",
                "publish_publicly": "y",
            },
        )
        self.assertEqual(updated.status_code, 302)

        added_prize = self.client.post(
            f"/organizer/events/{event_id}/prizes",
            data={
                "title": "最優秀賞",
                "prize_type": "cash",
                "amount": "50000",
                "winner_count": "1",
                "reward_detail": "賞金5万円",
            },
        )
        self.assertEqual(added_prize.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            prize_id, submission_id = connection.execute(
                """
                SELECT hackathon_prizes.id, submissions.id
                FROM hackathon_prizes, submissions
                WHERE hackathon_prizes.taikai_id = ? AND submissions.taikai_id = ?
                """,
                (event_id, event_id),
            ).fetchone()
        edited_prize = self.client.post(
            f"/organizer/events/{event_id}/prizes/{prize_id}/edit",
            data={
                "title": "更新した最優秀賞",
                "prize_type": "cash",
                "amount": "60000",
                "winner_count": "1",
                "reward_detail": "賞金6万円",
            },
        )
        self.assertEqual(edited_prize.status_code, 302)
        self.assertEqual(
            self.client.get(
                f"/organizer/events/{event_id}/prizes/{prize_id}/edit"
            ).status_code,
            200,
        )
        self.assertEqual(
            participant.get(
                f"/organizer/events/{event_id}/prizes/{prize_id}/edit"
            ).status_code,
            403,
        )
        awarded = self.client.post(
            f"/organizer/events/{event_id}/awards",
            data={
                "prize_id": str(prize_id),
                "submission_id": str(submission_id),
                "comment": "素晴らしい作品です。",
            },
        )
        self.assertEqual(awarded.status_code, 302)
        public_detail = participant.get(f"/hackathons/internal/{event_id}")
        self.assertIn("更新後のテスト作品".encode(), public_detail.data)
        self.assertIn("受賞結果".encode(), public_detail.data)
        self.assertIn("素晴らしい作品です。".encode(), public_detail.data)

        with sqlite3.connect(app.config["DATABASE"]) as connection:
            submission_id = connection.execute(
                "SELECT id FROM submissions WHERE entry_id = ?",
                (entry_id,),
            ).fetchone()[0]
        gallery = participant.get("/projects")
        self.assertEqual(gallery.status_code, 200)
        self.assertIn("更新後のテスト作品".encode(), gallery.data)
        public_project = participant.get(f"/projects/{submission_id}")
        self.assertEqual(public_project.status_code, 200)
        self.assertIn("作品テストチーム".encode(), public_project.data)
        self.assertIn("更新した最優秀賞".encode(), public_project.data)
        self.assertNotIn("submitter@example.com".encode(), public_project.data)

        with sqlite3.connect(app.config["DATABASE"]) as connection:
            connection.execute(
                "UPDATE Taikai SET submission_deadline = ? WHERE id = ?",
                ("2000-01-01T00:00:00", event_id),
            )
        rejected_late_edit = participant.post(
            f"/entries/{entry_id}/submission",
            data={
                "product_title": "締切後に変更された作品",
                "summary": "締切後の変更",
            },
        )
        self.assertEqual(rejected_late_edit.status_code, 403)
        withdrawn = participant.post(
            f"/entries/{entry_id}/publication",
            data={},
        )
        self.assertEqual(withdrawn.status_code, 302)
        self.assertEqual(
            participant.get(f"/projects/{submission_id}").status_code,
            404,
        )
        restored = participant.post(
            f"/entries/{entry_id}/publication",
            data={"publish_publicly": "y"},
        )
        self.assertEqual(restored.status_code, 302)
        self.assertEqual(
            participant.get(f"/projects/{submission_id}").status_code,
            200,
        )
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT product_title FROM submissions WHERE id = ?",
                    (submission_id,),
                ).fetchone()[0],
                "更新後のテスト作品",
            )

        duplicate_award = self.client.post(
            f"/organizer/events/{event_id}/awards",
            data={
                "prize_id": str(prize_id),
                "submission_id": str(submission_id),
            },
            follow_redirects=True,
        )
        self.assertIn("すでにこの賞を受賞".encode(), duplicate_award.data)

    def test_external_event_owner_can_publish_and_edit(self):
        self.register_and_login("external-owner@example.com")
        self.assertEqual(self.client.get("/organizer/external/new").status_code, 403)
        self.set_admin("external-owner@example.com")
        self.assertEqual(self.client.get("/organizer/external/new").status_code, 200)
        created = self.client.post(
            "/organizer/external/new",
            data={
                "title": "掲載する外部大会",
                "external_url": "https://events.example.org",
                "hizuke": "2027-04-01",
                "zikann": "09:00",
                "demoday": "2027-04-02",
                "syou": "賞品あり",
                "taikai_ruuru": "公式ページを確認してください。",
                "gaiyou": "外部イベントの概要",
            },
        )
        self.assertEqual(created.status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as connection:
            event_id, created_by = connection.execute(
                "SELECT id, created_by FROM Taikaikizon WHERE title = '掲載する外部大会'"
            ).fetchone()
        self.assertGreater(created_by, 0)
        self.assertEqual(self.client.get(f"/organizer/external/{event_id}/edit").status_code, 200)

        other_client = app.test_client()
        self.register_and_login("other-user@example.com", other_client)
        self.assertEqual(
            other_client.get(f"/organizer/external/{event_id}/edit").status_code,
            403,
        )

        updated = self.client.post(
            f"/organizer/external/{event_id}/edit",
            data={
                "title": "更新した外部大会",
                "external_url": "https://events.example.org/updated",
                "hizuke": "2027-04-01",
                "gaiyou": "更新後の概要",
            },
        )
        self.assertEqual(updated.status_code, 302)
        public_event = self.client.get(f"/hackathons/external/{event_id}")
        self.assertIn("更新した外部大会".encode(), public_event.data)
        self.assertIn("外部大会情報を編集".encode(), public_event.data)

    def test_existing_database_migration_preserves_external_events(self):
        legacy_database = Path(self.temp_dir.name) / "legacy.db"
        with sqlite3.connect(legacy_database) as connection:
            connection.execute(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name VARCHAR(100) NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    bio TEXT,
                    skills TEXT,
                    github_url VARCHAR(255),
                    portfolio_url VARCHAR(255),
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES ('既存ユーザー', 'existing@example.com', 'password-hash')
                """
            )
            connection.execute(
                """
                CREATE TABLE Taikai (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    organizer_id INTEGER,
                    title VARCHAR(200) NOT NULL,
                    hizuke VARCHAR(20) NOT NULL,
                    zikann VARCHAR(20) NOT NULL,
                    demoday VARCHAR(20) NOT NULL,
                    syou TEXT NOT NULL,
                    taikai_ruuru TEXT NOT NULL,
                    gaiyou TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                INSERT INTO Taikai
                    (organizer_id, title, hizuke, zikann, demoday, syou, taikai_ruuru, gaiyou)
                VALUES (1, '既存主催大会', '2027-01-01', '10:00', '2027-01-02', '賞', '規則', '概要')
                """
            )
            connection.execute(
                """
                CREATE TABLE submissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    taikai_id INTEGER NOT NULL,
                    entry_id INTEGER NOT NULL UNIQUE,
                    product_title VARCHAR(200) NOT NULL,
                    summary TEXT NOT NULL,
                    repo_url VARCHAR(500),
                    demo_url VARCHAR(500),
                    slide_url VARCHAR(500),
                    video_url VARCHAR(500),
                    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                INSERT INTO submissions
                    (taikai_id, entry_id, product_title, summary)
                VALUES (1, 1, '移行前の作品', '既存作品の概要')
                """
            )
            connection.execute(
                """
                CREATE TABLE Taikaikizon (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title VARCHAR(200) NOT NULL,
                    external_url VARCHAR(500),
                    hizuke VARCHAR(20) NOT NULL,
                    zikann VARCHAR(20),
                    demoday VARCHAR(20),
                    syou TEXT,
                    taikai_ruuru TEXT,
                    gaiyou TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                INSERT INTO Taikaikizon
                    (title, hizuke, gaiyou)
                VALUES ('既存外部大会', '2027-05-01', '移行前からあるイベント')
                """
            )
        app.config["DATABASE"] = str(legacy_database)

        response = self.client.get("/")
        self.assertIn("既存外部大会".encode(), response.data)
        with sqlite3.connect(legacy_database) as connection:
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(Taikaikizon)")
            }
            user_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
            taikai_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(Taikai)")
            }
            submission_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(submissions)")
            }
            existing_event = connection.execute(
                "SELECT title FROM Taikaikizon WHERE id = 1"
            ).fetchone()
            existing_user = connection.execute(
                "SELECT role, totp_secret, totp_enabled FROM users WHERE id = 1"
            ).fetchone()
            existing_taikai = connection.execute(
                "SELECT title, is_published, submission_deadline FROM Taikai WHERE id = 1"
            ).fetchone()
            existing_submission = connection.execute(
                "SELECT product_title, is_public FROM submissions WHERE id = 1"
            ).fetchone()
        self.assertIn("created_by", columns)
        self.assertTrue({"role", "totp_secret", "totp_enabled", "totp_last_counter"} <= user_columns)
        self.assertTrue({"is_published", "submission_deadline"} <= taikai_columns)
        self.assertIn("is_public", submission_columns)
        self.assertEqual(existing_event, ("既存外部大会",))
        self.assertEqual(existing_user, ("participant", None, 0))
        self.assertEqual(existing_taikai, ("既存主催大会", 1, None))
        self.assertEqual(existing_submission, ("移行前の作品", 0))


if __name__ == "__main__":
    unittest.main()
