from abc import ABC, abstractmethod
import random
from .models import Component, BallPen, Quality

COMPONENT_NAMES = ('barrel', 'cap', 'ink_refill', 'tip')
DEFECTS = ('Surface scratch', 'Cap misalignment', 'Tip misalignment', 'Ink refill leakage')

class Station(ABC):
    def __init__(self, name, machine_id):
        self.name = name
        self.machine_id = machine_id
        self.processed = 0
        self.rejected = 0

    @abstractmethod
    def process(self, item):
        raise NotImplementedError

class ComponentMaker(Station):
    def __init__(self, component_name, machine_id, defect_rate=.045):
        super().__init__(f'{component_name.replace("_", " ").title()} Manufacturing', machine_id)
        self.component_name = component_name
        self.defect_rate = defect_rate

    def process(self, item=None):
        self.processed += 1
        quality = Quality.DEFECTIVE if random.random() < self.defect_rate else Quality.OK
        component = Component(self.component_name, quality=quality, machine=self.machine_id)
        if quality != Quality.OK:
            self.rejected += 1
        return component

class QualityControl(Station):
    def __init__(self, component_name, machine_id):
        super().__init__(f'{component_name.replace("_", " ").title()} QC', machine_id)
        self.component_name = component_name

    def process(self, item):
        if item.quality != Quality.OK:
            self.rejected += 1
            return None
        self.processed += 1
        return item

class AssemblyStation(Station):
    def __init__(self, machine_id, defect_rate=.025):
        super().__init__('Pen Assembly', machine_id)
        self.defect_rate = defect_rate

    def process(self, components):
        self.processed += 1
        pen = BallPen(components=list(components))
        if not pen.is_complete:
            pen.quality = Quality.DEFECTIVE
            pen.defect_reason = 'Incomplete assembly'
        elif random.random() < self.defect_rate:
            pen.quality = Quality.DEFECTIVE
            pen.defect_reason = random.choice(DEFECTS)
        return pen

class FinalInspection(Station):
    def __init__(self, machine_id, defect_rate=.018):
        super().__init__('AI Final Inspection', machine_id)
        self.defect_rate = defect_rate

    def process(self, pen):
        self.processed += 1
        if pen.quality == Quality.OK and random.random() < self.defect_rate:
            pen.quality = Quality.DEFECTIVE
            pen.defect_reason = random.choice(DEFECTS)
        if pen.quality != Quality.OK:
            self.rejected += 1
        return pen

class Packaging(Station):
    def __init__(self, machine_id):
        super().__init__('Packaging', machine_id)

    def process(self, pen):
        if pen.quality != Quality.OK:
            return None
        self.processed += 1
        return pen
