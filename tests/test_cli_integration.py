import subprocess
import sys

from fastapi.testclient import TestClient

from adapt.app import create_app
from adapt.commands.admin import run_create_permissions
from adapt.commands.admin.change_password import run_change_password
from adapt.commands.admin.set_user_active import run_set_user_active
from adapt.auth.password import hash_password, verify_password
from adapt.auth.session import create_session
from adapt.commands.check import run_check
from adapt.commands.list_endpoints import run_list_endpoints
from adapt.config import AdaptConfig
from adapt.storage import DBSession, OIDCIdentity, User, init_database
from sqlmodel import Session, select


def _seed_workspace(root):
    # Include a media extension to exercise MediaPlugin cache reads during discovery.
    (root / "data.csv").write_text("name,age\nAlice,30\nBob,25\n")
    (root / "clip.mp3").write_bytes(b"not-a-real-mp3")


def test_link_oidc_user_cli_binds_only_the_explicit_identity(tmp_path):
    config = AdaptConfig(root=tmp_path)
    config.oidc["issuer"] = "https://identity.example/realm"
    config.load_from_file()
    engine = init_database(AdaptConfig(root=tmp_path).db_path)
    with Session(engine) as db:
        db.add(User(username="existing", password_hash=hash_password("pw")))
        db.add(User(username="other", password_hash=hash_password("pw")))
        db.commit()
    def link(username, subject, *options):
        return subprocess.run([
            sys.executable, "-m", "adapt", "admin", "link-oidc-user", str(tmp_path),
            "--username", username, "--issuer", "https://identity.example/realm", "--subject", subject, *options,
        ], capture_output=True, text=True)
    try:
        result = link("existing", "verified-subject")
        assert result.returncode == 0, result.stderr
        assert "Linked OIDC identity" in result.stdout
        assert link("existing", "verified-subject").returncode == 0
        assert link("other", "verified-subject").returncode == 1
        assert link("existing", "different-subject").returncode == 1
        assert link("missing", "new-subject").returncode == 1
        assert link("existing", "different-subject", "--replace").returncode == 0
        assert link("other", "different-subject", "--replace").returncode == 1
        with Session(engine) as db:
            bindings = db.exec(select(OIDCIdentity)).all()
            assert len(bindings) == 1
            assert bindings[0].subject == "different-subject"
            assert db.get(User, bindings[0].user_id).username == "existing"
    finally:
        engine.dispose()


def test_run_check_discovers_media_without_cache_table_error(tmp_path, capsys):
    _seed_workspace(tmp_path)

    run_check(tmp_path)

    output = capsys.readouterr().out
    assert "Document root:" in output
    assert "Discovered" in output


def test_run_list_endpoints_discovers_media_without_cache_table_error(tmp_path, capsys):
    _seed_workspace(tmp_path)

    run_list_endpoints(tmp_path)

    output = capsys.readouterr().out
    assert "/api/data" in output


def test_run_list_endpoints_lists_file_resources_as_top_level(tmp_path, capsys):
    (tmp_path / "notes.txt").write_text("hello")

    run_list_endpoints(tmp_path)

    output = capsys.readouterr().out
    assert "/notes" in output
    assert "/api/notes" not in output
    assert "/ui/notes" not in output


def test_run_list_endpoints_uses_mounted_plugin_routes(tmp_path, capsys):
    """List sheet routes and omit guessed routes for Python files with no router."""
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.active.title = "North"
    workbook.active.append(["name"])
    workbook.create_sheet("South").append(["name"])
    workbook.save(tmp_path / "regions.xlsx")

    package = tmp_path / "commands" / "admin"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("# Package marker, not an endpoint.\n")

    run_list_endpoints(tmp_path)

    paths = set(capsys.readouterr().out.splitlines())
    assert "/api/regions/North" in paths
    assert "/schema/regions/South" in paths
    assert "/ui/regions.xlsx/North" in paths
    assert not any("commands/admin/__init__" in path for path in paths)

    app = create_app(
        AdaptConfig(root=tmp_path, search_on_startup=False, mcp_enabled=False)
    )
    client = TestClient(app)
    assert client.get("/schema/regions/South").status_code != 404
    assert client.get("/schema/commands/admin/__init__").status_code == 404


def test_run_list_endpoints_lists_custom_python_router_paths(tmp_path, capsys):
    handler = tmp_path / "hello.py"
    handler.write_text(
        "from fastapi import APIRouter\n"
        "router = APIRouter()\n"
        "@router.get('/world')\n"
        "def world():\n"
        "    return {'hello': 'world'}\n"
    )

    run_list_endpoints(tmp_path)

    paths = set(capsys.readouterr().out.splitlines())
    assert "/api/hello/world" in paths
    assert "/api/hello.py/world" in paths
    assert "/schema/hello" not in paths
    assert "/ui/hello" not in paths


def test_run_check_warns_on_reserved_namespace_for_file_resources(tmp_path, capsys):
    (tmp_path / "health.txt").write_text("ok")

    run_check(tmp_path)

    output = capsys.readouterr().out
    assert "shadows the built-in /health route" in output


def test_run_create_permissions_all_with_media_does_not_crash(tmp_path, capsys):
    _seed_workspace(tmp_path)

    run_create_permissions(
        root=tmp_path,
        resources=["__all__"],
        all_group_name="all-rw",
        read_group_name="all-ro",
    )

    output = capsys.readouterr().out
    assert "Using all" in output
    assert "Permissions and groups created successfully." in output


def test_run_change_password_replaces_password_and_revokes_sessions(tmp_path, capsys):
    engine = init_database(AdaptConfig(root=tmp_path).db_path)
    with Session(engine) as db:
        user = User(username="cli_user", password_hash=hash_password("old-password"))
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_session(db, user.id)

    run_change_password(
        root=tmp_path,
        username="cli_user",
        password="New!Secure-Phrase4",
        password_confirm="New!Secure-Phrase4",
    )

    assert "revoked all browser sessions" in capsys.readouterr().out
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == "cli_user")).one()
        assert verify_password("New!Secure-Phrase4", user.password_hash)
        assert db.exec(select(DBSession).where(DBSession.token == token)).first() is None


def test_run_set_user_active_deactivates_and_reactivates_user(tmp_path, capsys):
    engine = init_database(AdaptConfig(root=tmp_path).db_path)
    with Session(engine) as db:
        user = User(username="cli_user", password_hash=hash_password("password"))
        db.add(user)
        db.commit()
        db.refresh(user)
        create_session(db, user.id)

    run_set_user_active(tmp_path, "cli_user", False)
    assert "Deactivated user 'cli_user' and revoked 1 browser session(s)" in capsys.readouterr().out
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == "cli_user")).one()
        assert user.is_active is False
        assert db.exec(select(DBSession).where(DBSession.user_id == user.id)).all() == []

    run_set_user_active(tmp_path, "cli_user", True)
    assert "Activated user 'cli_user'" in capsys.readouterr().out
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == "cli_user")).one()
        assert user.is_active is True


def test_addsuperuser_weak_password_exits_nonzero_without_creating_user(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "adapt",
            "addsuperuser",
            str(tmp_path),
            "--username",
            "admin",
            "--password",
            "password",
            "--password-confirm",
            "password",
        ],
        input="",
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Choose a stronger password" in result.stdout

    engine = init_database(AdaptConfig(root=tmp_path).db_path)
    with Session(engine) as db:
        assert db.exec(select(User).where(User.username == "admin")).first() is None
