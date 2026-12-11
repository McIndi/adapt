"""Bind an existing account only after an operator verifies its OIDC identity."""
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ...config import AdaptConfig
from ...storage import OIDCIdentity, User, init_database


def run_link_oidc_user(root: Path, username: str, issuer: str, subject: str) -> bool:
    issuer = issuer.rstrip("/")
    if not issuer or not subject.strip():
        print("Issuer and subject must not be empty")
        return False
    engine = init_database(AdaptConfig(root=root).db_path)
    try:
        with Session(engine) as db:
            user = db.exec(select(User).where(User.username == username)).first()
            if user is None:
                print(f"User '{username}' not found")
                return False
            existing = db.exec(select(OIDCIdentity).where(
                OIDCIdentity.issuer == issuer, OIDCIdentity.subject == subject,
            )).first()
            if existing is not None and existing.user_id == user.id:
                print(f"OIDC identity is already linked to '{username}'")
                return True
            db.add(OIDCIdentity(issuer=issuer, subject=subject, user_id=user.id))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                print("The user or OIDC identity is already linked; no binding was changed")
                return False
        print(f"Linked OIDC identity to '{username}'")
        return True
    finally:
        engine.dispose()
