# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from typing import Literal

LifecycleSection = Literal["onboarding", "confirmation", "movement", "departure", "contracts"]

# 生命周期五个台账复用原始事件；回退记录跟随原事件，不复制业务数据。
SECTION_EVENTS: dict[LifecycleSection, tuple[str, ...]] = {
    "onboarding": ("PREBOARDING", "ONBOARDING", "WITHDRAWAL"),
    "confirmation": ("CONFIRMATION", "INTERN_CONVERSION", "OUTSOURCE_CONVERSION"),
    "movement": ("TRANSFER", "SECONDMENT", "CONCURRENT_ASSIGNMENT", "END_ASSIGNMENT", "EMPLOYMENT_CORRECTION"),
    "departure": ("TERMINATION", "HANDOVER"),
    "contracts": ("CONTRACT_SIGNING", "CONTRACT_RENEWAL", "CONTRACT_AMENDMENT",
                  "CONTRACT_TERMINATION", "CONTRACT_CANCELLATION"),
}


def section_event_types(section: LifecycleSection) -> tuple[str, ...]:
    kinds = SECTION_EVENTS[section]
    return (*kinds, *(f"ROLLBACK_{kind}" for kind in kinds))
