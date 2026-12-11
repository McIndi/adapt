"""Bind an existing account only after an operator verifies its OIDC identity."""
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, delete

from ...config import AdaptConfig
from ...storage import APIKey, DBSession, OIDCIdentity, User, UserGroup, init_database


def run_link_oidc_user(root: Path, username: str, issuer: str, subject: str, *, replace: bool = False) -> bool:
    issuer = issuer.rstrip("/")
    if not issuer or not subject.strip():
        print("Issuer and subject must not be empty")
        return False
    if subject != subject.strip():
        print("Subject must not contain leading or trailing whitespace")
        return False
    config = AdaptConfig(root=root)
    config.load_from_file()
    if not config.oidc_issuer() or issuer != config.oidc_issuer():
        print("Issuer must match the configured OIDC issuer")
        return False
    engine = init_database(config.db_path)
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
            if existing is not None:
                print("The OIDC identity belongs to another user; no binding was changed")
                return False
            binding = db.exec(select(OIDCIdentity).where(OIDCIdentity.user_id == user.id)).first()
            if binding is not None:
                if not replace:
                    print("The user is already linked; use --replace to correct the binding")
                    return False
                binding.issuer = issuer
                binding.subject = subject
                db.add(binding)
                user.is_superuser = False
                db.add(user)
                # A wrongly linked identity may already have issued credentials.
                with db.no_autoflush:
                    db.exec(delete(UserGroup).where(UserGroup.user_id == user.id, UserGroup.oidc_managed == True))
                    db.exec(delete(DBSession).where(DBSession.user_id == user.id))
                    for key in db.exec(select(APIKey).where(APIKey.user_id == user.id)).all():
                        key.is_active = False
                        db.add(key)
            else:
                db.add(OIDCIdentity(issuer=issuer, subject=subject, user_id=user.id))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                print("The user or OIDC identity is already linked; no binding was changed")
                return False
        print(f"Linked OIDC identity to '{username}'")
        if binding is not None:
            print("Revoked all browser sessions and API keys for the replaced binding")
            print("Cleared superuser access and OIDC-managed memberships; manual memberships were preserved")
        return True
    finally:
        engine.dispose()
