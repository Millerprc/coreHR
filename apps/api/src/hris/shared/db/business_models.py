# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Complete model registry for the business application and Alembic."""

from hris.shared.db import models as phase_models
from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.messaging.models import Message, MessageDelivery
from hris.modules.workforce.person_avatar_models import PersonAvatar
from hris.modules.platform.models import (
    DataDictionary,
    DataDictionaryItem,
    ExternalRecordLink,
    LicenseRegistration,
    NumberSequence,
    Permission,
    Role,
    RolePermission,
    UserAccount,
    UserRole,
    UserSession,
)
from hris.modules.platform.governance_models import OutboxEvent
from hris.modules.platform.import_models import ImportBatch, ImportBatchRow
from hris.modules.platform.task_models import BackgroundTask
from hris.modules.workforce.person_attachment_models import PersonAttachment
from hris.modules.workforce.organization_models import (
    BpServiceScope,
    OrganizationEvent,
    OrganizationLeader,
    PersonBpMembership,
    RevenueTargetMonth,
)
from hris.modules.workflow.ats_message_model import PortalMessage
from hris.modules.workflow.ats_campus import CampusWindow
from hris.modules.workflow.ats_home_model import HomeContent
from hris.modules.workflow.ats_portal_models import PortalIdentity, PortalReceipt, ProfilePart

__all__ = [
    "CampusWindow",
    "PersonAvatar",
    "PersonAttachment",
    "BackgroundTask",
    "BPMSSubmission",
    "BPMSVersion",
    "DataDictionary",
    "DataDictionaryItem",
    "ExternalRecordLink",
    "ImportBatch",
    "HomeContent",
    "ImportBatchRow",
    "LicenseRegistration",
    "Message",
    "MessageDelivery",
    "NumberSequence",
    "OutboxEvent",
    "Permission",
    "PortalIdentity",
    "PortalMessage",
    "PortalReceipt",
    "ProfilePart",
    "Role",
    "RolePermission",
    "UserAccount",
    "UserRole",
    "UserSession",
    "BpServiceScope",
    "OrganizationEvent",
    "OrganizationLeader",
    "PersonBpMembership",
    "RevenueTargetMonth",
    "phase_models",
]
