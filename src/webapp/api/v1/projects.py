"""
Project API endpoints (v1).

Provides RESTful API for project management with RBAC.

Example usage:
    GET /api/v1/projects?page=1&per_page=50
    GET /api/v1/projects/ABC123
    GET /api/v1/projects/ABC123/allocations
    GET /api/v1/projects/expiring?days=30
"""

from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user
from flask import abort
from webapp.utils.rbac import (
    has_permission_any_facility, Permission, user_facility_scope,
)
from webapp.utils.api_auth import api_key_allowed, login_or_token_required, token_ident
from webapp.extensions import db
from sam.schemas import (
    ProjectSchema, ProjectListSchema, ProjectSummarySchema,
    AllocationWithUsageSchema, UserSummarySchema, CompJobSchema
)
from webapp.api.helpers import register_error_handlers, get_project_or_404, parse_date_range
from webapp.api.access_control import (
    require_admin_change,
    require_project_access,
    require_project_member_access,
    require_project_permission,
)
from datetime import datetime, timedelta

bp = Blueprint('api_projects', __name__)
register_error_handlers(bp)


# ============================================================================
# Helper Functions
# ============================================================================

def _parse_project_filter_params():
    """
    Parse common filter parameters for project queries.

    Returns:
        dict with parsed filter parameters:
            - facility_names: List of facility names (or None for all)
            - resource_name: Optional resource name filter
            - days: Number of days (context-dependent)
    """
    # Parse facility names (can be comma-separated or multiple params)
    facility_names = request.args.getlist('facility_names')
    if not facility_names:
        # Check for single 'facility' param for backwards compatibility
        facility = request.args.get('facility', '').strip()
        if facility:
            facility_names = [facility]
        else:
            facility_names = None

    # Parse resource name
    resource_name = request.args.get('resource', '').strip()
    resource_name = resource_name if resource_name else None

    # Parse days parameter (meaning depends on endpoint context)
    days = request.args.get('days', type=int)

    return {
        'facility_names': facility_names,
        'resource_name': resource_name,
        'days': days
    }


def _format_project_allocation_tuple(project, alloc, res_name, days_value, days_label_key):
    """
    Format a (Project, Allocation, resource_name, days) tuple for JSON response.

    Args:
        project: Project object
        alloc: Allocation object
        res_name: Resource name string
        days_value: Number of days (remaining or since expiration)
        days_label_key: JSON key for days value ('days_remaining' or 'days_since_expiration')

    Returns:
        dict with formatted project allocation data
    """
    return {
        'projcode': project.projcode,
        'title': project.title,
        'lead_username': project.lead.username if project.lead else None,
        'lead_name': project.lead.full_name if project.lead else None,
        'admin_username': project.admin.username if project.admin else None,
        'active': project.active,
        'resource_name': res_name,
        days_label_key: days_value,
        'allocation_end_date': alloc.end_date.isoformat() if alloc.end_date else None,
        'allocation_start_date': alloc.start_date.isoformat() if alloc.start_date else None,
    }


# ============================================================================
# Routes
# ============================================================================

