"""OIDC resource-server and browser SSO tests. Uses a local RSA key, not Keycloak."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from sqlmodel import Session, select

from adapt.api_keys import create_api_key_record
from adapt.app import create_app
from adapt.auth.dependencies import get_current_user
from adapt.auth.oidc import (
    OIDC_STATE_COOKIE,
    OIDC_VERIFIER_COOKIE,
    clear_oidc_caches,
    sync_oidc_user,
)
from adapt.auth.password import hash_password, unusable_password_hash, verify_password
from adapt.auth.session import create_session
from adapt.config import AdaptConfig
from adapt.security import CSRF_COOKIE_NAME, generate_csrf_token, requires_csrf_validation
from adapt.storage import APIKey, DBSession, Group, GroupPermission, OIDCIdentity, Permission, User, UserGroup, init_database

ISSUER = "https://keycloak.example.com/realms/prod"
PUBLIC_URL = "https://adapt.example.com"
CLIENT_ID = "adapt-web"


@pytest.fixture
def rsa_pair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    jwk = RSAAlgorithm.to_jwk(public_key, as_dict=True)
    jwk["kid"] = "test-key"
    return private_key, {"keys": [jwk]}


@pytest.fixture
def oidc_config(tmp_path):
    config = AdaptConfig(root=tmp_path)
    config.mcp_enabled = True
    config.oidc.update({
        "issuer": ISSUER,
        "client_id": CLIENT_ID,
        "client_secret": "web-secret",
        "public_url": PUBLIC_URL,
        "audience": PUBLIC_URL,
        "local_login": True,
    })
    return config


@pytest.fixture(autouse=True)
def _clear_oidc_cache():
    clear_oidc_caches()
    yield
    clear_oidc_caches()


def _mint(private_key, claims, *, expired=False, audience=PUBLIC_URL):
    now = datetime.now(tz=timezone.utc)
    payload = {
        "iss": ISSUER,
        "aud": audience,
        "exp": now + timedelta(hours=1),
        "iat": now,
        "sub": "alice-subject",
        "preferred_username": "alice",
        "groups": ["/products_readonly"],
        "realm_access": {"roles": []},
    }
    payload.update(claims)
    if expired:
        payload["exp"] = now - timedelta(minutes=5)
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-key"})


def _patch_jwks(monkeypatch, jwks):
    monkeypatch.setattr("adapt.auth.oidc.fetch_jwks", lambda config: jwks)
    monkeypatch.setattr(
        "adapt.auth.oidc.fetch_oidc_metadata",
        lambda config: {
            "issuer": ISSUER,
            "jwks_uri": f"{ISSUER}/protocol/openid-connect/certs",
            "authorization_endpoint": f"{ISSUER}/protocol/openid-connect/auth",
            "token_endpoint": f"{ISSUER}/protocol/openid-connect/token",
            "end_session_endpoint": f"{ISSUER}/protocol/openid-connect/logout",
        },
    )


def _request(app, headers=None, cookies=None):
    request = MagicMock()
    request.app.state.db_engine = app.state.db_engine
    request.app.state.config = app.state.config
    request.headers = headers or {}
    request.cookies = cookies or {}
    return request


def test_jwt_success_creates_user(tmp_path, rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        db.add(Group(name="products_readonly"))
        db.commit()
    app = create_app(oidc_config)
    token = _mint(private_key, {})
    user = get_current_user(_request(app, headers={"authorization": f"Bearer {token}"}))
    assert user is not None
    assert user.username == "alice"
    assert verify_password("anything", user.password_hash) is False
    with Session(engine) as db:
        memberships = db.exec(select(UserGroup).where(UserGroup.user_id == user.id)).all()
        assert len(memberships) == 1
        assert memberships[0].oidc_managed is True


def test_jwt_bad_audience_rejected(tmp_path, rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    init_database(oidc_config.db_path)
    app = create_app(oidc_config)
    token = _mint(private_key, {}, audience="https://other.example")
    assert get_current_user(_request(app, headers={"authorization": f"Bearer {token}"})) is None


def test_oidc_cannot_inherit_local_account_by_username(rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    app = create_app(oidc_config)
    with Session(app.state.db_engine) as db:
        local = User(username="alice", password_hash=hash_password("local-password"), is_superuser=True)
        group = Group(name="local-access")
        db.add(local)
        db.add(group)
        db.commit()
        db.add(UserGroup(user_id=local.id, group_id=group.id))
        db.commit()
        local_id, original_hash = local.id, local.password_hash
    client = TestClient(app)
    token = _mint(private_key, {"sub": "unrelated-identity"})
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    with Session(app.state.db_engine) as db:
        local = db.get(User, local_id)
        assert local.is_superuser is True
        assert local.password_hash == original_hash
        assert len(db.exec(select(UserGroup).where(UserGroup.user_id == local_id)).all()) == 1
        assert db.exec(select(OIDCIdentity)).all() == []


def test_oidc_subject_binding_survives_rename_and_rejects_reused_username(rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    app = create_app(oidc_config)
    client = TestClient(app)
    def who(claims):
        return client.get("/auth/me", headers={"Authorization": f"Bearer {_mint(private_key, claims)}"})
    first = who({})
    assert first.status_code == 200
    original = first.json()
    renamed = who({"preferred_username": "renamed"})
    assert renamed.status_code == 200
    assert renamed.json()["id"] == original["id"]
    assert who({"sub": "different-subject"}).status_code == 401
    # Reopen the app to prove the binding is stored, not held in process memory.
    restarted = TestClient(create_app(oidc_config))
    token = _mint(private_key, {"preferred_username": "another-name"})
    assert restarted.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["id"] == original["id"]


def test_oidc_subject_is_scoped_to_issuer(oidc_config):
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        first = sync_oidc_user(db, oidc_config, {"iss": ISSUER, "sub": "subject", "preferred_username": "alice"})
        assert first is not None
        original_id = first.id
        oidc_config.oidc["issuer"] = "https://different.example/realms/prod"
        assert sync_oidc_user(db, oidc_config, {"iss": oidc_config.oidc_issuer(), "sub": "subject", "preferred_username": "alice"}) is None
        second = sync_oidc_user(db, oidc_config, {"iss": oidc_config.oidc_issuer(), "sub": "subject", "preferred_username": "bob"})
        assert second is not None and second.id != original_id


def test_existing_oidc_account_requires_explicit_binding_after_upgrade(tmp_path, oidc_config):
    import sqlite3
    from adapt.commands.admin.link_oidc_user import run_link_oidc_user

    oidc_config.db_path.parent.mkdir(parents=True)
    with sqlite3.connect(oidc_config.db_path) as db:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, "
                   "password_hash TEXT NOT NULL, is_active BOOLEAN, is_superuser BOOLEAN, created_at DATETIME)")
        db.execute("INSERT INTO users VALUES (7, 'alice', ?, 1, 0, '2026-01-01')", (unusable_password_hash(),))
    engine = init_database(oidc_config.db_path)
    claims = {"iss": ISSUER, "sub": "verified-subject", "preferred_username": "alice"}
    try:
        with Session(engine) as db:
            assert sync_oidc_user(db, oidc_config, claims) is None
            assert db.get(User, 7).username == "alice"
        oidc_config.load_from_file()
        assert run_link_oidc_user(tmp_path, "alice", ISSUER, "verified-subject")
        # Initializing an upgraded database a second time must preserve the binding.
        reopened = init_database(oidc_config.db_path)
        try:
            with Session(reopened) as db:
                assert sync_oidc_user(db, oidc_config, claims).id == 7
                db.delete(db.get(User, 7))
                db.commit()
                assert db.exec(select(OIDCIdentity)).all() == []
        finally:
            reopened.dispose()
    finally:
        engine.dispose()


def test_linked_local_admin_follows_oidc_role_grants_and_revocation(rsa_pair, oidc_config, monkeypatch):
    from adapt.commands.admin.link_oidc_user import run_link_oidc_user
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    oidc_config.load_from_file()
    app = create_app(oidc_config)
    with Session(app.state.db_engine) as db:
        user = User(username="alice", password_hash=hash_password("local"), is_superuser=True)
        group = Group(name="manual")
        db.add(user)
        db.add(group)
        db.commit()
        user_id = user.id
        db.add(UserGroup(user_id=user_id, group_id=group.id))
        db.commit()
    assert run_link_oidc_user(oidc_config.root, "alice", ISSUER, "alice-subject")
    with TestClient(app) as client:
        for roles, expected in [([], False), (["adapt-admin"], True), ([], False)]:
            token = _mint(private_key, {"realm_access": {"roles": roles}})
            response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 200
            assert response.json()["is_superuser"] is expected
    with Session(app.state.db_engine) as db:
        assert len(db.exec(select(UserGroup).where(UserGroup.user_id == user_id)).all()) == 1


@pytest.mark.parametrize("issuer,subject", [("https://wrong.example/realm", "subject"), (ISSUER, "subject "), (ISSUER, " subject"), (ISSUER, " ")])
def test_link_rejects_bad_identity_without_occupying_user_slot(oidc_config, issuer, subject):
    from adapt.commands.admin.link_oidc_user import run_link_oidc_user
    oidc_config.load_from_file()
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        db.add(User(username="alice", password_hash=unusable_password_hash()))
        db.commit()
    assert not run_link_oidc_user(oidc_config.root, "alice", issuer, subject)
    with Session(engine) as db:
        assert db.exec(select(OIDCIdentity)).all() == []
    assert run_link_oidc_user(oidc_config.root, "alice", ISSUER, "correct")
    engine.dispose()


def test_link_uses_effective_issuer_environment_override(oidc_config, monkeypatch):
    from adapt.commands.admin.link_oidc_user import run_link_oidc_user
    oidc_config.load_from_file()
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        db.add(User(username="alice", password_hash=unusable_password_hash()))
        db.commit()
    effective_issuer = "https://override.example/realm"
    monkeypatch.setenv("ADAPT_OIDC_ISSUER", effective_issuer)
    assert not run_link_oidc_user(oidc_config.root, "alice", ISSUER, "subject")
    assert run_link_oidc_user(oidc_config.root, "alice", effective_issuer, "subject")
    with Session(engine) as db:
        assert db.exec(select(OIDCIdentity)).one().issuer == effective_issuer
    engine.dispose()


def test_replace_wrong_oidc_link_resets_privileges_until_verified_login(oidc_config, rsa_pair, monkeypatch):
    from adapt.commands.admin.link_oidc_user import run_link_oidc_user
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    oidc_config.load_from_file()
    (oidc_config.root / "secret.csv").write_text("value\nrestricted\n", encoding="utf-8")
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        user = User(username="alice", password_hash=hash_password("local"), is_superuser=True)
        other = User(username="other", password_hash=unusable_password_hash())
        db.add(user)
        db.add(other)
        db.commit()
        user_id = user.id
        manual = Group(name="manual")
        managed = Group(name="managed")
        permission = Permission(resource="secret", action="read")
        db.add_all([manual, managed, permission])
        db.commit()
        manual_id, managed_id = manual.id, managed.id
        db.add(UserGroup(user_id=user_id, group_id=manual_id, oidc_managed=False))
        db.add(UserGroup(user_id=user_id, group_id=managed_id, oidc_managed=True))
        db.add(GroupPermission(group_id=managed_id, permission_id=permission.id))
        # Simulate a bad binding created before issuer validation existed.
        db.add(OIDCIdentity(user_id=user.id, issuer="https://typo.example", subject="wrong "))
        db.add(OIDCIdentity(user_id=other.id, issuer=ISSUER, subject="occupied"))
        db.commit()
        session_token = create_session(db, user.id)
        raw_key, _ = create_api_key_record(db, user.id, "old identity", None)
    def snapshot():
        with Session(engine) as db:
            binding = db.exec(select(OIDCIdentity).where(OIDCIdentity.user_id == user_id)).one()
            return (
                (binding.issuer, binding.subject), db.get(User, user_id).is_superuser,
                sorted((row.group_id, row.oidc_managed) for row in db.exec(select(UserGroup).where(UserGroup.user_id == user_id)).all()),
                [row.token for row in db.exec(select(DBSession).where(DBSession.user_id == user_id)).all()],
                [(row.id, row.is_active) for row in db.exec(select(APIKey).where(APIKey.user_id == user_id)).all()],
            )
    before = snapshot()
    for subject, replace in [("correct", False), ("occupied", True)]:
        assert not run_link_oidc_user(oidc_config.root, "alice", ISSUER, subject, replace=replace)
        assert snapshot() == before
    with Session(engine) as db:
        assert db.exec(select(DBSession).where(DBSession.token == session_token)).first() is not None
        assert db.exec(select(OIDCIdentity).where(OIDCIdentity.user_id == user_id)).one().subject == "wrong "
    assert run_link_oidc_user(oidc_config.root, "alice", ISSUER, "correct", replace=True)
    with Session(engine) as db:
        assert db.get(User, user_id).is_superuser is False
        memberships = db.exec(select(UserGroup).where(UserGroup.user_id == user_id)).all()
        assert [(row.group_id, row.oidc_managed) for row in memberships] == [(manual_id, False)]
        assert db.exec(select(DBSession).where(DBSession.user_id == user_id)).all() == []
        assert all(not row.is_active for row in db.exec(select(APIKey).where(APIKey.user_id == user_id)).all())
    app = create_app(oidc_config)
    with TestClient(app) as client:
        assert client.get("/auth/me", headers={"X-API-Key": raw_key}).status_code == 401
        client.cookies.set("adapt_session", session_token)
        assert client.get("/auth/me").status_code == 401
        client.cookies.clear()
        assert client.post("/auth/login", data={"username": "alice", "password": "local"}).status_code == 200
        assert client.get("/auth/me").json()["is_superuser"] is False
        assert client.get("/api/secret").status_code == 403
        assert client.get("/admin/users").status_code == 403
        # Session authentication takes precedence, so remove it to exercise JWT validation.
        client.cookies.clear()
        token = _mint(private_key, {
            "sub": "correct", "groups": ["/managed"], "realm_access": {"roles": ["adapt-admin"]},
        })
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/auth/me", headers=headers).json()["is_superuser"] is True
        assert client.get("/api/secret", headers=headers).status_code == 200
    with Session(engine) as db:
        memberships = db.exec(select(UserGroup).where(UserGroup.user_id == user_id)).all()
        assert {row.group_id: row.oidc_managed for row in memberships} == {manual_id: False, managed_id: True}
        assert db.get(User, user_id).is_superuser is True
    with Session(engine) as db:
        assert sync_oidc_user(db, oidc_config, {"iss": ISSUER, "sub": "wrong ", "preferred_username": "alice"}) is None
        assert db.exec(select(OIDCIdentity).where(OIDCIdentity.subject == "occupied")).one().user_id != user_id
    engine.dispose()


@pytest.mark.parametrize("scenario", ["first-link", "first-link-replace", "unchanged", "rollback"])
def test_link_privilege_reset_only_commits_with_actual_replacement(oidc_config, monkeypatch, scenario):
    from sqlalchemy.exc import IntegrityError
    from adapt.commands.admin.link_oidc_user import run_link_oidc_user
    oidc_config.load_from_file()
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        user = User(username="alice", password_hash=hash_password("local"), is_superuser=True)
        manual, managed = Group(name="manual"), Group(name="managed")
        db.add_all([user, manual, managed])
        db.commit()
        user_id = user.id
        db.add(UserGroup(user_id=user_id, group_id=manual.id, oidc_managed=False))
        db.add(UserGroup(user_id=user_id, group_id=managed.id, oidc_managed=True))
        if scenario in {"unchanged", "rollback"}:
            db.add(OIDCIdentity(user_id=user_id, issuer=ISSUER, subject="old"))
        db.commit()
        create_session(db, user_id)
        create_api_key_record(db, user_id, "active", None)
    def snapshot():
        with Session(engine) as db:
            binding = db.exec(select(OIDCIdentity).where(OIDCIdentity.user_id == user_id)).first()
            return (
                (binding.issuer, binding.subject) if binding else None,
                db.get(User, user_id).is_superuser,
                sorted((row.group_id, row.oidc_managed) for row in db.exec(select(UserGroup).where(UserGroup.user_id == user_id)).all()),
                [row.token for row in db.exec(select(DBSession).where(DBSession.user_id == user_id)).all()],
                [(row.id, row.is_active) for row in db.exec(select(APIKey).where(APIKey.user_id == user_id)).all()],
            )
    before = snapshot()
    if scenario == "rollback":
        def fail_commit(self):
            raise IntegrityError("simulated constraint conflict", {}, Exception("conflict"))
        monkeypatch.setattr(Session, "commit", fail_commit)
    subject = "old" if scenario == "unchanged" else "new"
    try:
        result = run_link_oidc_user(oidc_config.root, "alice", ISSUER, subject, replace=scenario != "first-link")
        assert result is (scenario != "rollback")
        after = snapshot()
        assert after[1:] == before[1:]
        assert after[0] == (before[0] if scenario in {"unchanged", "rollback"} else (ISSUER, "new"))
    finally:
        engine.dispose()


def test_jwt_without_subject_rejected(rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    app = create_app(oidc_config)
    token = _mint(private_key, {"sub": None})
    assert TestClient(app).get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_jwt_expired_rejected(tmp_path, rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    init_database(oidc_config.db_path)
    app = create_app(oidc_config)
    token = _mint(private_key, {}, expired=True)
    assert get_current_user(_request(app, headers={"authorization": f"Bearer {token}"})) is None


def test_jwt_inactive_user_rejected(tmp_path, rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        user = User(username="alice", password_hash=unusable_password_hash(), is_active=False)
        db.add(user)
        db.commit()
        db.add(OIDCIdentity(user_id=user.id, issuer=ISSUER, subject="alice-subject"))
        db.commit()
    app = create_app(oidc_config)
    token = _mint(private_key, {})
    assert get_current_user(_request(app, headers={"authorization": f"Bearer {token}"})) is None


def test_group_sync_oidc_managed_vs_manual(tmp_path, oidc_config):
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        keep = Group(name="products_readonly")
        drop = Group(name="orders_readonly")
        extra = Group(name="manual_only")
        db.add(keep)
        db.add(drop)
        db.add(extra)
        db.commit()
        db.refresh(keep)
        db.refresh(drop)
        db.refresh(extra)
        user = User(username="alice", password_hash=unusable_password_hash(), is_active=True)
        db.add(user)
        db.commit()
        db.refresh(user)
        db.add(OIDCIdentity(user_id=user.id, issuer=ISSUER, subject="alice-subject"))
        db.add(UserGroup(user_id=user.id, group_id=keep.id, oidc_managed=True))
        db.add(UserGroup(user_id=user.id, group_id=drop.id, oidc_managed=True))
        db.add(UserGroup(user_id=user.id, group_id=extra.id, oidc_managed=False))
        db.commit()
        user = sync_oidc_user(db, oidc_config, {
            "iss": ISSUER, "sub": "alice-subject",
            "preferred_username": "alice",
            "groups": ["/products_readonly"],
            "realm_access": {"roles": ["adapt-admin"]},
        })
        assert user.is_superuser is True
        names = {
            db.get(Group, row.group_id).name: row.oidc_managed
            for row in db.exec(select(UserGroup).where(UserGroup.user_id == user.id)).all()
        }
        assert names["products_readonly"] is True
        assert names["manual_only"] is False
        assert "orders_readonly" not in names


def test_unknown_keycloak_group_is_ignored(tmp_path, oidc_config):
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        user = sync_oidc_user(db, oidc_config, {
            "iss": ISSUER, "sub": "bob-subject",
            "preferred_username": "bob",
            "groups": ["/does_not_exist"],
        })
        assert user is not None
        assert db.exec(select(UserGroup).where(UserGroup.user_id == user.id)).all() == []


def test_mcp_unauthenticated_returns_prm_challenge(tmp_path, oidc_config):
    init_database(oidc_config.db_path)
    client = TestClient(create_app(oidc_config))
    response = client.post("/mcp/")
    assert response.status_code == 401
    header = response.headers.get("www-authenticate", "")
    assert 'realm="adapt"' in header
    assert f'{PUBLIC_URL}/.well-known/oauth-protected-resource/mcp' in header


def test_mcp_api_key_still_passes_oidc_challenge(tmp_path, oidc_config):
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        user = User(username="agent", password_hash=hash_password("x"), is_active=True)
        db.add(user)
        db.commit()
        db.refresh(user)
        raw_key, _ = create_api_key_record(db, user.id, "mcp", None)
    client = TestClient(create_app(oidc_config))
    with client:
        response = client.post("/mcp/", headers={"X-API-Key": raw_key})
    assert response.status_code != 401


def test_prm_document_shape(tmp_path, oidc_config):
    init_database(oidc_config.db_path)
    client = TestClient(create_app(oidc_config))
    for path in (
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
    ):
        response = client.get(path)
        assert response.status_code == 200
        body = response.json()
        assert body["resource"] == f"{PUBLIC_URL}/mcp"
        assert body["authorization_servers"] == [ISSUER]
        assert body["bearer_methods_supported"] == ["header"]
        assert "openid" in body["scopes_supported"]


def test_prm_absent_when_oidc_off(tmp_path):
    config = AdaptConfig(root=tmp_path)
    init_database(config.db_path)
    client = TestClient(create_app(config))
    assert client.get("/.well-known/oauth-protected-resource").status_code == 404
    assert client.get("/.well-known/oauth-protected-resource/mcp").status_code == 404
    with client:
        response = client.post("/mcp/")
    authenticate = response.headers.get("www-authenticate") or ""
    assert "resource_metadata" not in authenticate


def test_oidc_login_redirect(tmp_path, oidc_config, monkeypatch):
    _patch_jwks(monkeypatch, {"keys": []})
    init_database(oidc_config.db_path)
    client = TestClient(create_app(oidc_config))
    response = client.get("/auth/oidc/login", follow_redirects=False)
    assert response.status_code == 302
    location = urlparse(response.headers["location"])
    assert location.netloc == "keycloak.example.com"
    query = parse_qs(location.query)
    assert query["client_id"] == [CLIENT_ID]
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == [f"{PUBLIC_URL}/auth/oidc/callback"]
    assert OIDC_STATE_COOKIE in response.cookies
    assert OIDC_VERIFIER_COOKIE in response.cookies


def test_oidc_callback_sets_session(tmp_path, rsa_pair, oidc_config, monkeypatch):
    private_key, jwks = rsa_pair
    _patch_jwks(monkeypatch, jwks)
    access = _mint(private_key, {})
    id_token = "id-token-value"

    def fake_exchange(config, code, verifier):
        assert code == "auth-code"
        assert verifier == "pkce-verifier"
        return {"access_token": access, "id_token": id_token}

    monkeypatch.setattr("adapt.auth.routes.exchange_code", fake_exchange)
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        db.add(Group(name="products_readonly"))
        db.commit()
    client = TestClient(create_app(oidc_config))
    client.cookies.set(OIDC_STATE_COOKIE, "abc")
    client.cookies.set(OIDC_VERIFIER_COOKIE, "pkce-verifier")
    response = client.get(
        "/auth/oidc/callback?code=auth-code&state=abc",
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert client.cookies.get("adapt_session")
    with Session(engine) as db:
        user = db.exec(select(User).where(User.username == "alice")).one()
        session = db.exec(select(DBSession).where(DBSession.user_id == user.id)).one()
        assert session.id_token == id_token


def test_local_password_login_still_works(tmp_path, oidc_config):
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        db.add(User(username="local", password_hash=hash_password("Local!Secure-Phrase1"), is_active=True))
        db.commit()
    client = TestClient(create_app(oidc_config))
    response = client.post("/auth/login", data={"username": "local", "password": "Local!Secure-Phrase1"})
    assert response.status_code == 200
    html = client.get("/auth/login")
    assert "Sign in with Keycloak" in html.text
    assert 'id="login-form"' in html.text


def test_local_login_disabled(tmp_path, oidc_config):
    oidc_config.oidc["local_login"] = False
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        db.add(User(username="local", password_hash=hash_password("Local!Secure-Phrase1"), is_active=True))
        db.commit()
    client = TestClient(create_app(oidc_config))
    response = client.post("/auth/login", data={"username": "local", "password": "Local!Secure-Phrase1"})
    assert response.status_code == 403
    html = client.get("/auth/login")
    assert "Sign in with Keycloak" in html.text
    assert 'id="login-form"' not in html.text


def test_csrf_bearer_only_post_is_exempt():
    request = MagicMock()
    request.method = "POST"
    request.cookies = {}
    request.headers = {"authorization": "Bearer abc"}
    assert requires_csrf_validation(request) is False


def test_csrf_session_plus_bearer_still_required(tmp_path):
    config = AdaptConfig(root=tmp_path)
    engine = init_database(config.db_path)
    with Session(engine) as db:
        user = User(username="sess", password_hash=hash_password("x"), is_active=True)
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_session(db, user.id)
    client = TestClient(create_app(config))
    client.cookies.set("adapt_session", token)
    client.cookies.pop(CSRF_COOKIE_NAME, None)
    response = client.put(
        "/auth/password",
        json={"current_password": "x", "new_password": "New!Secure-Phrase2"},
        headers={"Authorization": "Bearer ignore-me"},
    )
    assert response.status_code == 403
    assert "csrf" in response.json()["detail"].lower()


def test_sqlite_schema_patch_adds_columns(tmp_path):
    import sqlite3

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE usergroup (user_id INTEGER, group_id INTEGER, PRIMARY KEY (user_id, group_id))")
    conn.execute(
        "CREATE TABLE dbsession (id INTEGER PRIMARY KEY, user_id INTEGER, token TEXT, "
        "created_at TEXT, expires_at TEXT, last_active TEXT)"
    )
    conn.commit()
    conn.close()
    engine = init_database(db_path)
    with engine.connect() as connection:
        usergroup = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(usergroup)")}
        sessions = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(dbsession)")}
    assert "oidc_managed" in usergroup
    assert "id_token" in sessions


def test_logout_redirects_to_keycloak(tmp_path, oidc_config, monkeypatch):
    _patch_jwks(monkeypatch, {"keys": []})
    engine = init_database(oidc_config.db_path)
    with Session(engine) as db:
        user = User(username="alice", password_hash=unusable_password_hash(), is_active=True)
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_session(db, user.id, id_token="id-token-hint")
    client = TestClient(create_app(oidc_config))
    client.cookies.set("adapt_session", token)
    client.cookies.set(CSRF_COOKIE_NAME, generate_csrf_token())
    response = client.post("/auth/logout", headers={"X-CSRF-Token": client.cookies[CSRF_COOKIE_NAME]}, follow_redirects=False)
    assert response.status_code == 302
    assert "protocol/openid-connect/logout" in response.headers["location"]
    assert "id_token_hint" in response.headers["location"]
