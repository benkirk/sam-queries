#-------------------------------------------------------------------------bh-
# Common Imports:
import logging
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from ..base import *
from ..integration._config import config_bool
from ..sqlcompat import ci_like
#-------------------------------------------------------------------------eh-

logger = logging.getLogger(__name__)


#-------------------------------------------------------------------------bm-
#----------------------------------------------------------------------------
class User(Base, TimestampMixin, SessionMixin):
    """Represents a user in the system."""
    __tablename__ = 'users'

    __table_args__ = (
        Index('username_uk', 'username', unique=True),
        Index('idx_users_upid', 'upid', unique=True),
        Index('idx_users_1', 'primary_gid'),
        Index('idx_users', 'login_type_id'),
        Index('user_academic_status_fk', 'academic_status_id'),
    )

    def __eq__(self, other):
        """Two users are equal if they have the same user_id."""
        if not isinstance(other, User):
            return False
        return self.user_id is not None and self.user_id == other.user_id

    def __hash__(self):
        """Hash based on user_id for set/dict operations."""
        return hash(self.user_id) if self.user_id is not None else hash(id(self))

    # [All existing column definitions remain the same...]
    user_id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(35), nullable=False)
    locked = Column(Boolean, nullable=False, default=False)
    upid = Column(Integer, nullable=True)
    unix_uid = Column(Integer, nullable=False)

    # Personal information
    title = Column(String(45))
    first_name = Column(String(40))
    middle_name = Column(String(40))
    last_name = Column(String(50))
    nickname = Column(String(50))
    name_suffix = Column(String(40))

    active = Column(Boolean, nullable=False, default=True)
    charging_exempt = Column(Boolean, nullable=False, default=False)
    deleted = Column(Boolean)

    # The identity sync's ledger (sam.manage.lifecycle): active=1 + stamp is a
    # pending deactivation (when IdM marked the user inactive); active=0 + stamp is
    # a finished one, the stamp being the end_date its memberships received, which
    # the undo matches exactly; active=0 + NULL predates the sync and is not undone.
    # Deliberately not part of User.is_active (`active AND NOT locked`).
    deactivate = Column(TIMESTAMP)

    academic_status_id = Column(Integer, ForeignKey('academic_status.academic_status_id'))
    login_type_id = Column(Integer, ForeignKey('login_type.login_type_id'))
    # NOTE: stores a unix_gid value, not adhoc_group.group_id — resolve via
    # sam.core.groups.resolve_group_name(session, user.primary_gid). The
    # legacy schema lacks a real FK here; do not declare one.
    primary_gid = Column(Integer)
    contact_person_upid = Column(Integer)

    token_type = Column(String(30))

    # [All existing relationships remain the same...]
    academic_status = relationship('AcademicStatus', back_populates='users')
    accounts = relationship('AccountUser', back_populates='user', lazy='selectin')
    admin_projects = relationship('Project', foreign_keys='Project.project_admin_user_id', back_populates='admin', lazy='selectin')
    administered_resources = relationship('Resource', foreign_keys='Resource.prim_sys_admin_user_id', back_populates='prim_sys_admin')
    aliases = relationship('UserAlias', back_populates='user', uselist=False)
    allocation_transactions = relationship('AllocationTransaction', foreign_keys='AllocationTransaction.user_id', back_populates='user')
    archive_charge_summaries = relationship('ArchiveChargeSummary', back_populates='user')
    archive_charges = relationship('ArchiveCharge', back_populates='user')
    charge_adjustments_made = relationship('ChargeAdjustment', foreign_keys='ChargeAdjustment.adjusted_by_id', back_populates='adjusted_by')
    comp_charge_summaries = relationship('CompChargeSummary', back_populates='user')
    dav_charge_summaries = relationship('DavChargeSummary', back_populates='user')
    dav_charges = relationship('DavCharge', back_populates='user')
    default_projects = relationship('DefaultProject', back_populates='user', cascade='all, delete-orphan')
    disk_charge_summaries = relationship('DiskChargeSummary', back_populates='user')
    disk_charges = relationship('DiskCharge', back_populates='user')
    external_contact = relationship(
        'ExternalContact', primaryjoin='foreign(ExternalContact.user_id) == User.user_id',
        back_populates='user', uselist=False)
    email_addresses = relationship('EmailAddress', back_populates='user', lazy='selectin', order_by='EmailAddress.is_primary.desc()', cascade='all, delete-orphan')
    hpc_charge_summaries = relationship('HPCChargeSummary', back_populates='user')
    hpc_charges = relationship('HPCCharge', back_populates='user')
    # PK order is what MySQL returns anyway; Postgres needs it said. xras best_institution takes the first.
    institutions = relationship('UserInstitution', back_populates='user', cascade='all, delete-orphan',
                                order_by='UserInstitution.user_institution_id')
    led_projects = relationship('Project', foreign_keys='Project.project_lead_user_id', back_populates='lead', lazy='selectin')
    login_type = relationship('LoginType', back_populates='users')
    monitored_contracts = relationship('Contract', foreign_keys='Contract.contract_monitor_user_id', back_populates='contract_monitor')
    organizations = relationship('UserOrganization', back_populates='user', cascade='all, delete-orphan')
    phones = relationship('Phone', back_populates='user', cascade='all, delete-orphan')
    pi_contracts = relationship('Contract', foreign_keys='Contract.principal_investigator_user_id', back_populates='principal_investigator')
    resource_homes = relationship('UserResourceHome', back_populates='user', cascade='all, delete-orphan')
    resource_shells = relationship('UserResourceShell', back_populates='user', cascade='all, delete-orphan')
    responsible_accounts = relationship('ResponsibleParty', back_populates='user')
    role_assignments = relationship('RoleUser', back_populates='user')
    wallclock_exemptions = relationship('WallclockExemption', back_populates='user', cascade='all')
    _projects_w_dups = association_proxy('accounts', 'account.project')

    # ============================================================================
    # Class Methods - User Lookup
    # ============================================================================

    @classmethod
    def get_by_username(cls, session, username: str) -> Optional['User']:
        """The user named ``username``, case-insensitively (``sam/sqlcompat.py`` collation contract), or None."""
        return session.query(cls).filter(cls.username == username).first()

    @classmethod
    def get_by_upid(cls, session, upid: int) -> Optional['User']:
        """
        Get a user by their UPID (Universal Person ID).

        Args:
            session: SQLAlchemy session
            upid: Universal Person ID

        Returns:
            User object if found, None otherwise

        Example:
            >>> user = User.get_by_upid(session, 12345)
        """
        return session.query(cls).filter(cls.upid == upid).first()

    @classmethod
    def get_by_email(cls, session, email: str) -> Optional['User']:
        """
        Get a user by email address.

        Args:
            session: SQLAlchemy session
            email: Email address to search for

        Returns:
            User object if found, None otherwise

        Example:
            >>> user = User.get_by_email(session, 'john.smith@example.com')
        """
        from sqlalchemy.orm import joinedload

        user = session.query(cls).join(cls.email_addresses).filter(
            EmailAddress.email_address == email
        ).options(joinedload(cls.email_addresses)).first()

        return user

    @classmethod
    def search_by_username(cls, session, pattern: str,
                          active_only: bool = True,
                          limit: int = 50) -> List['User']:
        """
        Search for users by username pattern (case-insensitive).

        Args:
            session: SQLAlchemy session
            pattern: Search pattern (supports SQL LIKE wildcards % and _)
            active_only: If True, only return active, unlocked users
            limit: Maximum number of results to return

        Returns:
            List of matching User objects

        Examples:
            >>> # Find all users starting with 'smith'
            >>> users = User.search_by_username(session, 'smith%')

            >>> # Find all users containing 'john'
            >>> users = User.search_by_username(session, '%john%')

            >>> # Find users with 5-character usernames starting with 'a'
            >>> users = User.search_by_username(session, 'a____')

            >>> # Include inactive users
            >>> users = User.search_by_username(session, 'test%', active_only=False)
        """
        query = session.query(cls).filter(ci_like(cls.username, pattern))

        if active_only:
            query = query.filter(cls.active == True, cls.locked == False)

        return query.order_by(cls.username).limit(limit).all()

    @classmethod
    def search_by_name(cls, session, pattern: str,
                      search_first: bool = True,
                      search_last: bool = True,
                      search_nickname: bool = False,
                      active_only: bool = True,
                      limit: int = 50) -> List['User']:
        """
        Search for users by name pattern (case-insensitive).

        Args:
            session: SQLAlchemy session
            pattern: Search pattern (supports SQL LIKE wildcards % and _)
            search_first: Include first_name in search
            search_last: Include last_name in search
            search_nickname: Include nickname in search
            active_only: If True, only return active, unlocked users
            limit: Maximum number of results to return

        Returns:
            List of matching User objects

        Examples:
            >>> # Find users with last name containing 'smith'
            >>> users = User.search_by_name(session, '%smith%',
            ...                            search_first=False, search_last=True)

            >>> # Find users with first name starting with 'john'
            >>> users = User.search_by_name(session, 'john%',
            ...                            search_first=True, search_last=False)

            >>> # Search across all name fields
            >>> users = User.search_by_name(session, '%alex%',
            ...                            search_nickname=True)
        """
        conditions = []

        if search_first:
            conditions.append(ci_like(cls.first_name, pattern))
        if search_last:
            conditions.append(ci_like(cls.last_name, pattern))
        if search_nickname:
            conditions.append(ci_like(cls.nickname, pattern))

        if not conditions:
            return []

        query = session.query(cls).filter(or_(*conditions))

        if active_only:
            query = query.filter(cls.active == True, cls.locked == False)

        return query.order_by(cls.last_name, cls.first_name).limit(limit).all()

    @classmethod
    def search_by_email(cls, session, pattern: str,
                       active_only: bool = True,
                       limit: int = 50) -> List['User']:
        """
        Search for users by email pattern (case-insensitive).

        Args:
            session: SQLAlchemy session
            pattern: Email pattern (supports SQL LIKE wildcards % and _)
            active_only: If True, only return active, unlocked users
            limit: Maximum number of results to return

        Returns:
            List of matching User objects

        Examples:
            >>> # Find all users with @ucar.edu emails
            >>> users = User.search_by_email(session, '%@ucar.edu')

            >>> # Find users with gmail addresses
            >>> users = User.search_by_email(session, '%@gmail.com')
        """
        from sqlalchemy.orm import joinedload

        query = session.query(cls).join(cls.email_addresses).filter(
            ci_like(EmailAddress.email_address, pattern)
        ).options(joinedload(cls.email_addresses))

        if active_only:
            query = query.filter(cls.active == True, cls.locked == False)

        # Distinct to avoid duplicates if user has multiple matching emails
        return query.distinct().order_by(cls.username).limit(limit).all()

    @classmethod
    def search_users(cls, session,
                    search_term: str,
                    search_username: bool = True,
                    search_name: bool = True,
                    search_email: bool = True,
                    active_only: bool = True,
                    limit: int = 50) -> List['User']:
        """
        Universal search across username, name, and email fields.

        This is a convenience method that searches across multiple fields
        simultaneously. Perfect for user search boxes or autocomplete.

        Args:
            session: SQLAlchemy session
            search_term: Search term (will be wrapped with % for partial match)
            search_username: Include username in search
            search_name: Include first_name and last_name in search
            search_email: Include email addresses in search
            active_only: If True, only return active, unlocked users
            limit: Maximum number of results to return

        Returns:
            List of matching User objects, ordered by relevance

        Examples:
            >>> # General search - finds users matching 'john' in any field
            >>> users = User.search_users(session, 'john')

            >>> # Search only usernames and emails
            >>> users = User.search_users(session, 'smith',
            ...                          search_name=False)

            >>> # Find all matching users including inactive
            >>> users = User.search_users(session, 'test',
            ...                          active_only=False)
        """
        from sqlalchemy.orm import joinedload

        # Wrap search term with wildcards for partial matching
        pattern = f'%{search_term}%'

        conditions = []

        # Username search
        if search_username:
            conditions.append(ci_like(cls.username, pattern))

        # Name search
        if search_name:
            conditions.append(ci_like(cls.first_name, pattern))
            conditions.append(ci_like(cls.last_name, pattern))
            conditions.append(ci_like(cls.nickname, pattern))

        # Build base query
        if conditions:
            query = session.query(cls).filter(or_(*conditions))
        else:
            query = session.query(cls).filter(False)  # Empty result

        # Email search (requires join)
        if search_email:
            email_query = session.query(cls).join(cls.email_addresses).filter(
                ci_like(EmailAddress.email_address, pattern)
            )

            if active_only:
                email_query = email_query.filter(cls.active == True, cls.locked == False)

            # Union with main query
            if conditions:
                query = query.union(email_query)
            else:
                query = email_query

        # Apply active filter
        if active_only and conditions:
            query = query.filter(cls.active == True, cls.locked == False)

        # Load email addresses for display
        query = query.options(joinedload(cls.email_addresses))

        return query.distinct().order_by(cls.username).limit(limit).all()

    @classmethod
    def get_active_users(cls, session, limit: Optional[int] = None) -> List['User']:
        """
        Get all active, unlocked users.

        Args:
            session: SQLAlchemy session
            limit: Optional maximum number of results

        Returns:
            List of active User objects

        Example:
            >>> active_users = User.get_active_users(session, limit=100)
        """
        query = session.query(cls).filter(
            cls.active == True,
            cls.locked == False
        ).order_by(cls.username)

        if limit:
            query = query.limit(limit)

        return query.all()

    @property
    def all_projects(self) -> List['Project']:
        """Return all projects (including inactive), deduplicated."""
        return list({p for p in self._projects_w_dups if p is not None})

    def active_projects(self, as_of: Optional[datetime] = None) -> List['Project']:
        """Return active projects where the user is a member, lead, or admin.

        Lead/admin are included even when no Account/AccountUser exists yet
        (e.g. immediately after project creation, before any resource is
        allocated). Account.create() materializes lead/admin as AccountUser
        rows the moment the first Account is added to the project.
        """
        check_date = as_of or datetime.now()
        projects = set()
        for au in self.accounts:
            if au.end_date is None or au.end_date >= check_date:
                project = au.account.project if au.account else None
                if project is not None and project.is_active:
                    projects.add(project)
        for project in self.led_projects:
            if project.is_active:
                projects.add(project)
        for project in self.admin_projects:
            if project.is_active:
                projects.add(project)
        return list(projects)

    @property
    def projects(self) -> List['Project']:
        """Return active projects (default)."""
        return self.active_projects()

    def former_projects(self, as_of: Optional[datetime] = None) -> Dict[str, List['Project']]:
        """Return non-current project associations, categorized.

        Complements active_projects(): every project the user is linked to
        (member, lead, or admin) that active_projects() excludes, split by why:

          - 'inactive': projects whose active flag is off
          - 'ended':    active projects where every membership has expired

        Both lists are sorted by projcode.
        """
        active = set(self.active_projects(as_of))
        associated = {p for p in self._projects_w_dups if p is not None}
        associated |= set(self.led_projects) | set(self.admin_projects)
        former = associated - active
        return {
            'inactive': sorted((p for p in former if not p.is_active),
                               key=lambda p: p.projcode),
            'ended': sorted((p for p in former if p.is_active),
                            key=lambda p: p.projcode),
        }

    @staticmethod
    def _split_affiliations(associations, fk_attr, as_of=None):
        """Split date-ranged affiliation rows into (current, former).

        Shared by the institution and organization accessors, which differ
        only in the relationship they walk and the FK naming the affiliated
        entity.

        ``current`` is deduplicated on ``fk_attr`` keeping the most recently
        started row — the same entity is frequently linked more than once with
        overlapping windows. ``former`` drops any entity that is also current,
        so a user who left and came back is not reported as both.
        """
        current, former = [], []
        for assoc in associations:
            (current if assoc.is_active_at(as_of) else former).append(assoc)

        newest_first = sorted(current, key=lambda a: a.start_date, reverse=True)
        deduped, seen = [], set()
        for assoc in newest_first:
            fk = getattr(assoc, fk_attr)
            if fk not in seen:
                seen.add(fk)
                deduped.append(assoc)

        former = [a for a in former if getattr(a, fk_attr) not in seen]
        # Most recently ended first; a former row without an end_date is
        # future-dated, so sort it ahead of everything already over.
        former.sort(key=lambda a: (a.end_date is not None, a.end_date or a.start_date),
                    reverse=True)
        return deduped, former

    def active_institutions(self, as_of: Optional[datetime] = None) -> List['UserInstitution']:
        """Currently-effective institution affiliations, newest start first.

        Returns the association rows (not Institution objects) so callers can
        show the affiliation window. Complements former_institutions().
        """
        return self._split_affiliations(self.institutions, 'institution_id', as_of)[0]

    def former_institutions(self, as_of: Optional[datetime] = None) -> List['UserInstitution']:
        """Lapsed institution affiliations, most recently ended first.

        Excludes any institution the user is still affiliated with.
        """
        return self._split_affiliations(self.institutions, 'institution_id', as_of)[1]

    def active_organizations(self, as_of: Optional[datetime] = None) -> List['UserOrganization']:
        """Currently-effective organization affiliations, newest start first."""
        return self._split_affiliations(self.organizations, 'organization_id', as_of)[0]

    def former_organizations(self, as_of: Optional[datetime] = None) -> List['UserOrganization']:
        """Lapsed organization affiliations, most recently ended first."""
        return self._split_affiliations(self.organizations, 'organization_id', as_of)[1]

    @property
    def full_name(self) -> str:
        """Return the user's full name."""
        parts = [self.first_name, self.middle_name, self.last_name]
        return ' '.join(p for p in parts if p)

    @property
    def legacy_full_name(self) -> str:
        """Legacy Java ``User.getFullName``: nickname (else first name), middle, last; blank parts skipped."""
        first = self.nickname if (self.nickname or '').strip() else self.first_name
        return ' '.join(p for p in (first, self.middle_name, self.last_name) if p and p.strip())

    @property
    def display_name(self) -> str:
        """Return the user's display name (nickname or full name)."""
        parts = [self.nickname or self.first_name, self.last_name]
        return ' '.join(p for p in parts if p)

    @property
    def primary_email(self) -> Optional[str]:
        """
        Return the user's primary email address.
        Falls back to first active email if no primary is set.
        """
        for email in self.email_addresses:
            if email.is_primary:
                return email.email_address

        for email in self.email_addresses:
            if email.active or email.active is None:
                return email.email_address

        if self.email_addresses:
            return self.email_addresses[0].email_address

        return None

    @property
    def all_emails(self) -> List[str]:
        """Return all email addresses for this user."""
        return [email.email_address for email in self.email_addresses]

    def get_emails_detailed(self) -> List[Dict[str, any]]:
        """
        Return detailed information about all email addresses.

        Returns:
            List of dicts with keys: email, is_primary, active, created
        """
        return [
            {
                'email': email.email_address,
                'is_primary': bool(email.is_primary),
                'active': email.active if email.active is not None else True,
                'created': email.creation_time
            }
            for email in self.email_addresses
        ]

    @hybrid_property
    def is_accessible(self) -> bool:
        """Check if user can access the system (Python side)."""
        return self.active and not self.locked

    @is_accessible.expression
    def is_accessible(cls):
        """Check if user can access the system (SQL side)."""
        return and_(cls.active == True, cls.locked == False)

    def is_active_at(self, check_date: Optional[datetime] = None) -> bool:
        """Check if user is active at a given date (date-insensitive).
        A user is active if the active flag is set and the account is not locked."""
        return bool(self.active) and not bool(self.locked)

    @hybrid_property
    def is_active(self) -> bool:
        """Check if user is currently active (Python side). Equivalent to is_accessible."""
        return bool(self.active) and not bool(self.locked)

    @is_active.expression
    def is_active(cls):
        """Check if user is currently active (SQL side). Equivalent to is_accessible."""
        return and_(cls.active == True, cls.locked == False)

    def set_login_shell(self, shell_name: str) -> 'User':
        """Apply ``shell_name`` to every active HPC/DAV resource.

        Upserts a ``UserResourceShell`` row per active login resource,
        pointing at that resource's ``ResourceShell`` with matching
        ``shell_name``. Raises ``ValueError`` if any active login
        resource does not offer ``shell_name``.

        Returns self.
        """
        from sam.queries.shells import active_login_resources

        session = self.session
        login_resources = active_login_resources(session)
        if not login_resources:
            return self

        # Resolve the target ResourceShell row for each login resource that
        # offers this shell. Resources without a catalog entry are skipped —
        # they don't participate in the per-(user, resource) shell schema, so
        # there is nothing to write for them. Fail only if no login resource
        # at all offers this shell.
        target_by_resource = {}
        for r in login_resources:
            match = next((s for s in r.shells if s.shell_name == shell_name), None)
            if match is not None:
                target_by_resource[r.resource_id] = match
        if not target_by_resource:
            raise ValueError(
                f"Shell {shell_name!r} is not offered by any active HPC/DAV resource."
            )

        # Upsert per resource. Reuse existing rows (update resource_shell_id in
        # place) so creation_time is preserved.
        existing_by_resource = {}
        for urs in list(self.resource_shells):
            if urs.resource_shell is None:
                continue
            rid = urs.resource_shell.resource_id
            if rid in target_by_resource:
                existing_by_resource[rid] = urs

        for rid, target_shell in target_by_resource.items():
            existing = existing_by_resource.get(rid)
            if existing is None:
                self.resource_shells.append(UserResourceShell(
                    resource_shell_id=target_shell.resource_shell_id,
                ))
            elif existing.resource_shell_id != target_shell.resource_shell_id:
                existing.resource_shell = target_shell

        session.flush()
        return self

    def set_primary_gid(self, unix_gid: int) -> 'User':
        """Set this user's primary GID to ``unix_gid``.

        Validates via ``get_user_group_access(..., include_projects=True)``
        — the same union legacy SAM's ``UserGroupExistsValidator`` used
        (project-derived + adhoc groups, both gated by active allocations
        on configurable resources). Raises ``ValueError`` if ``unix_gid``
        is not in that set. Returns self.
        """
        from sam.queries.lookups import get_user_group_access

        memberships = get_user_group_access(
            self.session, username=self.username, include_projects=True,
        ).get(self.username, [])
        allowed = {m['unix_gid'] for m in memberships if m['unix_gid'] is not None}
        if unix_gid not in allowed:
            raise ValueError(
                f"GID {unix_gid} is not in {self.username}'s available groups."
            )
        self.primary_gid = unix_gid
        self.session.flush()
        return self

    def __str__(self):
        return f"{self.username} ({self.display_name})"

    # ============================================================================
    # Writes (the identity sync is the only producer; SAM never originates users)
    # ============================================================================

    #: Columns ``apply_sync`` may write. Identity columns (username, unix_uid, upid)
    #: are set once, at create, and never changed by a sync.
    SYNC_FIELDS = frozenset({
        'active', 'deactivate', 'locked', 'title', 'first_name', 'middle_name',
        'last_name', 'nickname', 'name_suffix', 'charging_exempt', 'token_type',
        'contact_person_upid', 'deleted', 'academic_status_id', 'login_type_id',
    })

    @classmethod
    def create(cls, session, *, username: str, unix_uid: int, upid: Optional[int] = None,
               active: bool = True) -> 'User':
        """Insert a user mirrored from the identity service; ``apply_sync`` fills the rest."""
        # Legacy stores the common group for every new user (its getter defaults NULL to 1000).
        from .groups import DEFAULT_COMMON_GROUP_GID
        user = cls(username=username, unix_uid=unix_uid, upid=upid, active=active,
                   locked=False, charging_exempt=False, primary_gid=DEFAULT_COMMON_GROUP_GID)
        session.add(user)
        session.flush()
        return user

    def apply_sync(self, **fields) -> 'User':
        """Write each column as the sync sent it, None included (unlike ``update()`` elsewhere, which skips None)."""
        unknown = set(fields) - self.SYNC_FIELDS
        if unknown:
            raise TypeError(f'not sync fields: {sorted(unknown)}')
        for name, value in fields.items():
            setattr(self, name, value)
        self.session.flush()
        return self

    def __repr__(self):
        return f"<User(id={self.user_id}, username='{self.username}', name='{self.full_name}')>"


