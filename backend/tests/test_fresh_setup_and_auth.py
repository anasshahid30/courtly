import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient

from app.core.security import ALGORITHM, SECRET_KEY
from app.db import SessionLocal
from app.main import app
from app.models import Case, Level, LevelProgress, User
from app.seed import seed

client = TestClient(app)


def test_startup_seeds_fresh_database_and_seed_preserves_existing_records():
    db = SessionLocal()
    original_level_title = None
    original_case_title = None
    user_id = None
    try:
        assert db.query(Level).count() == 5
        assert db.query(Case).filter(Case.slug == 'contract_breach_demo').one()

        level = db.query(Level).filter(Level.number == 1).one()
        case = db.query(Case).filter(Case.slug == 'contract_breach_demo').one()
        original_level_title = level.title
        original_case_title = case.title

        email = f'preserved_{uuid.uuid4().hex[:10]}@courtly.legal'
        user = User(email=email, password_hash='unchanged-hash', full_name='Preserved Student')
        db.add(user)
        db.commit()
        db.refresh(user)
        progress = LevelProgress(user_id=user.id, level_number=1, status='PASSED', attempts=3, best_score=91)
        db.add(progress)
        level.title = 'Existing Custom Foundation'
        case.title = 'Existing Custom Case'
        db.commit()
        user_id = user.id
        seed(db)
        db.expire_all()

        assert db.query(Level).filter(Level.number == 1).one().title == 'Existing Custom Foundation'
        assert db.query(Case).filter(Case.slug == 'contract_breach_demo').one().title == 'Existing Custom Case'
        saved_user = db.query(User).filter(User.id == user_id).one()
        assert (saved_user.email, saved_user.full_name, saved_user.password_hash) == (email, 'Preserved Student', 'unchanged-hash')
        saved_progress = db.query(LevelProgress).filter(LevelProgress.user_id == user_id, LevelProgress.level_number == 1).one()
        assert (saved_progress.status, saved_progress.attempts, saved_progress.best_score) == ('PASSED', 3, 91)
    finally:
        db.rollback()
        if original_level_title is not None:
            db.query(Level).filter(Level.number == 1).update({Level.title: original_level_title})
        if original_case_title is not None:
            db.query(Case).filter(Case.slug == 'contract_breach_demo').update({Case.title: original_case_title})
        if user_id is not None:
            db.query(LevelProgress).filter(LevelProgress.user_id == user_id).delete()
            db.query(User).filter(User.id == user_id).delete()
        db.commit()
        db.close()


def test_guest_registration_login_refresh_and_invalid_token_handling():
    guest = client.post('/api/v1/auth/guest', json={'case_slug': 'contract_breach_demo'})
    assert guest.status_code == 201
    guest_data = guest.json()
    guest_headers = {'Authorization': f"Bearer {guest_data['access_token']}"}
    me_guest = client.get('/api/v1/auth/me', headers=guest_headers)
    assert me_guest.status_code == 200
    assert me_guest.json()['role'] == 'guest'
    assert client.get('/api/v1/me/sessions', headers=guest_headers).status_code == 403

    email = f'auth_{uuid.uuid4().hex[:10]}@courtly.legal'
    password = 'FreshSetupPassword123!'
    registered = client.post('/api/v1/auth/register', json={
        'email': email, 'password': password, 'full_name': 'Auth Test Student',
    })
    assert registered.status_code == 201
    login = client.post('/api/v1/auth/login', json={'email': email, 'password': password})
    assert login.status_code == 200
    token = login.json()['access_token']
    assert client.get('/api/v1/auth/me', headers={'Authorization': f'Bearer {token}'}).status_code == 200
    assert len(client.get('/api/v1/me/progress', headers={'Authorization': f'Bearer {token}'}).json()['levels']) == 5
    assert client.get('/api/v1/me/sessions', headers={'Authorization': f'Bearer {token}'}).json() == []

    expired_token = jwt.encode(
        {'sub': str(registered.json()['id']), 'exp': datetime.now(UTC) - timedelta(minutes=1)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    assert client.get('/api/v1/auth/me', headers={'Authorization': f'Bearer {expired_token}'}).status_code == 401
    assert client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer invalid-token'}).status_code == 401
