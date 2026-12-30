"""
SAM Models Package

Import order matters! Follow dependency chain:
1. Base classes (no dependencies)
2. Geographic/lookup tables (minimal dependencies)
3. Core models (users, orgs)
4. Resources (depends on core)
5. Projects (depends on core and resources)
6. Accounting (depends on projects and resources)
7. Activity (depends on accounting)
8. Summaries (depends on activity)
"""

# 1. Base classes first
from .base import (
    Base,
    TimestampMixin,
    SoftDeleteMixin,
    ActiveFlagMixin,
    DateRangeMixin,
    SessionMixin
)

# 2. Simple lookup tables
from .geography import Country, StateProv

# 3. Core models
from .core.users import (
    User,
    UserAlias,
    UserStatusEvent,
    EmailAddress,
    Phone,
    PhoneType,
    UserResourceHome,
    UserResourceShell,
    LoginType,
    AcademicStatus
)

from .core.organizations import (
    Organization,
    UserOrganization,
    Institution,
    InstitutionType,
    UserInstitution,
    MnemonicCode,
    ProjectOrganization
)

from .core.groups import (
    AdhocGroup,
    AdhocGroupTag,
    AdhocSystemAccountEntry,
    GidAllocation,
    GidPoolSummary,
    NoAvailableGidError,
    UnixGroupMask,
)

# 4. Resources
from .resources.resources import (
    Resource,
    ResourceType,
    ResourceShell,
    DiskResourceRootDirectory
)

from .resources.machines import (
    Machine,
    MachineFactor,
    Queue,
    QueueFactor
)

from .resources.facilities import (
    Facility,
    FacilityResource,
    Panel,
    PanelSession,
    ProjectCode
)

from .resources.charging import (
    Factor,
    Formula
)

# 5. Projects
from .projects.projects import (
    Project,
    ProjectNumber,
    ProjectDirectory,
    DefaultProject
)

from .projects.areas import (
    AreaOfInterest,
    AreaOfInterestGroup,
    FosAoi
)

from .projects.contracts import (
    Contract,
    ContractSource,
    ExternalContact,
    ProjectContract,
    NSFProgram
)

# 6. Accounting
from .accounting.accounts import Account, AccountUser, ResponsibleParty
from .accounting.allocations import (
    Allocation,
    AllocationTransaction,
    AllocationTransactionType,
    AllocationType
)
from .accounting.allocation_type_limits import AllocationTypeResourceLimit
from .accounting.allocation_type_guide import AllocationTypeGuide
from .accounting.adjustments import (
    ChargeAdjustment,
    ChargeAdjustmentType
)

# 7. Activity modules
from .activity.computational import (
    CompJob,
    CompActivity,
    CompActivityChargeView
)

from .activity.hpc import (
    HPCActivity,
    HPCCharge,
    HPCCos
)

from .activity.dav import (
    DavActivity,
    DavCharge,
    DavCos
)

from .activity.disk import (
    DiskActivity,
    DiskCharge,
    DiskCos
)

from .activity.archive import (
    ArchiveActivity,
    ArchiveCharge,
    ArchiveCos
)

from .activity.dataset import DatasetActivity

# 8. Summaries
from .summaries.comp_summaries import (
    CompChargeSummary,
    CompChargeSummaryStatus
)

from .summaries.hpc_summaries import (
    HPCChargeSummary,
    HPCChargeSummaryStatus
)

from .summaries.dav_summaries import (
    DavChargeSummary,
    DavChargeSummaryStatus
)

from .summaries.disk_summaries import (
    DiskChargeSummary,
    DiskChargeSummaryStatus
)

from .summaries.archive_summaries import (
    ArchiveChargeSummary,
    ArchiveChargeSummaryStatus
)

from .summaries.allocation_state import AccountAllocationState

# 9. Integration and security
# XRAS table models (actual tables, not views)
from .core.account_requests import (
    AccountRequest,
    AccountRequestEvent,
    EventEnrollment,
    ACCOUNT_REQUEST_STATES,
    ACCOUNT_REQUEST_PURPOSES,
)
from .integration.xras import (
    XrasResourceRepositoryKeyResource,
    XrasOpportunityAllocationType,
    SOURCE_MANUAL,
    SOURCE_SWEEP,
    XrasActionLog,
    XrasActivationEvent,
    XRAS_ACTIVATION_EVENT_TYPES,
    XrasRemediationEvent,
    XRAS_REMEDIATION_OPERATIONS,
    XRAS_REMEDIATION_STATUSES,
    XrasRequestOverride,
    XRAS_REQUEST_OVERRIDE_KINDS,
    lookup_request_override,
    XrasRequestNote,
    XRAS_NOTE_DECISIONS,
    lookup_request_notes,
    request_notes_by_number,
)

# XRAS view models (read-only database views)
from .integration.xras_views import (
    XrasUserView,
    XrasRoleView,
    XrasActionView,
    XrasAllocationView,
    XrasHpcAllocationAmountView,
    XrasRequestView
)