@bp.route('/', methods=['GET'])
@login_or_token_required()
def list_projects():
    """
    GET /api/v1/projects - List projects with pagination and filtering.

    Query parameters:
        page (int): Page number (default: 1)
        per_page (int): Items per page (default: 50, max: 1000)
        search (str): Search term for projcode/title
        active (bool): Filter by active status
        facility (str): Filter by facility name

    Returns:
        JSON with projects list, pagination info
    """
    page = request.args.get('page', 1, type=int)
    per_page = min(request.args.get('per_page', 50, type=int), 1000)
    search = request.args.get('search', '')
    active = request.args.get('active', type=lambda v: v.lower() == 'true')
    facility = request.args.get('facility', '')

    from sam.queries.projects import search_projects_by_code_or_title, get_active_projects
    from sam.projects.projects import Project
    from sam.accounting.allocations import AllocationType
    from sam.resources.facilities import Facility, Panel

    # Facility-scope the caller. None -> no restriction (system holder, or an
    # API key: key grants are never facility-scoped). A set -> restrict to those
    # facilities, and 403 an explicit ?facility=<other> rather than return nothing.
    ident = token_ident()
    if ident is not None:
        if not api_key_allowed(ident, Permission.VIEW_PROJECTS):
            abort(403)
        allowed = None
    else:
        if not has_permission_any_facility(current_user, Permission.VIEW_PROJECTS):
            abort(403)
        allowed = user_facility_scope(current_user, Permission.VIEW_PROJECTS)
    if allowed is not None and facility and facility not in allowed:
        abort(403)
    facility_filter = None if allowed is None else sorted(allowed)

    total = 0
    projects = []

    # Build query based on filters
    if search:
        projects_list = search_projects_by_code_or_title(
            db.session, search, active=active, facility_names=facility_filter,
        )
        total = len(projects_list)
        start = (page - 1) * per_page
        end = start + per_page
        projects = projects_list[start:end]
    elif facility:
        # Explicit single-facility filter already intersected with scope above.
        projects = get_active_projects(db.session, facility_name=facility)
        total = len(projects)
    else:
        query = db.session.query(Project)
        if active is not None:
            query = query.filter(Project.is_active if active else ~Project.is_active)
        if facility_filter is not None:
            query = query\
                .join(AllocationType, Project.allocation_type_id == AllocationType.allocation_type_id)\
                .join(Panel, AllocationType.panel_id == Panel.panel_id)\
                .join(Facility, Panel.facility_id == Facility.facility_id)\
                .filter(Facility.facility_name.in_(facility_filter))
        total = query.count()
        projects = query.limit(per_page).offset((page - 1) * per_page).all()

    # Serialize projects using ProjectListSchema
    projects_data = ProjectListSchema(many=True).dump(projects)

    return jsonify({
        'projects': projects_data,
        'page': page,
        'per_page': per_page,
        'total': total
    })


def _warm_contract_graph(project):
    """Preload the contract graph `ProjectSchema.get_contracts` walks.

    `ContractSummarySchema` flattens four relationships per contract (source,
    PI, monitor, program). Left lazy that is 4 round trips per contract on a
    row the access-control decorator already loaded — 69 queries for this
    field alone on the worst project (7 contracts), against 11 before the
    schema carried structured contracts.

    One `selectin` pass over the whole set puts every object in the identity
    map, so the schema's traversal hits zero further queries. Same reasoning
    as `get_contracts_with_pi`'s eager loads; the `lazyload` guards likewise
    keep the user loads from dragging in accounts and email addresses that
    the summary schema never reads.

    **The caller must keep the returned list alive until after `dump()`.**
    The identity map holds weak references, so discarding it lets the warmed
    objects be collected and reloaded unloaded — which measured as no
    improvement at all (78 queries) rather than the 12 this achieves.
    """
    from sqlalchemy.orm import selectinload, lazyload
    from sam.core.users import User
    from sam.projects.contracts import Contract, ProjectContract

    return (
        db.session.query(Contract)
        .join(ProjectContract, ProjectContract.contract_id == Contract.contract_id)
        .filter(ProjectContract.project_id == project.project_id)
        .options(
            selectinload(Contract.contract_source),
            selectinload(Contract.nsf_program),
            selectinload(Contract.principal_investigator).lazyload(User.accounts),
            selectinload(Contract.principal_investigator).lazyload(User.email_addresses),
            selectinload(Contract.contract_monitor).lazyload(User.accounts),
            selectinload(Contract.contract_monitor).lazyload(User.email_addresses),
        ).all()
    )


@bp.route('/<projcode>', methods=['GET'])
@login_or_token_required()
@require_project_access
def get_project(project):
    """
    GET /api/v1/projects/<projcode> - Get project details with tree structure.

    Access control: Requires VIEW_PROJECTS permission OR user must be a project member.

    Query parameters:
        max_depth (int): Maximum depth for tree traversal (default: 4)
                        Controls how deep the project tree is expanded.
                        Set to 0 to disable tree expansion.

    Returns:
        JSON with project details including:
        - breadcrumb_path: List of projcodes from root to current project
        - tree_depth: Depth of current project in tree (0 = root)
        - tree: Full tree structure from root with nested children
    """
    # Get max_depth parameter (default: 4)
    max_depth = request.args.get('max_depth', 4, type=int)

    # Held until after dump() — the identity map is weak-referenced, so
    # dropping this on the floor un-warms the graph. See the helper.
    _warmed_contracts = _warm_contract_graph(project)   # noqa: F841

    # Serialize project using ProjectSchema with tree context
    schema = ProjectSchema()
    schema.context = {
        'max_depth': max_depth,
        'session': db.session
    }
    return jsonify(schema.dump(project))


