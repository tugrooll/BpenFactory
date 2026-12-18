import os
import tempfile
import unittest
import importlib.util

# The application uses the project's SQLite path; auth tests exercise the real
# Flask routes and role checks. A separate temporary DB is configured before import.
from backend import database

@unittest.skipUnless(all(importlib.util.find_spec(name) for name in ('flask','flask_cors','dotenv')), 'Install requirements.txt to run Flask auth integration tests')
class AuthRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old_path = database.DB_PATH
        cls._tmp = tempfile.TemporaryDirectory()
        database.DB_PATH = os.path.join(cls._tmp.name, 'auth_test.db')
        from backend.app import app, _seed_default_accounts
        cls.app = app
        database.init_db()
        _seed_default_accounts()
        cls.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        database.DB_PATH = cls._old_path
        cls._tmp.cleanup()

    def setUp(self):
        self.client.post('/api/auth/logout')

    def test_guest_session_is_read_only(self):
        self.client.post('/api/auth/guest')
        self.assertEqual(self.client.get('/api/auth/me').json['user']['role'], 'GUEST')
        self.assertEqual(self.client.post('/api/start', json={'target': 3}).status_code, 403)
        self.assertEqual(self.client.get('/api/status').status_code, 200)

    def test_registration_creates_guest(self):
        response = self.client.post('/api/auth/register', json={'username':'newstudent','password':'StrongPass123'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json['user']['role'], 'GUEST')

    def test_admin_can_list_users_and_guest_cannot(self):
        self.client.post('/api/auth/guest')
        self.assertEqual(self.client.get('/api/admin/users').status_code, 403)
        self.client.post('/api/auth/login', json={'username':'admin','password':os.getenv('FACTORY_ADMIN_PASSWORD','Factory2026!')})
        self.assertEqual(self.client.get('/api/admin/users').status_code, 200)

if __name__ == '__main__':
    unittest.main()