# Notification delivery ledger.
#
# WARNING: This costs an import of `sam.notify`, whose __init__ therefore imports
# ONLY sam.notify.base eagerly and defers the rest via PEP 562 __getattr__.
# Eager imports there would put jinja2, three transports and sam.fmt into the
# import graph of every ORM consumer — and sam.fmt imports the top-level
# `config` module, which `python3 src/webapp/run.py` shadows with
# webapp/config.py. See the sam/notify/__init__.py docstring.
from .notify.addressing_store import NotificationAddressing
from .notify.models import NotificationLog
from .notify.template_store import NotificationTemplateOverride
from .integration.tickets.models import ExternalTicket
from .integration.xras_submission import XrasSubmission

from .security.permissions import Permission
from .security.samuel_roles import SamuelRole, SamuelRolePermission, SamuelRoleGrant
from .security.roles import Role, RoleUser, ApiCredentials, RoleApiCredentials
from .security.access import AccessBranch, AccessBranchResource

# 10. Operational
from .operational import (
    Synchronizer,
    ManualTask,
    Product,
    WallclockExemption
)

# Domain enums
from .enums import ResourceTypeName, FacilityName, ChargeType

# Expose all imported models at package level
__all__ = [
    # Base
    'Base', 'TimestampMixin', 'SoftDeleteMixin', 'ActiveFlagMixin',
    'DateRangeMixin', 'SessionMixin',
    # Enums
    'ResourceTypeName', 'FacilityName', 'ChargeType',
    # Geography
    'Country', 'StateProv',
    # Core - Users
    'User', 'UserAlias', 'UserStatusEvent', 'EmailAddress', 'Phone', 'PhoneType',
    'UserResourceHome', 'UserResourceShell', 'LoginType', 'AcademicStatus',
    # Core - Organizations
    'Organization', 'UserOrganization', 'Institution', 'InstitutionType',
    'UserInstitution', 'MnemonicCode', 'ProjectOrganization',
    # Core - Groups
    'AdhocGroup', 'AdhocGroupTag', 'AdhocSystemAccountEntry', 'UnixGroupMask',
    'GidAllocation', 'GidPoolSummary', 'NoAvailableGidError',
    # Resources
    'Resource', 'ResourceType', 'ResourceShell', 'DiskResourceRootDirectory',
    'Machine', 'MachineFactor', 'Queue', 'QueueFactor',
    'Facility', 'FacilityResource', 'Panel', 'PanelSession', 'ProjectCode',
    'Factor', 'Formula',
    # Projects
    'Project', 'ProjectNumber', 'ProjectDirectory', 'DefaultProject',
    'AreaOfInterest', 'AreaOfInterestGroup', 'FosAoi',
    'Contract', 'ContractSource', 'ExternalContact', 'ProjectContract', 'NSFProgram',
    # Accounting
    'Account', 'AccountUser', 'ResponsibleParty',
    'Allocation', 'AllocationTransaction', 'AllocationTransactionType', 'AllocationType',
    'AllocationTypeResourceLimit',
    'AllocationTypeGuide',
    'ChargeAdjustment', 'ChargeAdjustmentType',
    # Activity
    'CompJob', 'CompActivity', 'CompActivityChargeView',
    'HPCActivity', 'HPCCharge', 'HPCCos',
    'DavActivity', 'DavCharge', 'DavCos',
    'DiskActivity', 'DiskCharge', 'DiskCos',
    'ArchiveActivity', 'ArchiveCharge', 'ArchiveCos',
    'DatasetActivity',
    # Summaries
    'CompChargeSummary', 'CompChargeSummaryStatus',
    'AccountAllocationState',
    'HPCChargeSummary', 'HPCChargeSummaryStatus',
    'DavChargeSummary', 'DavChargeSummaryStatus',
    'DiskChargeSummary', 'DiskChargeSummaryStatus',
    'ArchiveChargeSummary', 'ArchiveChargeSummaryStatus',
    # Account requests
    'AccountRequest', 'AccountRequestEvent', 'EventEnrollment',
    'ACCOUNT_REQUEST_STATES', 'ACCOUNT_REQUEST_PURPOSES',
    # Integration
    'XrasResourceRepositoryKeyResource', 'XrasOpportunityAllocationType',
    'SOURCE_MANUAL', 'SOURCE_SWEEP',
    'XrasActionLog',
    'XrasActivationEvent', 'XRAS_ACTIVATION_EVENT_TYPES',
    'XrasRemediationEvent', 'XRAS_REMEDIATION_OPERATIONS',
    'XRAS_REMEDIATION_STATUSES',
    'XrasRequestOverride', 'XRAS_REQUEST_OVERRIDE_KINDS', 'lookup_request_override',
    'XrasRequestNote', 'XRAS_NOTE_DECISIONS', 'lookup_request_notes', 'request_notes_by_number',
    'XrasUserView', 'XrasRoleView', 'XrasActionView',
    'XrasAllocationView', 'XrasHpcAllocationAmountView', 'XrasRequestView',
    # Notifications
    'NotificationAddressing',
    'NotificationLog',
    'NotificationTemplateOverride',
    # Help-desk tickets
    'ExternalTicket',
    'XrasSubmission',
    # Security
    'Permission', 'SamuelRole', 'SamuelRolePermission', 'SamuelRoleGrant',
    'Role', 'RoleUser', 'ApiCredentials', 'RoleApiCredentials',
    'AccessBranch', 'AccessBranchResource',
    # Operational
    'Synchronizer', 'ManualTask', 'Product', 'WallclockExemption',
]
