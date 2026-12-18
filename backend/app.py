from flask import Flask, jsonify, request, send_from_directory, session
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
from flask_cors import CORS
from threading import Thread, Event, RLock
from pathlib import Path
import time, json, tempfile, os

from .production_line import ProductionLine
from . import database as store
from .vision import inspect_image
from .telemetry import InfluxWriter

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / '.env')
app = Flask(__name__, static_folder=str(BASE / 'frontend'), static_url_path='')
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
app.secret_key = os.getenv('FACTORY_SECRET_KEY', 'change-this-development-secret')
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
CORS(app)
store.init_db()
line = ProductionLine()
lock = RLock()
stop_event = Event()
influx = InfluxWriter()


def simulation_loop():
    while not stop_event.is_set():
        with lock:
            line.tick()
            snapshot = line.snapshot()
        try:
            influx.send(snapshot)
        except Exception as exc:
            app.logger.warning('InfluxDB write failed: %s', exc)
        stop_event.wait(.8)


Thread(target=simulation_loop, daemon=True).start()



@app.before_request
def require_role_for_changes():
    # Read-only pages and GET APIs are available to guests. Mutating API calls
    # require an authenticated operator or administrator.
    if request.path.startswith('/api/') and request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        public_auth = {'/api/auth/login', '/api/auth/register', '/api/auth/guest'}
        if request.path not in public_auth:
            user = session.get('user')
            if not user or user.get('role') not in {'ADMIN', 'OPERATOR'}:
                return jsonify({'error': 'This action requires an operator or administrator account.'}), 403


def _public_user(row):
    return {'id': row['id'], 'username': row['username'], 'role': row['role']}


def _seed_default_accounts():
    now = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    defaults = [
        (os.getenv('FACTORY_ADMIN_USER', 'admin'), os.getenv('FACTORY_ADMIN_PASSWORD', 'Factory2026!'), 'ADMIN'),
        (os.getenv('FACTORY_OPERATOR_USER', 'operator'), os.getenv('FACTORY_OPERATOR_PASSWORD', 'Operator2026!'), 'OPERATOR'),
    ]
    for username, password, role in defaults:
        if not store.one('SELECT id FROM users WHERE username=?', (username,)):
            store.insert('INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)',
                         (username, generate_password_hash(password), role, now))


_seed_default_accounts()

@app.post('/api/auth/login')
def auth_login():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username', '')).strip()
    password = str(data.get('password', ''))
    row = store.one('SELECT * FROM users WHERE username=? AND active=1', (username,))
    if not row or not check_password_hash(row['password_hash'], password):
        return jsonify({'error': 'Invalid username or password.'}), 401
    session.clear()
    session['user'] = _public_user(row)
    return jsonify({'user': session['user']})


@app.post('/api/auth/guest')
def auth_guest():
    session.clear()
    session['user'] = {'id': None, 'username': 'Guest', 'role': 'GUEST'}
    return jsonify({'user': session['user']})


@app.post('/api/auth/register')
def auth_register():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username', '')).strip()
    password = str(data.get('password', ''))
    if not 3 <= len(username) <= 24 or not username.replace('_', '').replace('-', '').isalnum():
        return jsonify({'error': 'Username must be 3–24 characters (letters, numbers, _ or -).'}), 400
    if len(password) < 10:
        return jsonify({'error': 'Password must contain at least 10 characters.'}), 400
    if store.one('SELECT id FROM users WHERE username=?', (username,)):
        return jsonify({'error': 'This username is already taken.'}), 409
    user_id = store.insert('INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)',
                           (username, generate_password_hash(password), 'GUEST', time.strftime('%Y-%m-%dT%H:%M:%S%z')))
    row = store.one('SELECT * FROM users WHERE id=?', (user_id,))
    session.clear()
    session['user'] = _public_user(row)
    return jsonify({'user': session['user'], 'message': 'Account created. Your role is Guest until an administrator changes it.'}), 201