USER_STATUS_CHANGES = (
    'created', 'deactivation_pending', 'deactivation_canceled', 'reactivated',
    'locked', 'unlocked', 'deactivated', 'restored', 'purged',
)
USER_STATUS_SOURCES = ('ldapsync', 'directory', 'cli', 'lifecycle', 'purge')


#----------------------------------------------------------------------------
class UserStatusEvent(Base):
    """One row per user status change; no FKs, so a purge keeps its own record."""
    __tablename__ = 'user_status_event'
    __table_args__ = (
        Index('user_status_event_user_time', 'username', 'event_time'),
        Index('user_status_event_change_time', 'change', 'event_time'),
    )

    user_status_event_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer)
    username = Column(String(35))
    change = Column(String(24), nullable=False)
    source = Column(String(16), nullable=False)
    event_time = Column(DateTime, nullable=False)
    detail = Column(String(255))
    creation_time = Column(DateTime, nullable=False, default=datetime.now)

    def __str__(self):
        return f"{self.username} - {self.change} ({self.source})"

    @classmethod
    def record(cls, session, user, change: str, *, source: str, when: datetime,
               detail: Optional[str] = None) -> Optional['UserStatusEvent']:
        """Add one event in a savepoint; None when the setting is off or the insert failed."""
        if change not in USER_STATUS_CHANGES:
            raise ValueError(f'unknown user status change: {change!r}')
        if source not in USER_STATUS_SOURCES:
            raise ValueError(f'unknown user status source: {source!r}')
        if not config_bool('USER_STATUS_EVENTS_ENABLED', False):
            return None
        row = cls(user_id=user.user_id, username=user.username, change=change,
                  source=source, event_time=when, detail=detail)
        session.flush()  # the caller's own failure must not be swallowed as the event's
        try:
            with session.begin_nested():
                session.add(row)
                session.flush()
        except OperationalError:
            logger.error('user_status_event insert failed for %s (%s); transaction lost',
                         user.username, change, exc_info=True)
            raise
        except SQLAlchemyError:
            logger.error('user_status_event insert failed for %s (%s)',
                         user.username, change, exc_info=True)
            return None
        return row

    def __repr__(self):
        return f"<UserStatusEvent({self.username!r}, {self.change!r}, {self.event_time})>"


