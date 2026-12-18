import unittest
from unittest.mock import patch
from backend.production_line import ProductionLine
from backend.models import Quality
from backend.stations import ComponentMaker, QualityControl
from backend import database as store

class FactoryTests(unittest.TestCase):
    def test_maker_creates_component(self):
        maker = ComponentMaker('barrel', 'M-BARREL')
        component = maker.process()
        self.assertEqual(component.name, 'barrel')
        self.assertTrue(component.serial)

    def test_qc_rejects_defect(self):
        maker = ComponentMaker('barrel', 'M-BARREL')
        qc = QualityControl('barrel', 'M-QC')
        with patch('backend.stations.random.random', return_value=0.0):
            component = maker.process()
        self.assertIsNone(qc.process(component))

    def test_start_stop(self):
        line = ProductionLine()
        line.start(12)
        self.assertTrue(line.running)
        self.assertEqual(line.target, 12)
        line.stop()
        self.assertFalse(line.running)

    def test_target_limit(self):
        line = ProductionLine()
        line.start(20000)
        self.assertEqual(line.target, 10000)

    def test_fault_stops_line_and_blocks_restart_until_repaired(self):
        line = ProductionLine()
        line.start(3)
        self.assertTrue(line.create_fault('M-ASM', 'test'))
        self.assertFalse(line.running)
        self.assertEqual(line.machines['M-ASM']['state'], 'Unscheduled Downtime')
        with self.assertRaises(ValueError):
            line.start(3)

    def test_maintenance_order_can_be_completed(self):
        line = ProductionLine()
        line.create_fault('M-PACK', 'Test packaging jam')
        order = store.one("SELECT * FROM maintenance WHERE machine_id='M-PACK' AND status='OPEN' ORDER BY id DESC LIMIT 1")
        self.assertIsNotNone(order)
        self.assertTrue(line.complete_maintenance(order['id']))
        closed = store.one('SELECT * FROM maintenance WHERE id=?', (order['id'],))
        self.assertEqual(closed['status'], 'CLOSED')
        self.assertGreaterEqual(closed['downtime_seconds'], 0)
        self.assertEqual(line.machines['M-PACK']['state'], 'Standby')

    def test_defective_pen_is_saved_for_quality_tab(self):
        line = ProductionLine()
        line.random_failures = False
        for maker in line.makers.values():
            maker.defect_rate = 0
        line.assembly.defect_rate = 0
        line.final.defect_rate = 1.0
        line.start(1)
        for _ in range(10):
            line.tick()
        self.assertEqual(line.inspected, 1)
        self.assertEqual(line.defective_pens, 1)
        product = store.one("SELECT * FROM products WHERE quality='DEFECTIVE' ORDER BY created_at DESC LIMIT 1")
        self.assertIsNotNone(product)
        self.assertTrue(product['defect_reason'])
        self.assertTrue(product['image_path'].startswith('/assets/defects/'))

    def test_snapshot_metrics(self):
        snapshot = ProductionLine().snapshot()
        self.assertIn('availability', snapshot)
        self.assertIn('good_pens', snapshot)
        self.assertIn('defective_pens', snapshot)
        self.assertEqual(len(snapshot['machines']), 8)

if __name__ == '__main__':
    unittest.main()