@app.get('/api/auth/me')
def auth_me():
    return jsonify({'user': session.get('user', {'id': None, 'username': 'Guest', 'role': 'GUEST'})})


@app.post('/api/auth/logout')
def auth_logout():
    session.clear()
    return jsonify({'ok': True})


@app.get('/api/admin/users')
def admin_users():
    user = session.get('user') or {}
    if user.get('role') != 'ADMIN':
        return jsonify({'error': 'Administrator access required.'}), 403
    return jsonify(store.rows('SELECT id,username,role,active,created_at FROM users ORDER BY id'))


@app.patch('/api/admin/users/<int:user_id>')
def admin_update_user(user_id):
    user = session.get('user') or {}
    if user.get('role') != 'ADMIN':
        return jsonify({'error': 'Administrator access required.'}), 403
    data = request.get_json(silent=True) or {}
    target = store.one('SELECT * FROM users WHERE id=?', (user_id,))
    if not target:
        return jsonify({'error': 'User not found.'}), 404
    role = str(data.get('role', target['role'])).upper()
    active = int(bool(data.get('active', target['active'])))
    if role not in {'ADMIN', 'OPERATOR', 'GUEST'}:
        return jsonify({'error': 'Invalid role.'}), 400
    if target['username'] == user.get('username') and (role != 'ADMIN' or not active):
        return jsonify({'error': 'You cannot remove your own administrator access.'}), 400
    store.update('UPDATE users SET role=?,active=? WHERE id=?', (role, active, user_id))
    return jsonify({'message': 'User updated.'})


@app.post('/api/admin/users/<int:user_id>/reset-password')
def admin_reset_password(user_id):
    user = session.get('user') or {}
    if user.get('role') != 'ADMIN':
        return jsonify({'error': 'Administrator access required.'}), 403
    data = request.get_json(silent=True) or {}
    password = str(data.get('password', ''))
    if len(password) < 10:
        return jsonify({'error': 'Password must contain at least 10 characters.'}), 400
    if not store.one('SELECT id FROM users WHERE id=?', (user_id,)):
        return jsonify({'error': 'User not found.'}), 404
    store.update('UPDATE users SET password_hash=? WHERE id=?', (generate_password_hash(password), user_id))
    return jsonify({'message': 'Password reset.'})