#----------------------------------------------------------------------------
class UserAlias(Base):
    """Stores external identifiers for users."""
    __tablename__ = 'user_alias'

    __table_args__ = (
        Index('user_id', 'user_id', unique=True),
        Index('username', 'username', unique=True),
        Index('idx_orcid_id', 'orcid_id'),
        Index('idx_access_global_id', 'access_global_id'),
    )

    user_alias_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    username = Column(String(35), nullable=False)
    orcid_id = Column(String(20))
    access_global_id = Column(String(31))
    creation_time = Column(DateTime, server_default=text('CURRENT_TIMESTAMP'))  # DB: nullable
    # Generic TIMESTAMP's first argument is `timezone`, not the precision:
    # TIMESTAMP(3) would be timestamptz on Postgres. The MySQL variant keeps
    # the DB's timestamp(3).
    modified_time = Column(DateTime().with_variant(mysql.TIMESTAMP(fsp=3), 'mysql'),
                           server_default=text('CURRENT_TIMESTAMP(3)'))

    user = relationship('User', back_populates='aliases')

    def __str__(self):
        return f"{self.username} - {self.orcid_id}"

    def __repr__(self):
        return f"<UserAlias(username='{self.username}', orcid='{self.orcid_id}')>"


#----------------------------------------------------------------------------
class EmailAddress(Base, TimestampMixin):
    """Email addresses for users."""
    __tablename__ = 'email_address'

    __table_args__ = (
        Index('email_address_user_fk', 'user_id'),
    )

    def __eq__(self, other):
        """Two email addresses are equal if they have the same email_address_id."""
        if not isinstance(other, EmailAddress):
            return False
        return (self.email_address_id is not None and
                self.email_address_id == other.email_address_id)

    def __hash__(self):
        """Hash based on email_address_id for set/dict operations."""
        return (hash(self.email_address_id) if self.email_address_id is not None
                else hash(id(self)))

    email_address_id = Column(Integer, primary_key=True, autoincrement=True)
    email_address = Column(String(255), nullable=False)
    user_id = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    is_primary = Column(Boolean, nullable=False)
    active = Column(Boolean)

    user = relationship('User', back_populates='email_addresses')

    def is_active_at(self, check_date=None) -> bool:
        """Check if email address is active (date-insensitive). None is treated as active."""
        return self.active is None or bool(self.active)

    @hybrid_property
    def is_active(self) -> bool:
        """Check if email address is active (Python side). None is treated as active."""
        return self.active is None or bool(self.active)

    @is_active.expression
    def is_active(cls):
        """Check if email address is active (SQL side). None is treated as active."""
        return or_(cls.active.is_(None), cls.active == True)

    def __str__(self):
        return f"{self.email_address}"

    def __repr__(self):
        return f"<EmailAddress(email='{self.email_address}', primary={self.is_primary})>"