@bp.route('/<projcode>/members', methods=['GET'])
@login_or_token_required()
@require_project_member_access(Permission.VIEW_PROJECT_MEMBERS)
def get_project_members(project):
    """
    GET /api/v1/projects/<projcode>/members - Get project members.

    Access control: Requires VIEW_PROJECT_MEMBERS permission OR user must be a project member.

    Returns:
        JSON with lead, admin, and all members
    """
    # Use UserSummarySchema for consistent serialization
    schema = UserSummarySchema()

    # Get lead and admin from project relationships
    lead = schema.dump(project.lead) if project.lead else None
    admin = schema.dump(project.admin) if project.admin else None

    # project.users already includes the lead and admin; members lists everyone else.
    all_users = project.users
    members = [
        schema.dump(u) for u in all_users
        if u != project.lead and u != project.admin
    ]

    return jsonify({
        'projcode': project.projcode,
        'lead': lead,
        'admin': admin,
        'members': members,
        'total_members': len(all_users)
    })


@bp.route('/<projcode>/allocations', methods=['GET'])
@login_or_token_required()
@require_project_member_access(Permission.VIEW_ALLOCATIONS)
def get_project_allocations(project):
    """
    GET /api/v1/projects/<projcode>/allocations - Get project allocations with usage.

    Access control: Requires VIEW_ALLOCATIONS permission OR user must be a project member.

    **ENHANCED**: Now includes usage data (used, remaining, percent_used) like sam_search.py output.

    Query parameters:
        resource (str): Filter by resource name
        include_adjustments (bool): Include manual adjustments (default: true)

    Returns:
        JSON with allocations including usage details for the project
    """
    from sam.accounting.accounts import Account

    resource_name = request.args.get('resource')
    include_adjustments = request.args.get('include_adjustments', 'true').lower() == 'true'

    # Get accounts with allocations
    query = db.session.query(Account).filter(
        Account.project_id == project.project_id,
        Account.is_active
    )

    if resource_name:
        from sam.resources.resources import Resource
        query = query.join(Resource).filter(Resource.resource_name == resource_name)

    from sam.queries.allocation_state import read_model_rows_for

    allocations_data = []
    now = datetime.now()
    state = read_model_rows_for(db.session, project)

    for account in query.all():
        # Find active allocation
        for alloc in account.allocations:
            if alloc.is_active_at(now) and not alloc.deleted:
                # Serialize with AllocationWithUsageSchema for full usage details
                schema = AllocationWithUsageSchema()
                schema.context = {
                    'account': account,
                    'session': db.session,
                    'include_adjustments': include_adjustments,
                    'state': state.get(alloc.allocation_id),
                }
                alloc_data = schema.dump(alloc)
                allocations_data.append(alloc_data)

    return jsonify({
        'projcode': project.projcode,
        'allocations': allocations_data,
        'total': len(allocations_data)
    })


@bp.route('/expiring', methods=['GET'])
@login_or_token_required(Permission.VIEW_ALLOCATIONS)
def get_expiring_projects():
    """
    GET /api/v1/projects/expiring - Get projects with expiring allocations.

    Query parameters:
        days (int): Days in future to check (default: 30)
        facility_names (list): Filter by facility names (can specify multiple)
        facility (str): Single facility filter (backwards compatibility)
        resource (str): Filter by resource name

    Returns:
        JSON with expiring projects including days_remaining and allocation dates
    """
    from sam.queries.expirations import get_projects_expiring_soon

    # Parse filter parameters using common helper
    filters = _parse_project_filter_params()
    days = filters['days'] if filters['days'] is not None else 30

    # Query for expiring projects
    expiring = get_projects_expiring_soon(
        db.session,
        days=days,
        facility_names=filters['facility_names'],
        resource_name=filters['resource_name']
    )

    # Format results using common helper
    expiring_data = [
        _format_project_allocation_tuple(project, alloc, res_name, days_value, 'days_remaining')
        for project, alloc, res_name, days_value in expiring
    ]

    return jsonify({
        'expiring_projects': expiring_data,
        'days': days,
        'facility_names': filters['facility_names'],
        'resource_name': filters['resource_name'],
        'total': len(expiring_data)
    })


