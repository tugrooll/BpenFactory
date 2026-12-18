from collections import deque
from datetime import datetime, timezone
import random
import json

from .models import E10State, Quality, ItemStage, BallPen, now_iso
from .stations import (
    COMPONENT_NAMES, ComponentMaker, QualityControl,
    AssemblyStation, FinalInspection, Packaging,
)
from . import database as store

MACHINE_DEFS = [
    ('M-BARREL', 'Barrel Molding'),
    ('M-CAP', 'Cap Molding'),
    ('M-INK', 'Ink Refill Production'),
    ('M-TIP', 'Tip Manufacturing'),
    ('M-QC', 'Component Quality Control'),
    ('M-ASM', 'Assembly Robot'),
    ('M-FINAL', 'AI Final Inspection'),
    ('M-PACK', 'Packaging Machine'),
]
DEFECT_TYPES = [
    'Surface scratch', 'Cap misalignment', 'Tip misalignment',
    'Ink refill leakage', 'Incomplete assembly',
]


class ProductionLine:
    """Educational digital twin. Owns machines, stations, queues and product genealogy."""

    def __init__(self):
        store.init_db()
        self.machines = {
            mid: {
                'id': mid, 'name': name, 'state': E10State.STANDBY.value,
                'temperature': 25.0, 'fault': None, 'since': now_iso(),
                'repair_started': None, 'failures': 0, 'run_seconds': 0.0,
                'down_seconds': 0.0,
            }
            for mid, name in MACHINE_DEFS
        }
        self.makers = {n: ComponentMaker(n, f'M-{n.upper()}') for n in COMPONENT_NAMES}
        self.qcs = {n: QualityControl(n, 'M-QC') for n in COMPONENT_NAMES}
        self.buffers = {n: deque() for n in COMPONENT_NAMES}
        self.assembly = AssemblyStation('M-ASM')
        self.final = FinalInspection('M-FINAL')
        self.packaging = Packaging('M-PACK')

        self.running = False
        self.target = 50
        self.produced = 0                 # good pens packaged
        self.defective_pens = 0           # assembled pens rejected by final inspection
        self.component_rejects = 0
        self.rejected = 0                 # all rejected components + defective pens
        self.started = 0                  # pens entering final inspection
        self.inspected = 0
        self.cycles = 0
        self.items = []
        self.alarms = []
        self.active_order = None
        self.last_tick = datetime.now(timezone.utc)
        self.planned_seconds = 0.0
        self.productive_seconds = 0.0
        self.scheduled_seconds = 0.0
        self.unscheduled_seconds = 0.0
        self.random_failures = True
        self.failure_probability = 0.0007
        self.max_attempts = 20000
        self.attempts = 0
        self._open_state = {mid: (m['state'], m['since']) for mid, m in self.machines.items()}

    def _set_state(self, mid, state, reason=''):
        m = self.machines[mid]
        state = state.value if isinstance(state, E10State) else state
        if m['state'] == state:
            return
        now = now_iso()
        old, started_at = self._open_state[mid]
        store.insert(
            'INSERT INTO machine_history(machine_id,state,started_at,ended_at,reason) VALUES(?,?,?,?,?)',
            (mid, old, started_at, now, reason),
        )
        m['state'] = state
        m['since'] = now
        self._open_state[mid] = (state, now)
        store.event('STATE_CHANGE', mid, details=f'{old} -> {state}; {reason}', ts=now)

    def start(self, target=None):
        if target is not None:
            self.target = max(1, min(int(target), 10000))
        blocked = [m['name'] for m in self.machines.values()
                   if m['state'] in (E10State.UNSCHEDULED.value, E10State.SCHEDULED.value)]
        if blocked:
            raise ValueError('Cannot start: resolve maintenance first for ' + ', '.join(blocked))
        if self.inspected >= self.target:
            self.reset()
        if not self.active_order:
            order_no = f"PO-{datetime.now().strftime('%y%m%d%H%M%S%f')}"
            oid = store.insert(
                'INSERT INTO production_orders(order_no,product,target,status,created_at) VALUES(?,?,?,?,?)',
                (order_no, 'Ballpoint Pen', self.target, 'RUNNING', now_iso()),
            )
            self.active_order = {'id': oid, 'order_no': order_no}
        self.running = True
        for mid, m in self.machines.items():
            if m['state'] == E10State.STANDBY.value:
                self._set_state(mid, E10State.PRODUCTIVE, 'Production started')
        store.event('LINE_START', details=f'target={self.target}', ts=now_iso())

    def stop(self):
        self.running = False
        for mid, m in self.machines.items():
            if m['state'] == E10State.PRODUCTIVE.value:
                self._set_state(mid, E10State.STANDBY, 'Operator stop')
        store.event('LINE_STOP', ts=now_iso())

    def reset(self):
        self.stop()
        if self.active_order:
            store.update(
                "UPDATE production_orders SET status='CANCELLED',completed_at=? WHERE id=?",
                (now_iso(), self.active_order['id']),
            )
            self.active_order = None
        self.buffers = {n: deque() for n in COMPONENT_NAMES}
        self.produced = self.defective_pens = self.component_rejects = self.rejected = 0
        self.started = self.inspected = self.cycles = self.attempts = 0
        self.items = []
        self.alarms = []
        self.planned_seconds = self.productive_seconds = 0.0
        self.scheduled_seconds = self.unscheduled_seconds = 0.0
        store.event('LINE_RESET', ts=now_iso())

    def create_fault(self, mid, reason='Simulated machine failure'):
        if mid not in self.machines:
            return False
        m = self.machines[mid]
        if m['state'] == E10State.UNSCHEDULED.value:
            return True
        existing = store.one("SELECT id FROM maintenance WHERE machine_id=? AND status='OPEN'", (mid,))
        m['fault'] = reason
        if 'overheat' in reason.lower() or 'temperature' in reason.lower():
            m['temperature'] = max(m['temperature'], 85.0)
        m['failures'] += 1
        m['repair_started'] = now_iso()
        self._set_state(mid, E10State.UNSCHEDULED, reason)
        self.running = False
        for other, om in self.machines.items():
            if other != mid and om['state'] == E10State.PRODUCTIVE.value:
                self._set_state(other, E10State.STANDBY, 'Line stopped by machine failure')
        store.event('MACHINE_FAILURE', mid, details=reason, ts=now_iso())
        if not existing:
            store.insert(
                'INSERT INTO maintenance(machine_id,description,kind,priority,status,created_at) VALUES(?,?,?,?,?,?)',
                (mid, reason, 'REACTIVE', 'HIGH', 'OPEN', now_iso()),
            )
        return True

    def schedule_maintenance(self, mid, description, kind='PREVENTIVE'):
        if mid not in self.machines:
            return None
        existing = store.one("SELECT id FROM maintenance WHERE machine_id=? AND status='OPEN'", (mid,))
        if existing:
            return existing['id']
        self.running = False
        m = self.machines[mid]
        m['repair_started'] = now_iso()
        self._set_state(mid, E10State.SCHEDULED, description)
        for other, machine in self.machines.items():
            if other != mid and machine['state'] == E10State.PRODUCTIVE.value:
                self._set_state(other, E10State.STANDBY, 'Line stopped for scheduled maintenance')
        store.event('MAINTENANCE_SCHEDULED', mid, details=description, ts=now_iso())
        return store.insert(
            'INSERT INTO maintenance(machine_id,description,kind,priority,status,created_at) VALUES(?,?,?,?,?,?)',
            (mid, description, kind, 'MEDIUM', 'OPEN', now_iso()),
        )

    def complete_maintenance(self, order_id):
        order = store.one('SELECT * FROM maintenance WHERE id=?', (order_id,))
        if not order or order['status'] != 'OPEN':
            return False
        now = now_iso()
        m = self.machines.get(order['machine_id'])
        if m is None:
            return False
        # Calculate downtime BEFORE updating the database (previous version used duration too early).
        started = m['repair_started'] or m['since']
        start_dt = datetime.fromisoformat(started)
        end_dt = datetime.fromisoformat(now)
        duration = max(0.0, (end_dt - start_dt).total_seconds())
        store.update(
            "UPDATE maintenance SET status='CLOSED',closed_at=?,downtime_seconds=? WHERE id=?",
            (now, duration, order_id),
        )
        m['down_seconds'] += duration
        m['fault'] = None
        m['repair_started'] = None
        self._set_state(order['machine_id'], E10State.STANDBY, 'Maintenance completed')
        store.event('MAINTENANCE_COMPLETED', order['machine_id'], details=f'order={order_id}; downtime={duration:.1f}s', ts=now)
        return True

    def _record_product(self, pen, quality, defect_reason=''):
        defect_images = {
            'Surface scratch': '/assets/defects/surface_scratch.png',
            'Cap misalignment': '/assets/defects/broken_cap.png',
            'Tip misalignment': '/assets/defects/ink_leak_bent_tip.png',
            'Ink refill leakage': '/assets/defects/ink_leak_bent_tip.png',
            'Incomplete assembly': '/assets/defects/broken_cap.png',
        }
        image_path = ('/assets/defects/good_pen.png' if quality == Quality.OK.value
                      else defect_images.get(defect_reason, '/assets/defective_pen.png'))
        pen.inspection_confidence = round(random.uniform(.94, .995), 3)
        comp_data = [
            {'name': c.name, 'serial': c.serial, 'batch': c.batch, 'machine': c.machine}
            for c in pen.components
        ]
        store.insert(
            '''INSERT OR REPLACE INTO products
               (serial,batch,created_at,shipped_at,quality,components_json,defect_reason,inspection_confidence,image_path,inspection_method)
               VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (pen.serial, pen.batch, pen.created_at, now_iso() if quality == Quality.OK.value else None,
             quality, json.dumps(comp_data), defect_reason,
             pen.inspection_confidence, image_path, 'SIMULATED_VISION_INSPECTION'),
        )

    def tick(self):
        now = datetime.now(timezone.utc)
        dt = max(0.0, (now - self.last_tick).total_seconds())
        self.last_tick = now
        if self.active_order:
            self.planned_seconds += dt
            if any(m['state'] == E10State.SCHEDULED.value for m in self.machines.values()):
                self.scheduled_seconds += dt
            if any(m['state'] == E10State.UNSCHEDULED.value for m in self.machines.values()):
                self.unscheduled_seconds += dt
        if not self.running:
            return
        if self.inspected >= self.target or self.attempts >= self.max_attempts:
            self._finish_order()
            return
        if self.random_failures and random.random() < self.failure_probability:
            candidates = [mid for mid, m in self.machines.items() if m['state'] == E10State.PRODUCTIVE.value]
            if candidates:
                self.create_fault(random.choice(candidates), 'Random simulated breakdown')
                return
        if any(m['state'] in (E10State.UNSCHEDULED.value, E10State.SCHEDULED.value) for m in self.machines.values()):
            return

        self.cycles += 1
        self.attempts += 1
        self.productive_seconds += dt
        for m in self.machines.values():
            m['temperature'] = round((m['temperature'] * .88) + (random.uniform(52, 68) * .12), 1)
            m['run_seconds'] += dt

        # Four distinct components are manufactured, inspected and queued in deque buffers.
        for index, name in enumerate(COMPONENT_NAMES):
            component = self.makers[name].process()
            accepted = self.qcs[name].process(component)
            self.items.append({
                'serial': component.serial, 'kind': name, 'stage': 'component',
                'quality': component.quality.value, 'x': .10 + index * .035,
            })
            if accepted:
                self.buffers[name].append(accepted)
            else:
                self.component_rejects += 1
                self.rejected += 1
                store.event('COMPONENT_REJECTED', component.machine, component.serial, name, now_iso())

        # Assembly combines one barrel, cap, ink refill and tip into a real BallPen object.
        if all(self.buffers[name] for name in COMPONENT_NAMES):
            parts = [self.buffers[name].popleft() for name in COMPONENT_NAMES]
            self.started += 1
            pen = self.assembly.process(parts)
            pen = self.final.process(pen)  # Final inspection assigns the simulated visual result.
            self.inspected += 1
            quality = pen.quality.value
            self._record_product(pen, quality, pen.defect_reason or '')
            if quality == Quality.OK.value:
                self.packaging.process(pen)
                self.produced += 1
                store.event('AI_INSPECTION_PASS', 'M-FINAL', pen.serial, 'PASS · simulated vision model', now_iso())
                store.event('PEN_PACKAGED', 'M-PACK', pen.serial, 'Ballpoint pen packaged', now_iso())
                self.items.append({'serial': pen.serial, 'kind': 'ballpen', 'stage': 'good', 'quality': 'OK', 'x': .83})
            else:
                self.defective_pens += 1
                self.rejected += 1
                store.event('AI_INSPECTION_FAIL', 'M-FINAL', pen.serial, pen.defect_reason or 'Defect detected', now_iso())
                self.items.append({'serial': pen.serial, 'kind': 'ballpen', 'stage': 'rejected', 'quality': 'DEFECTIVE', 'x': .83})

        # Move the visual tokens along the conveyor and keep a short trail.
        for item in self.items:
            item['x'] = min(1.0, item.get('x', 0.0) + .075)
        self.items = [x for x in self.items if x['x'] < 1.0][-48:]

        self.alarms = []
        if self.inspected and (self.defective_pens / self.inspected) > .08:
            self.alarms.append('HIGH FINISHED-PEN DEFECT RATE')
        if self.component_rejects > 10:
            self.alarms.append('HIGH COMPONENT REJECTION COUNT')
        for m in self.machines.values():
            if m['temperature'] > 72:
                self.alarms.append(f"HIGH TEMPERATURE: {m['name']}")
        for mid, m in self.machines.items():
            store.insert(
                'INSERT INTO telemetry(ts,machine_id,state,temperature,parts_total,cycle_time) VALUES(?,?,?,?,?,?)',
                (now_iso(), mid, m['state'], m['temperature'], self.inspected, dt),
            )
        if self.inspected >= self.target:
            self._finish_order()

    def _finish_order(self):
        self.running = False
        if self.active_order:
            store.update(
                "UPDATE production_orders SET produced=?,status='COMPLETED',completed_at=? WHERE id=?",
                (self.inspected, now_iso(), self.active_order['id']),
            )
            self.active_order = None
        for mid, m in self.machines.items():
            if m['state'] == E10State.PRODUCTIVE.value:
                self._set_state(mid, E10State.STANDBY, 'Production order completed')

    def snapshot(self):
        machines = [{**m, 'temperature': round(m['temperature'], 1)} for m in self.machines.values()]
        quality = self.produced / self.inspected if self.inspected else 1.0
        planned_excluding_scheduled = max(0.0, self.planned_seconds - self.scheduled_seconds)
        availability = self.productive_seconds / planned_excluding_scheduled if planned_excluding_scheduled else (1.0 if self.running else 0.0)
        ideal_units = max(1.0, float(self.cycles))
        performance = min(1.0, self.inspected / ideal_units) if self.cycles else 0.0
        oee = max(0.0, min(1.0, availability)) * performance * quality
        return {
            'running': self.running, 'target': self.target,
            'produced': self.produced, 'good_pens': self.produced,
            'defective_pens': self.defective_pens, 'inspected': self.inspected,
            'rejected': self.rejected, 'component_rejects': self.component_rejects,
            'started': self.started, 'remaining': max(0, self.target - self.inspected),
            'cycles': self.cycles, 'machines': machines,
            'buffers': {k: len(v) for k, v in self.buffers.items()},
            'items': self.items[-48:], 'alarms': self.alarms,
            'assembly_step': self.cycles % 5,
            'availability': round(max(0, min(1, availability)) * 100, 1),
            'performance': round(performance * 100, 1),
            'quality': round(quality * 100, 1), 'oee': round(oee * 100, 1),
            'active_order': self.active_order, 'random_failures': self.random_failures,
            'failure_probability': self.failure_probability,
        }