@app.get('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


@app.get('/api/status')
def status():
    with lock:
        return jsonify(line.snapshot())


@app.post('/api/start')
def start():
    data = request.get_json(silent=True) or {}
    try:
        with lock:
            line.start(data.get('target', line.target))
            return jsonify(line.snapshot())
    except (ValueError, TypeError) as exc:
        return jsonify({'error': str(exc)}), 409


@app.post('/api/stop')
def stop():
    with lock:
        line.stop()
        return jsonify(line.snapshot())


@app.post('/api/reset')
def reset():
    with lock:
        line.reset()
        return jsonify(line.snapshot())


@app.post('/api/failure/simulate')
def failure():
    data = request.get_json(silent=True) or {}
    machine_id = data.get('machine_id')
    with lock:
        if not line.create_fault(machine_id, data.get('reason', 'Operator-triggered simulated failure')):
            return jsonify({'error': 'Unknown machine'}), 404
        return jsonify(line.snapshot())


@app.post('/api/failure/settings')
def failure_settings():
    data = request.get_json(silent=True) or {}
    try:
        probability = float(data.get('probability', line.failure_probability))
    except (TypeError, ValueError):
        return jsonify({'error': 'Probability must be a number'}), 400
    with lock:
        line.random_failures = bool(data.get('enabled', line.random_failures))
        line.failure_probability = max(0.0, min(.02, probability))
        return jsonify({'enabled': line.random_failures, 'probability': line.failure_probability})


@app.get('/api/events')
def events():
    return jsonify(store.rows('SELECT * FROM events ORDER BY id DESC LIMIT 100'))


@app.get('/api/maintenance')
def maintenance():
    return jsonify(store.rows('''SELECT maintenance.*, machines.name AS machine_name
        FROM maintenance LEFT JOIN (SELECT 'M-BARREL' id, 'Barrel Molding' name UNION ALL
        SELECT 'M-CAP','Cap Molding' UNION ALL SELECT 'M-INK','Ink Refill Production' UNION ALL
        SELECT 'M-TIP','Tip Manufacturing' UNION ALL SELECT 'M-QC','Component Quality Control' UNION ALL
        SELECT 'M-ASM','Assembly Robot' UNION ALL SELECT 'M-FINAL','AI Final Inspection' UNION ALL
        SELECT 'M-PACK','Packaging Machine') machines ON maintenance.machine_id=machines.id
        ORDER BY maintenance.id DESC LIMIT 100'''))


@app.get('/api/maintenance/metrics')
def maintenance_metrics():
    closed = store.rows("SELECT downtime_seconds FROM maintenance WHERE status='CLOSED' AND kind='REACTIVE' AND downtime_seconds>0")
    failures = store.rows("SELECT machine_id,ts FROM events WHERE event='MACHINE_FAILURE' ORDER BY machine_id,ts ASC")
    mttr = (sum(x['downtime_seconds'] for x in closed) / len(closed)) if closed else None
    gaps = []
    from datetime import datetime
    for previous, current in zip(failures, failures[1:]):
        if previous['machine_id'] == current['machine_id']:
            gaps.append((datetime.fromisoformat(current['ts']) - datetime.fromisoformat(previous['ts'])).total_seconds())
    mtbf = (sum(gaps) / len(gaps)) if gaps else None
    return jsonify({
        'mttr_seconds': round(mttr, 1) if mttr is not None else None,
        'mtbf_seconds': round(mtbf, 1) if mtbf is not None else None,
        'closed_repairs': len(closed), 'failures': len(failures),
    })


@app.post('/api/maintenance')
def add_maintenance():
    data = request.get_json(silent=True) or {}
    machine_id = data.get('machine_id')
    description = str(data.get('description', '')).strip()
    kind = str(data.get('kind', 'PREVENTIVE')).upper()
    if kind not in {'PREVENTIVE', 'PREDICTIVE', 'REACTIVE'}:
        return jsonify({'error': 'Invalid maintenance type'}), 400
    if not description:
        return jsonify({'error': 'Enter a maintenance description'}), 400
    with lock:
        order_id = line.schedule_maintenance(machine_id, description, kind)
        if order_id is None:
            return jsonify({'error': 'Select a valid machine'}), 400
        return jsonify({'id': order_id, 'message': 'Maintenance work order created'}), 201


@app.post('/api/maintenance/<int:order_id>/complete')
def complete_maintenance(order_id):
    with lock:
        if not line.complete_maintenance(order_id):
            return jsonify({'error': 'Open work order not found'}), 404
        return jsonify({'message': 'Maintenance completed. Press START LINE to resume production.', 'status': line.snapshot()})


@app.get('/api/orders')
def orders():
    return jsonify(store.rows('SELECT * FROM production_orders ORDER BY id DESC LIMIT 50'))


@app.get('/api/products')
def products():
    quality = request.args.get('quality', '').upper()
    if quality in {'OK', 'DEFECTIVE'}:
        rows = store.rows('SELECT * FROM products WHERE quality=? ORDER BY created_at DESC LIMIT 200', (quality,))
    else:
        rows = store.rows('SELECT * FROM products ORDER BY created_at DESC LIMIT 200')
    return jsonify(rows)


@app.get('/api/products/<serial>')
def product(serial):
    item = store.one('SELECT * FROM products WHERE serial=?', (serial,))
    if not item:
        return jsonify({'error': 'Product not found'}), 404
    item['components'] = json.loads(item.pop('components_json') or '[]')
    return jsonify(item)


@app.get('/api/quality/summary')
def quality_summary():
    row = store.one("SELECT COUNT(*) total, SUM(CASE WHEN quality='OK' THEN 1 ELSE 0 END) good, SUM(CASE WHEN quality='DEFECTIVE' THEN 1 ELSE 0 END) defective FROM products")
    defects = store.rows("SELECT defect_reason,COUNT(*) count FROM products WHERE quality='DEFECTIVE' GROUP BY defect_reason ORDER BY count DESC")
    total = row['total'] or 0
    return jsonify({
        'total': total, 'good': row['good'] or 0, 'defective': row['defective'] or 0,
        'defect_rate': round((row['defective'] or 0) / total * 100, 2) if total else 0,
        'defect_types': defects,
    })



@app.post('/api/products/<serial>/vision-inspect')
def inspect_existing_product(serial):
    product_row = store.one('SELECT * FROM products WHERE serial=?', (serial,))
    if not product_row:
        return jsonify({'error': 'Product not found'}), 404
    image_url = product_row.get('image_path') or '/assets/good_pen.png'
    relative = image_url.lstrip('/')
    image_file = BASE / 'frontend' / relative
    if not image_file.exists():
        return jsonify({'error': 'The product inspection image is not available.'}), 404
    vision_result = inspect_image(str(image_file))
    known_quality = product_row.get('quality', 'HOLD')
    # The simulation's stored QC decision is authoritative; OpenCV is supplementary image analysis.
    result = 'PASS' if known_quality == 'OK' else 'FAIL'
    notes = f"Factory QC: {known_quality}. Defect: {product_row.get('defect_reason') or 'None detected'}. OpenCV feature score: {vision_result.get('score', 'N/A')}. This is a demo heuristic, not a trained AI model."
    store.insert(
        'INSERT INTO inspections(ts,serial,component,result,method,notes) VALUES(?,?,?,?,?,?)',
        (time.strftime('%Y-%m-%dT%H:%M:%S%z'), serial, 'assembled pen', result,
         'FACTORY_RECORD_PLUS_OPENCV_HEURISTIC', notes),
    )
    return jsonify({'serial': serial, 'result': result, 'factory_quality': known_quality,
                    'defect_reason': product_row.get('defect_reason'), 'image_path': image_url,
                    'opencv_result': vision_result.get('result'), 'score': vision_result.get('score'),
                    'method': 'Factory QC record + OpenCV heuristic', 'notes': notes})

@app.get('/api/telemetry')
def telemetry():
    return jsonify(store.rows('SELECT * FROM telemetry ORDER BY id DESC LIMIT 300'))


@app.get('/api/e10')
def e10():
    return jsonify(store.rows('SELECT * FROM machine_history ORDER BY id DESC LIMIT 200'))


@app.post('/api/vision/inspect')
def vision():
    uploaded = request.files.get('image')
    if not uploaded:
        return jsonify({'error': 'Upload an image'}), 400
    suffix = Path(uploaded.filename or 'upload.jpg').suffix or '.jpg'
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        uploaded.save(tmp.name)
        temp_path = tmp.name
    try:
        result = inspect_image(temp_path)
        serial = request.form.get('serial', '')
        store.insert(
            'INSERT INTO inspections(ts,serial,component,result,method,notes) VALUES(?,?,?,?,?,?)',
            (time.strftime('%Y-%m-%dT%H:%M:%S%z'), serial, request.form.get('component', 'unknown'),
             result['result'], result['method'], result['notes']),
        )
        return jsonify(result)
    finally:
        os.unlink(temp_path)


@app.get('/api/inspections')
def inspections():
    return jsonify(store.rows('SELECT * FROM inspections ORDER BY id DESC LIMIT 100'))


@app.get('/api/health')
def health():
    return jsonify({'ok': True, 'database': 'sqlite', 'influx_enabled': bool(influx.write)})


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