#----------------------------------------------------------------------------
class Phone(Base, TimestampMixin):
    """Phone numbers for users."""
    __tablename__ = 'phone'

    __table_args__ = (
        Index('phone_user_fk', 'user_id'),
        Index('phone_phone_type_fk', 'ext_phone_type_id'),
    )

    ext_phone_id = Column(Integer, primary_key=True, autoincrement=True)
    ext_phone_type_id = Column(Integer, ForeignKey('phone_type.ext_phone_type_id'),
                               nullable=False)
    user_id = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    phone_number = Column(String(50), nullable=False)

    phone_type = relationship('PhoneType', back_populates='phones')
    user = relationship('User', back_populates='phones')

    def __str__(self):
        return f"{self.phone_number}"

    def __repr__(self):
        return f"<Phone(number='{self.phone_number}', type='{self.phone_type.phone_type if self.phone_type else None}')>"


#----------------------------------------------------------------------------
class PhoneType(Base, TimestampMixin):
    """Types of phone numbers."""
    __tablename__ = 'phone_type'

    ext_phone_type_id = Column(Integer, primary_key=True, autoincrement=True)
    phone_type = Column(String(25), nullable=False)

    phones = relationship('Phone', back_populates='phone_type')

    def __str__(self):
        return f"{self.phone_type}"

    def __repr__(self):
        return f"<PhoneType(type='{self.phone_type}')>"