@bp.route('/recently_expired', methods=['GET'])
@login_or_token_required(Permission.VIEW_ALLOCATIONS)
def get_recently_expired_projects():
    """
    GET /api/v1/projects/recently_expired - Get projects with recently expired allocations.

    Query parameters:
        min_days (int): Minimum days since expiration (default: 90)
        max_days (int): Maximum days since expiration (default: 365)
        facility_names (list): Filter by facility names (can specify multiple)
        facility (str): Single facility filter (backwards compatibility)
        resource (str): Filter by resource name

    Returns:
        JSON with expired projects including days_since_expiration and allocation dates

    Example:
        GET /api/v1/projects/recently_expired?min_days=90&max_days=180&facility_names=UNIV
        Returns projects with allocations that expired 90-180 days ago for UNIV facility
    """
    from sam.queries.expirations import get_projects_with_expired_allocations

    # Parse filter parameters using common helper
    filters = _parse_project_filter_params()

    # Parse min/max days for expired range
    min_days = request.args.get('min_days', 90, type=int)
    max_days = request.args.get('max_days', 365, type=int)

    # Query for recently expired projects
    expired = get_projects_with_expired_allocations(
        session=db.session,
        min_days_expired=min_days,
        max_days_expired=max_days,
        facility_names=filters['facility_names'],
        resource_name=filters['resource_name'],
        include_inactive_projects=False
    )

    # Format results using common helper
    expired_data = [
        _format_project_allocation_tuple(project, alloc, res_name, days_value, 'days_since_expiration')
        for project, alloc, res_name, days_value in expired
    ]

    return jsonify({
        'expired_projects': expired_data,
        'min_days': min_days,
        'max_days': max_days,
        'facility_names': filters['facility_names'],
        'resource_name': filters['resource_name'],
        'total': len(expired_data)
    })


# ============================================================================
# Member Management Routes
# ============================================================================

@bp.route('/<projcode>/members', methods=['POST'])
@login_required
@require_project_permission(Permission.EDIT_PROJECT_MEMBERS)
def add_member(project):
    """
    POST /api/v1/projects/<projcode>/members - Add a member to a project.

    JSON body:
        username (str): Username to add (required)
        start_date (str): Membership start date YYYY-MM-DD (optional, defaults to today)
        end_date (str): Membership end date YYYY-MM-DD (optional, null for no end)

    Returns:
        JSON with success status and member info
    """
    from sam.manage import add_user_to_project, management_transaction
    from sam.core.users import User
    from sam.schemas.forms import AddMemberForm
    from marshmallow import ValidationError

    # Validate and coerce input (dates, ordering) via form schema
    data = request.get_json() or request.form
    try:
        form_data = AddMemberForm().load(data)
    except ValidationError as e:
        errors = AddMemberForm.flatten_errors(e.messages)
        return jsonify({'error': errors[0] if errors else 'Invalid input'}), 400

    username = form_data['username']
    start_date = datetime.combine(form_data['start_date'], datetime.min.time()) if form_data.get('start_date') else None
    end_date = form_data.get('end_date')  # already a datetime or None from post_load

    user = db.session.query(User).filter_by(username=username).first()
    if not user:
        return jsonify({'error': f'User "{username}" not found'}), 404

    try:
        with management_transaction(db.session):
            add_user_to_project(db.session, project.project_id, user.user_id, start_date, end_date)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Failed to add member: {str(e)}'}), 500

    return jsonify({
        'success': True,
        'message': f'Added {username} to project {project.projcode}',
        'member': {
            'username': user.username,
            'display_name': user.display_name,
            'user_id': user.user_id
        }
    })


