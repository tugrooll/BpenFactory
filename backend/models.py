from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timezone
from uuid import uuid4

def now_iso(): return datetime.now(timezone.utc).isoformat()
class Quality(str, Enum): OK='OK'; DEFECTIVE='DEFECTIVE'; HOLD='HOLD'
class E10State(str, Enum): PRODUCTIVE='Productive'; STANDBY='Standby'; UNSCHEDULED='Unscheduled Downtime'; SCHEDULED='Scheduled Downtime'
class ItemStage(str, Enum): TO_QC='to_qc'; TO_BIN='to_bin'; REJECTED='rejected'; TO_ASSEMBLY='to_assembly'; TO_FINAL='to_final'; TO_PACKAGING='to_packaging'; SHIPPED='shipped'
@dataclass
class Component:
    name: str
    serial: str=field(default_factory=lambda: uuid4().hex[:8].upper())
    quality: Quality=Quality.OK
    batch: str='LOT-001'
    machine: str=''
    created_at: str=field(default_factory=now_iso)
@dataclass
class BallPen:
    serial: str=field(default_factory=lambda: uuid4().hex[:8].upper())
    components: list=field(default_factory=list)
    quality: Quality=Quality.OK
    batch: str='LOT-001'
    created_at: str=field(default_factory=now_iso)
    shipped_at: str|None=None
    defect_reason: str|None=None
    inspection_confidence: float|None=None
    @property
    def is_complete(self): return len(self.components)==4 and {c.name for c in self.components}=={'barrel','cap','ink_refill','tip'}