#----------------------------------------------------------------------------
class UserResourceHome(Base, TimestampMixin):
    """Home directories for users on resources."""
    __tablename__ = 'user_resource_home'

    __table_args__ = (
        Index('user_resource_home_users_fk', 'user_id'),
        Index('user_resource_home_resources_fk', 'resource_id'),
    )

    user_resource_home_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    resource_id = Column(Integer, ForeignKey('resources.resource_id'), nullable=False)
    home_directory = Column(String(1024), nullable=False)

    user = relationship('User', back_populates='resource_homes')
    resource = relationship('Resource', back_populates='user_homes')

    def __str__(self):
        return f"{self.user_id} - {self.home_directory}"

    def __repr__(self):
        return f"<UserResourceHome(user_id={self.user_id}, dir='{self.home_directory}')>"


#----------------------------------------------------------------------------
class UserResourceShell(Base, TimestampMixin):
    """Shell preferences for users on resources."""
    __tablename__ = 'user_resource_shell'

    __table_args__ = (
        Index('user_resource_shell_users_fk', 'user_id'),
        Index('user_resource_shell_resource_shell_fk', 'resource_shell_id'),
        Index('idx_user_resource_shell_uniq',
              'user_id', 'resource_shell_id', unique=True),
    )

    user_resource_shell_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    resource_shell_id = Column(Integer, ForeignKey('resource_shell.resource_shell_id'),
                              nullable=False)

    user = relationship('User', back_populates='resource_shells')
    resource_shell = relationship('ResourceShell', back_populates='user_shells')

    def __str__(self):
        return f"UserResourceShell {self.user_resource_shell_id}: user={self.user_id} / shell={self.resource_shell_id}"

    def __repr__(self):
        return f"<UserResourceShell(id={self.user_resource_shell_id}, user_id={self.user_id}, shell_id={self.resource_shell_id})>"