@bp.route('/<projcode>/members/<username>', methods=['DELETE'])
@login_required
@require_project_permission(Permission.EDIT_PROJECT_MEMBERS)
def remove_member(project, username):
    """
    DELETE /api/v1/projects/<projcode>/members/<username> - Remove a member from a project.

    Returns:
        JSON with success status
    """
    from sam.manage import remove_user_from_project, management_transaction
    from sam.core.users import User

    user = db.session.query(User).filter_by(username=username).first()
    if not user:
        return jsonify({'error': f'User "{username}" not found'}), 404

    try:
        with management_transaction(db.session):
            remove_user_from_project(db.session, project.project_id, user.user_id)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Failed to remove member: {str(e)}'}), 500

    return jsonify({
        'success': True,
        'message': f'Removed {username} from project {project.projcode}'
    })


@bp.route('/<projcode>/admin', methods=['PUT'])
@login_required
@require_admin_change
def update_admin(project):
    """
    PUT /api/v1/projects/<projcode>/admin - Change the project admin.

    JSON body:
        admin_username (str): Username for new admin (empty string to clear admin)

    Returns:
        JSON with success status and new admin info
    """
    from sam.manage import change_project_admin, management_transaction
    from sam.core.users import User

    data = request.get_json() or request.form
    admin_username = data.get('admin_username', '').strip() if data.get('admin_username') else ''

    if admin_username:
        new_admin = db.session.query(User).filter_by(username=admin_username).first()
        if not new_admin:
            return jsonify({'error': f'User "{admin_username}" not found'}), 404

        try:
            with management_transaction(db.session):
                change_project_admin(db.session, project.project_id, new_admin.user_id)
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': f'Failed to change admin: {str(e)}'}), 500

        return jsonify({
            'success': True,
            'message': f'Changed admin to {admin_username}',
            'admin': {
                'username': new_admin.username,
                'display_name': new_admin.display_name,
                'user_id': new_admin.user_id
            }
        })
    else:
        # Clear admin
        try:
            with management_transaction(db.session):
                change_project_admin(db.session, project.project_id, None)
        except Exception as e:
            return jsonify({'error': f'Failed to clear admin: {str(e)}'}), 500

        return jsonify({
            'success': True,
            'message': 'Cleared project admin',
            'admin': None
        })


@bp.route('/<projcode>/jobs', methods=['GET'])
@login_or_token_required()
@require_project_member_access(Permission.VIEW_ALLOCATIONS)
def get_project_jobs(project):
    """
    GET /api/v1/projects/<projcode>/jobs - Get job history for a project.

    Access control: Requires VIEW_ALLOCATIONS permission OR user must be a project member.

    Query parameters:
        resource (str): Resource name (required)
        start_date (str): Start date (YYYY-MM-DD) - optional, defaults to 30 days ago
        end_date (str): End date (YYYY-MM-DD) - optional, defaults to today
        limit (int): Number of jobs to return (default: 100, max: 1000)

    Returns:
        JSON with list of jobs including job ID, date/time, and resource usage
    """
    from sam.activity.computational import CompJob

    projcode = project.projcode
    resource_name = request.args.get('resource')
    limit = min(int(request.args.get('limit', 100)), 1000)

    if not resource_name:
        return jsonify({'error': 'Resource parameter is required'}), 400

    # Parse dates
    start_date, end_date, error = parse_date_range(days_back=30)
    if error:
        return error

    # Query jobs for this project and resource
    jobs = db.session.query(CompJob).filter(
        CompJob.projcode == projcode,
        CompJob.resource == resource_name,
        CompJob.activity_date >= start_date,
        CompJob.activity_date <= end_date
    ).order_by(CompJob.activity_date.desc()).limit(limit).all()

    # Serialize using CompJobSchema
    jobs_data = CompJobSchema(many=True).dump(jobs)

    return jsonify({
        'projcode': projcode,
        'resource_name': resource_name,
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'total_jobs': len(jobs_data),
        'jobs': jobs_data
    })