# ============================================================================
# Institution Management
# ============================================================================


#----------------------------------------------------------------------------
class LoginType(Base):
    """Types of login accounts."""
    __tablename__ = 'login_type'

    login_type_id = Column(Integer, primary_key=True)
    type = Column(String(30), nullable=False)

    users = relationship('User', back_populates='login_type')

    def __str__(self):
        return f"{self.type}"

    def __repr__(self):
        return f"<LoginType(type='{self.type}')>"


#----------------------------------------------------------------------------
class AcademicStatus(Base, TimestampMixin, SoftDeleteMixin, ActiveFlagMixin):
    """Academic status types (Faculty, Student, etc.)."""
    __tablename__ = 'academic_status'

    academic_status_id = Column(Integer, primary_key=True, autoincrement=True)
    academic_status_code = Column(String(2), nullable=False)
    description = Column(String(100), nullable=False)

    users = relationship('User', back_populates='academic_status')

    def is_active_at(self, check_date=None) -> bool:
        """Check if academic status is active (date-insensitive). Must be active AND not deleted."""
        return bool(self.active) and not bool(self.deleted)

    @hybrid_property
    def is_active(self) -> bool:
        """Check if academic status is active (Python side). Must be active AND not deleted."""
        return bool(self.active) and not bool(self.deleted)

    @is_active.expression
    def is_active(cls):
        """Check if academic status is active (SQL side). Must be active AND not deleted."""
        return and_(cls.active == True, cls.deleted == False)

    def __str__(self):
        return f"{self.academic_status_code}"

    def __repr__(self):
        return f"<AcademicStatus(code='{self.academic_status_code}', desc='{self.description}')>"


#-------------------------------------------------------------------------em-
