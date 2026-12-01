#!/usr/bin/env python3
"""
SAM Admin CLI - Administrative commands.

Administrative commands for SAM database management and validation.
"""

import os
import sys
import click
from datetime import datetime

from config import SAMConfig
from cli.core.output import refuse_json_write, print_table
from cli.core.context import Context
from cli.core.options import directory_option, format_option, provisioning_option, usage_error, verbose_option
from cli.core.utils import EXIT_SUCCESS, EXIT_ERROR, configure_logging
from cli.user.commands import UserAdminCommand
from cli.project.commands import (
    ProjectAdminCommand,
    ProjectReconcileCommand,
    ProjectExpirationCommand,
    ProjectTreeAuditCommand,
)
from cli.accounting.commands import AccountingAdminCommand
from cli.accounting.dates import validate_accounting_dates, resolve_accounting_dates
from cli.contracts.commands import ContractsAuditCommand
from cli.last_seen.commands import LastSeenCommand
from cli.security.commands import RbacCommand
from cli.directory.commands import DirectoryReportCommand
from cli.group_masks.commands import MasksCommand
from cli.storage.commands import StorageDriftCommand
from cli.tasks.commands import TasksCommand
from cli.xras.commands import XrasCommand
from sam.queries.storage_drift import STATES, TRUSTED_SOURCES
from sam.queries.xras_actions import XRAS_ACTION_STATUSES

# Default base URL for the running webapp.
_DEFAULT_API_BASE = 'https://samuel.k8s.ucar.edu'


pass_context = click.make_pass_decorator(Context, ensure=True)
CONTEXT_SETTINGS = dict(help_option_names=['-h', '--help'])


@click.group(context_settings=CONTEXT_SETTINGS)
@click.option('--verbose', '-v', is_flag=True, help='Show detailed information')
@click.option('--format', 'output_format',
              type=click.Choice(['rich', 'json']), default='rich',
              help='Output format (default: rich)')
@pass_context
def cli(ctx: Context, verbose: bool, output_format: str):
    """Administrative commands for SAM database"""
    try:
        SAMConfig.validate()
    except EnvironmentError as e:
        ctx.stderr_console.print(str(e), style="bold red")
        sys.exit(EXIT_ERROR)

    ctx.verbose = verbose
    configure_logging(verbose)
    ctx.output_format = output_format

    # NO database connection here. `Context.require_sam()` opens one on first
    # use, so a subcommand that never queries SAM MySQL never needs it to be
    # up. See SCHEDULED_TASKS.md § 3.2 — `tasks --run-due` prunes Postgres and
    # must not die on a SAM outage.


@cli.command()
@click.argument('username')
@click.option('--validate', is_flag=True, help='Validate user data integrity')
@click.option('--list-projects', is_flag=True, help='List all projects')
@verbose_option()
@provisioning_option
@click.option('--deactivation', is_flag=True,
              help="Show the memberships the user's last deactivation closed (read-only)")
@click.option('--restore-deactivation', 'restore_deactivation', is_flag=True,
              help='Reopen the memberships the last deactivation closed')
@directory_option
@click.option('--directory-apply', 'directory_apply', is_flag=True,
              help='Patch the user from the directory record (person, positions, collaborations; '
                   'the DIRECTORY_APPLY_<KIND> levers gate only the sync hook)')
@click.option('--dry-run', is_flag=True,
              help='With --restore-deactivation or --directory-apply: report only')
@format_option
@pass_context
def user(ctx: Context, username, validate, list_projects, verbose,
         deactivation, restore_deactivation, directory, directory_apply, dry_run):
    """Administrative user commands."""
    if dry_run and not (deactivation or restore_deactivation or directory_apply):
        usage_error(ctx, 'Error: --dry-run needs --restore-deactivation or --directory-apply')
    if directory_apply and (deactivation or restore_deactivation):
        usage_error(ctx, 'Error: --directory-apply and --restore-deactivation are separate writes')
    command = UserAdminCommand(ctx)
    exit_code = command.execute(username, validate=validate, list_projects=list_projects,
                                deactivation=deactivation,
                                restore_deactivation=restore_deactivation, dry_run=dry_run,
                                directory=directory, directory_apply=directory_apply)
    sys.exit(exit_code)


@cli.command()
@click.argument('projcode', required=False)
@click.option('--validate', is_flag=True, help='Validate project data')
@click.option('--reconcile', is_flag=True,
              help='Give the lead, admin and every member access to every active project resource')
@click.option('--reconcile-lead-admin', 'reconcile_lead_admin', is_flag=True,
              help='Like --reconcile, but only the lead and admin')
@click.option('--all', 'all_projects', is_flag=True,
              help='With --reconcile/--reconcile-lead-admin: every active project (no projcode)')
@click.option('--audit-trees', 'audit_trees', is_flag=True,
              help='Audit project allocation trees DB-wide (no projcode needed)')
@click.option('--resource', 'audit_resource', type=str, default=None,
              help='[audit-trees] Limit the audit to one resource (e.g. Derecho)')
@click.option('--upcoming-expirations', '-f', is_flag=True, help='Search for upcoming project expirations')
@click.option('--recent-expirations', '-p', is_flag=True, help='Show recently expired projects')
@click.option('--notify', is_flag=True, help='Send email notifications (requires --upcoming-expirations)')
@click.option('--dry-run', is_flag=True,
              help='With --notify: preview emails without sending. '
                   'With a reconcile flag: report what would be added, write nothing.')
@click.option('--email-list', type=str, help='Comma-separated list of additional email recipients')
@click.option('--deactivate', is_flag=True, help='Deactivate expired projects (requires --recent-expirations)')
@click.option('--force', is_flag=True,
              help='With --deactivate: skip the confirmation prompt. '
                   'With --notify: re-send to recipients already notified '
                   'about this expiration (overrides suppression).')
@click.option('--since', type=click.DateTime(formats=['%Y-%m-%d']), default=None,
              help='Look back to this date for --recent-expirations (e.g., 2024-01-01)')
@click.option('--list-users', is_flag=True, help='List all users')
@click.option('--facilities', '-F', multiple=True, default=['UNIV', 'WNA'], help='Facilities to include (default: UNIV, WNA). Use * for all facilities.')
@verbose_option()
@provisioning_option
@format_option
@pass_context
def project(ctx: Context, projcode, validate, reconcile, reconcile_lead_admin, all_projects, audit_trees, audit_resource,
            upcoming_expirations, recent_expirations,
            notify, dry_run, email_list, deactivate, force, since, list_users, facilities, verbose):
    """Administrative project commands."""


    # Validate that --resource requires --audit-trees
    if audit_resource and not audit_trees:
        usage_error(ctx, "Error: --resource requires --audit-trees")

    # Validate that --notify requires --upcoming-expirations
    if notify and not upcoming_expirations:
        usage_error(ctx, "Error: --notify requires --upcoming-expirations")

    any_reconcile = reconcile or reconcile_lead_admin
    if reconcile and reconcile_lead_admin:
        usage_error(ctx, "Error: use one of --reconcile / --reconcile-lead-admin")
    if all_projects and not any_reconcile:
        usage_error(ctx, "Error: --all requires --reconcile or --reconcile-lead-admin")
    if all_projects and projcode:
        usage_error(ctx, "Error: give a projcode or --all, not both")

    # Validate that --dry-run requires --notify or a reconcile flag
    if dry_run and not (notify or any_reconcile):
        usage_error(ctx, "Error: --dry-run requires --notify, --reconcile or --reconcile-lead-admin")

    if all_projects:
        sys.exit(ProjectReconcileCommand(ctx).execute(
            None, lead_admin_only=reconcile_lead_admin, dry_run=dry_run))

    # Validate that --deactivate requires --recent-expirations
    if deactivate and not recent_expirations:
        usage_error(ctx, "Error: --deactivate requires --recent-expirations")

    # --force means "skip the protection" on both surfaces that have one:
    # the deactivation confirmation prompt, and notification suppression.
    if force and not (deactivate or notify):
        usage_error(ctx, "Error: --force requires --deactivate or --notify")

    # DB-wide tree audit — no projcode (the invariant spans trees, not projects)
    if audit_trees:
        command = ProjectTreeAuditCommand(ctx)
        sys.exit(command.execute(resource_name=audit_resource))

    # Handle facility filtering - '*' means all facilities
    facility_filter = None if '*' in facilities else list(facilities)

    # Handle upcoming expirations with optional notification
    if upcoming_expirations:
        command = ProjectExpirationCommand(ctx)
        exit_code = command.execute(
            upcoming=True,
            list_users=list_users,
            facility_filter=facility_filter,
            notify=notify,
            dry_run=dry_run,
            email_list=email_list,
            force=force,
        )
        sys.exit(exit_code)

    # Handle recent expirations with optional deactivation
    if recent_expirations:
        command = ProjectExpirationCommand(ctx)
        exit_code = command.execute(
            upcoming=False,
            since=since,
            list_users=list_users,
            facility_filter=facility_filter,
            deactivate=deactivate,
            force=force
        )
        sys.exit(exit_code)

    # Require projcode for other operations
    if not projcode:
        usage_error(ctx, "Error: projcode argument is required unless using --upcoming-expirations, "
                         "--recent-expirations, --audit-trees, or --all", show_help=True)

    command = ProjectAdminCommand(ctx)
    exit_code = command.execute(projcode, validate=validate, reconcile=any_reconcile,
                                lead_admin_only=reconcile_lead_admin, dry_run=dry_run,
                                list_users=list_users)
    sys.exit(exit_code)


@cli.command()
@click.option('--validate', is_flag=True,
              help='Audit contract data hygiene (read-only)')
@click.option('--all', 'audit_all', is_flag=True,
              help='[validate] Audit all contracts, not just open ones')
@click.option('--check-sources', 'check_sources', is_flag=True,
              help='[validate] Also compare each contract against its funding '
                   'source (slow — hits the network)')
@click.option('--limit', type=int, default=None,
              help='[check-sources] Stop after N contracts')
@click.option('--sleep', 'sleep_between', type=float, default=0.3,
              show_default=True,
              help='[check-sources] Seconds to wait between provider requests')
@verbose_option()
@format_option
@pass_context
def contracts(ctx: Context, validate, audit_all, check_sources, limit,
              sleep_between, verbose):
    """Administrative contract commands.

    \b
    Read-only data-hygiene audit over the contract table.  Reports what is
    wrong; corrections are made through the webapp's edit form.

    \b
    Defaults to open contracts (inside their date window).  --all widens to
    every contract, which surfaces long-expired rows nobody will fix but
    makes the otherwise-vacuous checks meaningful.

    \b
    --check-sources compares title, dates, number, program and — for NSF —
    PI and Monitor against what the funding agency reports.  It is the only
    check that finds *stale* values rather than missing ones.  Set
    CACHE_REDIS_URL to share the webapp's warm award cache; without it the
    per-process fallback holds AWARD_LOOKUP_CACHE_SIZE (256) entries, fewer
    than the open contract count, so a full run partially evicts itself.
    """

    if audit_all and not validate:
        usage_error(ctx, "Error: --all requires --validate")

    if check_sources and not validate:
        usage_error(ctx, "Error: --check-sources requires --validate")

    if limit is not None and not check_sources:
        usage_error(ctx, "Error: --limit requires --check-sources")

    if not validate:
        usage_error(ctx, "Error: no action specified (use --validate)", show_help=True)

    command = ContractsAuditCommand(ctx)
    sys.exit(command.execute(active_only=not audit_all,
                             check_sources=check_sources,
                             limit=limit,
                             sleep_between=sleep_between))


@cli.command()
# --- Mode selectors (mutually exclusive — pick exactly one) ----------------
@click.option('--comp', is_flag=True,
              help='Mode: post computational charge summaries')
@click.option('--disk', is_flag=True,
              help='Mode: post disk charge summaries')
@click.option('--reconcile-quotas', 'reconcile_quotas', type=click.Path(exists=True, dir_okay=False),
              default=None, metavar='PATH',
              help='Mode: reconcile SAM allocations against a storage quota file (requires --resource): '
                   'GPFS cs_usage.json (Campaign_Store) or an hdig acct.<fs>.YYYY-MM-DD '
                   'report (Campaign_Store, Destor)')
# --- Common ----------------------------------------------------------------
@click.option('--resource', type=str, default=None,
              help='[disk/reconcile] Resource name (e.g. Campaign_Store)')
@click.option('--dry-run', is_flag=True,
              help='[comp/disk] Preview without writing (--reconcile-quotas is report-only by default)')
@click.option('--skip-errors', is_flag=True,
              help='[comp/disk] Skip rows that fail entity resolution')
@click.option('--chunk-size', type=int, default=500, show_default=True,
              help='[comp/disk] Rows per database transaction')
@click.option('--include-deleted-accounts', is_flag=True,
              help='[comp/disk] Allow posting to accounts marked deleted (for backfill)')
@verbose_option('Show per-row warnings and details')
# --- HPC (--comp) ----------------------------------------------------------
@click.option('--machine', '-m', type=click.Choice(['derecho', 'casper']), default=None,
              help='[comp] HPC machine (required)')
@click.option('--create-queues', is_flag=True,
              help='[comp] Auto-create unknown queues in SAM')
@click.option('--start', type=str, default=None,
              help='[comp] Start date (YYYY-MM-DD, inclusive; default: 2024-01-01)')
@click.option('--end', type=str, default=None,
              help='[comp] End date (YYYY-MM-DD, inclusive; default: yesterday)')
@click.option('--today', 'today_flag', is_flag=True,
              help='[comp] Use today as the date')
@click.option('--last', type=str, default=None, metavar='N[d|h|w|m|y]',
              help='[comp] Last N days including today; also Nh, Nw, Nm, Ny (e.g. --last 3d)')
# --date is shared between --comp and --disk (different semantics — see below).
@click.option('-d', '--date', 'date_str', type=str, default=None,
              help='[comp] Specific date to import.  '
                   '[disk] Optional safety check: file snapshot must equal this date.')
# --- Disk (--disk) ---------------------------------------------------------
@click.option('--user-usage', 'user_usage_path',
              type=click.Path(exists=True, dir_okay=False),
              default=None, metavar='PATH',
              help='[disk] Per-user-per-project disk usage file (required; e.g. acct.glade.YYYY-MM-DD)')
@click.option('--quotas', 'quotas_path',
              type=click.Path(exists=True, dir_okay=False),
              default=None, metavar='PATH',
              help='[disk] GPFS cs_usage.json (required with --reconcile-quota-gap)')
@click.option('--reporting-interval', 'reporting_interval', type=int, default=7, show_default=True,
              help='[disk] Snapshot interval in days (used in TiB-year math)')
@click.option('--unidentified-label', 'unidentified_label', type=str, default='<unidentified>',
              show_default=True,
              help='[disk] Audit label for synthetic gap rows '
                   '(written to act_username only; never added to users table)')
@click.option('--reconcile-quota-gap', 'reconcile_quota_gap', is_flag=True,
              help='[disk] Attribute (FILESET total − Σuser_rows) to project lead '
                   'with --unidentified-label (requires --quotas)')
@click.option('--gap-tolerance-bytes', 'gap_tolerance_bytes', type=int, default=1024 ** 3, show_default=True,
              help='[disk] Minimum absolute gap in bytes before emitting a synthetic row (default 1 GiB)')
@click.option('--gap-tolerance-frac', 'gap_tolerance_frac', type=float, default=0.01, show_default=True,
              help='[disk] Minimum gap as a fraction of FILESET usage (default 1%)')
@click.option('--reconcile-directories', 'reconcile_directories', is_flag=True,
              help='[disk] Reopen, rename or create the project directory links the report '
                   'lists as unlinked (active allocations only; --dry-run previews)')
# --- Comp/Disk shared epoch override ---------------------------------------
@click.option('--epoch', 'epoch_str', type=str, default=None, metavar='YYYY-MM-DD',
              help='[comp/disk] Override the hard-coded charging epoch. '
                   'Default: COMP_CHARGING_EPOCH for --comp, '
                   'DISK_CHARGING_TIB_EPOCH for --disk.')
# --- Reconcile (--reconcile-quotas) ----------------------------------------
@click.option('--update-accounting-system', 'update_accounting_system', is_flag=True,
              help='[reconcile] Apply mismatched amount updates (default: report-only)')
@click.option('--deactivate-orphaned', 'deactivate_orphaned', is_flag=True,
              help='[reconcile] Deactivate orphaned allocations '
                   '(independent of --update-accounting-system)')
@click.option('--force', is_flag=True,
              help='[reconcile] Override the live-path safety gate when deactivating orphans '
                   'whose ProjectDirectory paths still exist on disk (requires --deactivate-orphaned)')
@click.option('--verify-paths', 'verify_paths', is_flag=True,
              help='[reconcile] Check fileset/ProjectDirectory paths on disk')
@click.option('--verify-host', 'verify_host', type=str, default=None, metavar='HOST',
              help='[reconcile] SSH host to use for --verify-paths (default: auto-detect)')
@click.option('--facility', 'facilities', multiple=True, metavar='FACILITY',
              help='[reconcile] Only projects in this facility (repeatable); narrows the '
                   'report and both write flags')
@click.option('--project', 'projcodes', multiple=True, metavar='PROJCODE',
              help='[reconcile] Only this project (repeatable); narrows the report and both '
                   'write flags')
@click.option('--source-key', 'source_key', default=None, metavar='KEY',
              help='[reconcile] Label the report with its quota source (the lane passes '
                   'glade-json, desc1-json, ...)')
@format_option
@pass_context
def accounting(ctx: Context, comp, disk, reconcile_quotas, resource,
               machine,
               user_usage_path, quotas_path, reporting_interval,
               unidentified_label, reconcile_quota_gap,
               gap_tolerance_bytes, gap_tolerance_frac, reconcile_directories,
               epoch_str,
               start, end, date_str, today_flag, last,
               dry_run, update_accounting_system, deactivate_orphaned,
               force, verify_paths, verify_host,
               facilities, projcodes, source_key,
               skip_errors, create_queues, chunk_size,
               include_deleted_accounts, verbose):
    """Post charge summaries into SAM, or reconcile allocations against quota truth.

    \b
    Three modes:
      1. Post HPC charge summaries  (--comp)
         Required: --machine and a date selection.
         Date Selection:
           --date YYYY-MM-DD   Single specific date
           --today             Today's date
           --last N[d]         Last N days including today (also 12h, 2w, 6m, 1y)
           --start / --end     Date range (defaults: 2024-01-01 to yesterday)

      2. Post disk charge summaries  (--disk)
         Required: --resource <name> and --user-usage <path>
         Optional: --quotas <path> --reconcile-quota-gap
                   --reconcile-directories (fix the directory links the report lists)
         The snapshot date is read from the user-usage file (rows or
         filename). --date YYYY-MM-DD is accepted as an optional
         safety check: if supplied, the file's snapshot date MUST
         match it exactly. --today / --last / --start / --end and
         --create-queues are HPC-only and rejected here.

      3. Reconcile storage quotas  (--reconcile-quotas PATH)
         Required: --resource <name>
         Report-only by default — full tables, no writes.  Each write
         flag is independent; combine them as needed:
           --update-accounting-system   Apply mismatched amount updates
           --deactivate-orphaned        Deactivate orphaned allocations
           --force                      Override the live-path safety gate
                                        (requires --deactivate-orphaned)
    """

    # --- Mode validation ----------------------------------------------------
    charge_mode = bool(comp or disk)
    reconcile_mode = reconcile_quotas is not None

    if not (charge_mode or reconcile_mode):
        usage_error(ctx, "Error: specify --comp, --disk or --reconcile-quotas")
    if reconcile_mode and charge_mode:
        usage_error(ctx, "Error: --reconcile-quotas is mutually exclusive with --comp/--disk")

    if (facilities or projcodes or source_key) and not reconcile_mode:
        usage_error(ctx, "Error: --facility/--project/--source-key require --reconcile-quotas")
    if (verify_paths or verify_host) and not reconcile_mode:
        usage_error(ctx, "Error: --verify-paths/--verify-host require --reconcile-quotas")
    if verify_host and not verify_paths:
        usage_error(ctx, "Error: --verify-host requires --verify-paths")

    # Reconcile-mode write flags. The two write flags are independent so
    # admins can act on either bucket alone (e.g. deactivate orphans
    # without touching mismatch updates, or vice versa). --force is
    # specifically the live-path safety override, so it only makes
    # sense alongside --deactivate-orphaned. Charge-posting modes
    # (--comp/--disk) ignore these flags.
    if (update_accounting_system or deactivate_orphaned) and not reconcile_mode:
        usage_error(ctx, "Error: --update-accounting-system / --deactivate-orphaned "
                         "require --reconcile-quotas")
    if force and reconcile_mode and not deactivate_orphaned:
        usage_error(ctx, "Error: --force requires --deactivate-orphaned (overrides the "
                         "live-path safety gate when deactivating orphans)")

    if reconcile_directories and not disk:
        usage_error(ctx, "Error: --reconcile-directories only applies to --disk")

    # --- --epoch parse + scope check --------------------------------------
    # --epoch only applies to --comp / --disk. Reject early elsewhere so
    # operators don't get a silent no-op under --reconcile-quotas.
    epoch_date = None
    if epoch_str:
        if not (comp or disk):
            usage_error(ctx, "Error: --epoch only applies to --comp or --disk")
        try:
            epoch_date = datetime.strptime(epoch_str, '%Y-%m-%d').date()
        except ValueError:
            usage_error(ctx, "Error: --epoch must be in YYYY-MM-DD format")

    if reconcile_mode:
        if not resource:
            usage_error(ctx, "Error: --reconcile-quotas requires --resource")
        command = AccountingAdminCommand(ctx)
        exit_code = command.execute(
            reconcile_quotas=reconcile_quotas,
            resource=resource,
            update_accounting_system=update_accounting_system,
            deactivate_orphaned=deactivate_orphaned,
            force=force,
            verify_paths=verify_paths,
            verify_host=verify_host,
            facilities=facilities,
            projcodes=projcodes,
            source_key=source_key,
        )
        sys.exit(exit_code)

    # --- Disk charge import (separate validation path) ---------------------
    if disk:
        if not resource:
            usage_error(ctx, "Error: --disk requires --resource")
        if machine:
            usage_error(ctx, "Error: --machine is HPC-only; do not pass it with --disk")
        if not user_usage_path:
            usage_error(ctx, "Error: --disk requires --user-usage <path>")
        if reconcile_quota_gap and not quotas_path:
            usage_error(ctx, "Error: --reconcile-quota-gap requires --quotas <path>")
        # Reject HPC-mode-only flags. The snapshot date comes from the
        # input file, not from a date range — there is no meaningful
        # interpretation of `--today` / `--last 7d` / `--start..--end`
        # for a single-snapshot disk import. `--date` is the only date
        # flag accepted (as a safety check: the file's snapshot date
        # must equal the supplied date, else we abort).
        rejected = []
        if today_flag: rejected.append('--today')
        if last:       rejected.append('--last')
        if start:      rejected.append('--start')
        if end:        rejected.append('--end')
        if rejected:
            usage_error(ctx, f"Error: {', '.join(rejected)} not valid with --disk; "
                             "the snapshot date is read from the user-usage file. "
                             "Use --date YYYY-MM-DD if you want to assert the "
                             "expected snapshot date as a safety check.")
        if create_queues:
            usage_error(ctx, "Error: --create-queues is HPC-only; do not pass it with --disk")

        # --date is optional: when supplied, the snapshot in the file
        # must match this date exactly (otherwise abort). When omitted,
        # whatever date the file reports is used.
        expected_date = None
        if date_str:
            try:
                expected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                usage_error(ctx, "Error: --date must be in YYYY-MM-DD format")

        command = AccountingAdminCommand(ctx)
        exit_code = command.execute(
            disk=True,
            resource=resource,
            user_usage_path=user_usage_path,
            quotas_path=quotas_path,
            reporting_interval=reporting_interval,
            unidentified_label=unidentified_label,
            reconcile_quota_gap=reconcile_quota_gap,
            gap_tolerance_bytes=gap_tolerance_bytes,
            gap_tolerance_frac=gap_tolerance_frac,
            reconcile_directories=reconcile_directories,
            start_date=expected_date,
            end_date=expected_date,
            dry_run=dry_run,
            skip_errors=skip_errors,
            chunk_size=chunk_size,
            include_deleted_accounts=include_deleted_accounts,
            epoch=epoch_date,
        )
        sys.exit(exit_code)

    # Charge-posting mode (--comp): machine + dates required
    if not machine:
        usage_error(ctx, "Error: --machine is required with --comp")

    validate_accounting_dates(date_str, start, end, today_flag, last)
    start_date, end_date = resolve_accounting_dates(date_str, start, end, today_flag, last)
    command = AccountingAdminCommand(ctx)
    exit_code = command.execute(
        comp=comp,
        machine=machine,
        start_date=start_date,
        end_date=end_date,
        dry_run=dry_run,
        skip_errors=skip_errors,
        create_queues=create_queues,
        chunk_size=chunk_size,
        include_deleted_accounts=include_deleted_accounts,
        epoch=epoch_date,
    )
    sys.exit(exit_code)


@cli.command()
@click.option('--refresh', is_flag=True,
              help='Invalidate the running webapp\'s caches')
@click.option('--category',
              type=click.Choice(['flask', 'chart', 'usage', 'read_model', 'scans',
                                 'jobs', 'awards', 'xras_api']),
              default=None,
              help='Scope the refresh to one cache category (default: all)')
@click.option('--base', 'base_url', type=str, default=None,
              help=f'Webapp base URL (default: $SAM_API_BASE or {_DEFAULT_API_BASE})')
@format_option
@pass_context
def cache(ctx: Context, refresh: bool, category, base_url):
    """Manage the running webapp's caches.

    \b
    Thin HTTP client for POST /api/v1/admin/cache/refresh — the caches live
    inside the webapp worker process (and shared Redis), not the DB, so this
    hits the live endpoint rather than clearing anything locally.

    Credentials (HTTP Basic Auth, same as the systems-integration client):
      SAM_API_USER   API-key username (required)
      SAM_API_PASS   API-key password (required)
      SAM_API_BASE   Base URL (optional; --base overrides)

    \b
    Examples:
      sam-admin cache --refresh
      sam-admin cache --refresh --category chart
    """
    if not refresh:
        usage_error(ctx, "Error: specify an action (currently only --refresh)")

    base = (base_url or os.getenv('SAM_API_BASE') or _DEFAULT_API_BASE).rstrip('/')
    user = os.getenv('SAM_API_USER')
    password = os.getenv('SAM_API_PASS')
    if not user or not password:
        usage_error(ctx, "Error: SAM_API_USER and SAM_API_PASS must be set (API-key credentials).")

    import requests

    url = f"{base}/api/v1/admin/cache/refresh"
    params = {'category': category} if category else {}
    try:
        resp = requests.post(url, auth=(user, password), params=params, timeout=60)
    except requests.RequestException as e:
        ctx.stderr_console.print(f"Error: could not reach {url}: {e}", style='bold red')
        sys.exit(EXIT_ERROR)

    if resp.status_code != 200:
        body = resp.text.strip()
        ctx.stderr_console.print(f"Error: cache refresh failed (HTTP {resp.status_code}): {body}", style='bold red')
        sys.exit(EXIT_ERROR)

    payload = resp.json()
    cleared = payload.get('cleared', {})

    if ctx.output_format == 'json':
        import json
        click.echo(json.dumps(payload, indent=2, sort_keys=False))
        sys.exit(EXIT_SUCCESS)

    from rich.table import Table
    table = Table(title=f"Cache refreshed via {base}", title_style="bold")
    table.add_column("Category", style="cyan")
    table.add_column("Entries cleared", justify="right", style="green")
    for cat, count in cleared.items():
        table.add_row(cat, str(count))
    print_table(ctx.console, table)
    sys.exit(EXIT_SUCCESS)


@cli.command()
@click.option('--show', 'action_id', type=int, default=None,
              help='[detail] Show one action by id')
@click.option('--payload', 'show_payload', is_flag=True,
              help='[detail] Include the raw payload (requires --show; contains PII)')
@click.option('--recheck', type=int, default=None,
              help='[check] Would this action succeed if posted now? Applies nothing')
@click.option('--summary', is_flag=True,
              help='[rollup] Counts by status and action type')
@click.option('--validate-mapping', is_flag=True,
              help='[check] Report SAM resources XRAS cannot name (pre-cutover gate)')
@click.option('--validate-opportunities', is_flag=True,
              help='[check] Report the opportunityId -> allocation-type map')
@click.option('--validate-vocabulary', is_flag=True,
              help='[check] Re-verify the hardcoded role-type/panel constants '
                   'against XRAS and the DB')
@click.option('--accounts', is_flag=True,
              help='[worklist] Accounts to create or reactivate before a handoff')
@click.option('--readiness', is_flag=True,
              help='[board] Would each swept request land if pushed now? (from the sweep snapshot)')
@click.option('--mnemonic-report', is_flag=True,
              help='[board] Orgs to link, ranked by the failing pushes each would unblock')
@click.option('--contract-report', is_flag=True,
              help='[board] Contracts to create, ranked by the failing pushes each would unblock')
@click.option('--identity-report', is_flag=True,
              help='[board] Placeholders to merge, ranked by the failing pushes each would unblock')
@click.option('--award-audit', is_flag=True,
              help='[check] XRAS awarded vs SAM allocated, per project and resource '
                   '(needs the API; --request narrows to one projcode)')
@click.option('--repost-wait', is_flag=True,
              help='[rollup] How long refused posts wait for the re-post that applies them')
@click.option('--since', type=click.DateTime(), default=None,
              help='[repost-wait] Window start (naive Mountain); overrides --last')
@click.option('--until', type=click.DateTime(), default=None,
              help='[repost-wait] Window end and the clock for ages (default now)')
@click.option('--episodes', is_flag=True,
              help='[repost-wait] Include every episode')
@click.option('--enrich', is_flag=True,
              help='[worklist] Add XRAS person detail (requires --accounts and the API)')
@click.option('--person', type=str, default=None,
              help='[detail] Look one username up in the XRAS directory')
@click.option('--family', type=str, default=None,
              help='[tree] A projcode\'s full request lifecycle (New + renewals/actions)')
@click.option('--status', multiple=True,
              type=click.Choice(XRAS_ACTION_STATUSES),
              help='[list/rollup] Filter by status (repeatable)')
@click.option('--type', 'action_type', multiple=True,
              help='[list/rollup] Filter by action type, e.g. New (repeatable)')
@click.option('--request', 'request_number', type=str, default=None,
              help='[list] Filter by XRAS request number / projcode')
@click.option('--last', type=str, default=None,
              help='[list/rollup/repost-wait] Time window, e.g. 7d, 24h, 2w '
                   '(default: all time; repost-wait 180d)')
@click.option('--limit', type=int, default=50, show_default=True,
              help='[list] Maximum rows to return')
@verbose_option()
@format_option
@pass_context
def xras(ctx: Context, action_id, show_payload, recheck, summary, validate_mapping,
         validate_opportunities, validate_vocabulary, accounts, readiness,
         mnemonic_report, contract_report, identity_report, award_audit, repost_wait,
         since, until, episodes, enrich,
         person, family, status, action_type, request_number, last, limit, verbose):
    """Inspect and re-check the XRAS action log.

    \b
    Reads xras_action_log — the audit trail written by POST /api/xras/v1/actions.
    Every post lands there before dispatch, so a request that fails is still
    recorded and still re-checkable.

    \b
    Modes:
      (default)    list recent actions
      --show ID    one action in full, with its re-check lineage
      --summary    counts by status, and by status x action type
      --recheck ID would this action succeed now? (applies nothing)
      --accounts   who must be created or reactivated before a handoff works
      --readiness  would each swept request land if XRAS pushed it now?
      --mnemonic-report  orgs to link, ranked by the pushes each would unblock
      --contract-report  contracts to create, ranked by the pushes each would unblock
      --identity-report  placeholders to merge, ranked by the pushes each would unblock
      --award-audit  what XRAS awarded vs what SAM allocated (amount, dates, missing)
      --repost-wait  how long refused posts wait for the re-post that applies them
      --person U   one username in the XRAS directory
      --family P   a projcode's whole allocation lifecycle as a request tree
      --validate-mapping  which resources XRAS and SAM can name each other's
      --validate-opportunities  which XRAS opportunities resolve to a SAM type
      --validate-vocabulary  the hardcoded role-type/panel constants vs live XRAS

    \b
    --recheck answers "would this succeed if XRAS posted it now?" It re-parses the
    stored payload and runs the handler's validation half against today's code and
    data, then records the verdict as a new linked row. It APPLIES NOTHING, in any
    configuration — the write path is never reached, rather than being suppressed by
    a flag. Use it after fixing data a post failed on, to learn whether asking XRAS
    to resend will land.

    \b
    --accounts is the account-creation worklist: unreconciled ARC placeholder
    identities are 55% of production handoff failures, and account creation is
    manual. Rows are usernames XRAS names that SAM cannot use — either absent
    (create) or inactive (reactivate). An EMPTY worklist exits 0; nobody being
    blocked is a successful report, not a miss. --enrich adds names, emails and
    the isReconciled closure signal, one XRAS round trip per username.

    \b
    --validate-mapping is two-sided when the XRAS API is configured: it also
    reports keys XRAS sends that SAM has no mapping row for, which is the
    failure that breaks an award. Unconfigured, it degrades to the local-only
    report and says so.

    \b
    --validate-opportunities is the same shape for xras_opportunity_allocation_type,
    and it exists because that map's failure mode is the only SILENT one in the
    integration: an unmapped opportunity falls back to the free-text ladder, which
    cannot name any facility-4 allocation type, so a Wyoming request resolves to a
    UNIV panel, the join SUCCEEDS, and the project gets a UNIV projcode. Nothing
    fails. For each unmapped opportunity it reports whether XRAS's own type/panel
    pair and the ladder AGREE -- the rule xras_sweep writes rows under.

    \b
    Examples:
      sam-admin xras --last 7d
      sam-admin xras --status failed --type Extension
      sam-admin xras --show 42 --payload
      sam-admin xras --summary --last 30d
      sam-admin xras --validate-mapping
      sam-admin xras --validate-opportunities
      sam-admin xras --validate-vocabulary
      sam-admin xras --accounts
      sam-admin xras --accounts --enrich --last 30d
      sam-admin xras --readiness
      sam-admin --format json xras --readiness | jq .requests
      sam-admin xras --mnemonic-report
      sam-admin --format json xras --mnemonic-report | jq .targets
      sam-admin xras --contract-report
      sam-admin xras --identity-report
      sam-admin xras --award-audit
      sam-admin --format json xras --award-audit --request UCUB0089 | jq .rows
      sam-admin xras --repost-wait --last 180d
      sam-admin --format json xras --repost-wait --since 2026-09-01 --episodes | jq .by_blocker
      sam-admin xras --person somebody-user-00042
      sam-admin xras --family UCUB0089
      sam-admin --format json xras --family UCUB0089 | jq .timeline
      sam-admin xras --recheck 42
      sam-admin --format json xras --summary | jq .by_status
    """

    if show_payload and action_id is None:
        usage_error(ctx, 'Error: --payload requires --show')

    if enrich and not accounts:
        usage_error(ctx, 'Error: --enrich requires --accounts')

    if (since or until or episodes) and not repost_wait:
        usage_error(ctx, 'Error: --since, --until and --episodes require --repost-wait')

    # Writes have no JSON contract: the envelope is for consumers reading state,
    # and a machine-readable success receipt for a side-effecting command invites
    # scripting a write loop that no one reviewed. Same rule as src/cli/README.md.
    if recheck is not None and ctx.output_format == 'json':
        sys.exit(refuse_json_write('xras_recheck', '--recheck'))

    sys.exit(XrasCommand(ctx).execute(
        action_id=action_id,
        show_payload=show_payload,
        recheck=recheck,
        summary=summary,
        validate_mapping=validate_mapping,
        validate_opportunities=validate_opportunities,
        validate_vocabulary=validate_vocabulary,
        accounts=accounts,
        readiness=readiness,
        mnemonic_report=mnemonic_report,
        contract_report=contract_report,
        identity_report=identity_report,
        award_audit=award_audit,
        repost_wait=repost_wait,
        since=since,
        until=until,
        episodes=episodes,
        enrich=enrich,
        person=person,
        family=family,
        status=status,
        action_type=action_type,
        request_number=request_number,
        last=last,
        limit=limit,
    ))


@cli.command()
@click.option('--list', 'list_tasks', is_flag=True,
              help='List registered tasks and their latest run (default)')
@click.option('--run-due', 'run_due', is_flag=True,
              help='Dispatch every task whose slot is open (the CronJob entry point)')
@click.option('--run', metavar='NAME',
              help='Run one task now, ignoring dueness')
@click.option('--history', is_flag=True, help='Show recent task runs')
@click.option('--task', metavar='NAME', help='[history] Limit to one task')
@click.option('--limit', type=int, default=20,
              help='[history] Maximum rows (default: 20)')
@click.option('--dry-run', is_flag=True,
              help='Report what would run; writes NO ledger rows and executes nothing')
@click.option('--force', is_flag=True,
              help='With --run: claim a manual occurrence key. A forced run does '
                   'NOT satisfy the scheduled slot — tonight\'s run still happens.')
@click.option('--occurrence', metavar='ISO8601',
              help='With --run --force: replay this slot instead of now, e.g. '
                   '2026-11-23T09:00 (naive UTC). A task computes everything '
                   'from its occurrence, so this asks "what would that run '
                   'have done?" without waiting for it.')
@verbose_option()
@format_option
@pass_context
def tasks(ctx: Context, list_tasks, run_due, run, history, task, limit,
          dry_run, force, occurrence, verbose):
    """Scheduled task dispatcher.

    The ledger lives in system_status, so these commands do not need SAM MySQL.
    """

    modes = [bool(list_tasks), bool(run_due), bool(run), bool(history)]
    if sum(modes) > 1:
        usage_error(ctx, 'Error: --list, --run-due, --run and --history are mutually exclusive')

    if dry_run and not (run_due or run):
        usage_error(ctx, 'Error: --dry-run requires --run-due or --run')

    if force and not run:
        usage_error(ctx, 'Error: --force requires --run')

    # --occurrence is honored only on the forced path, where the ledger key is
    # already `M`-prefixed and so cannot collide with — or satisfy — a real
    # scheduled slot. Accepting it without --force would let a replay claim a
    # scheduled occurrence and suppress the run that slot was for.
    if occurrence and not (run and force):
        usage_error(ctx, 'Error: --occurrence requires --run and --force')

    if (task or limit != 20) and not history:
        usage_error(ctx, 'Error: --task and --limit require --history')

    # NOTE: no `json_unsupported_for_writes` guard here, unlike `xras --recheck`
    # above, and that is deliberate — see src/cli/README.md § Exit Codes. The
    # guard exists to stop someone accidentally writing while scripting a
    # *report*; for --run-due the side effect IS the command, and JSON on stdout
    # is exactly what a log-scraped CronJob should emit.
    sys.exit(TasksCommand(ctx).execute(
        list_tasks=list_tasks,
        run_due=run_due,
        run=run,
        history=history,
        task=task,
        limit=limit,
        dry_run=dry_run,
        force=force,
        occurrence=occurrence,
    ))


@cli.command('last-seen')
@click.argument('username', required=False)
@click.option('--backfill', is_flag=True,
              help='Seed the pbs sources from SAM charge summaries (comp, dav, hpc); idempotent')
@click.option('--dry-run', is_flag=True, help='[backfill] Read and report; write nothing')
@format_option
@pass_context
def last_seen(ctx: Context, username, backfill, dry_run):
    """When a user was last seen, per source (the system_status ledger)."""
    if bool(username) == backfill:
        usage_error(ctx, 'Error: give a USERNAME or --backfill, not both')
    if dry_run and not backfill:
        usage_error(ctx, 'Error: --dry-run requires --backfill')
    sys.exit(LastSeenCommand(ctx).execute(username=username, backfill=backfill, dry_run=dry_run))


# The CLI's first verb group (Ben, 2026-10-16): a new multi-verb command nests its verbs
# instead of adding mode flags; the flat commands convert in docs/plans/CLI_VERBS.md.
@cli.group()
def directory():
    """The UCAR directory beside SAM (docs/plans/DIRECTORY_CLIENT_NEXT.md)."""


@directory.command('report')
@click.option('--kind', type=click.Choice(['person', 'organization', 'institution', 'group']),
              help='One kind instead of all four')
@click.option('--limit', type=int, default=0, metavar='N',
              help='Read at most N records per kind (a quick smoke; SAM rows the sample lacks are then not counted)')
@verbose_option()
@format_option
@pass_context
def directory_report(ctx: Context, kind, limit, verbose):
    """Compare every directory record with SAM: counts by kind and category, sample keys."""
    sys.exit(DirectoryReportCommand(ctx).execute(kind=kind, limit=limit))


@cli.group()
def storage():
    """Storage quota drift against SAM's disk allocations (docs/plans/STORAGE_QUOTA_DRIFT.md)."""


@storage.command('drift')
@click.option('--resource', type=click.Choice(sorted(TRUSTED_SOURCES)),
              help='One resource instead of every one')
@click.option('--facility', 'facilities', multiple=True, metavar='FACILITY',
              help='Only this facility (repeatable)')
@click.option('--state', 'states', multiple=True,
              type=click.Choice(STATES),
              help='Only this state (repeatable): ticket = amount changed within 90 days, '
                   'review = older, changed = SAM moved since the report, hidden = HSG '
                   'hid an expired fileset, hidden_active = hidden while an allocation is active')
@click.option('--report', 'report_path', type=click.Path(exists=True, dir_okay=False),
              help='Read one quota_reconcile report file instead of the status DB')
@verbose_option('List quotas past allocation end too')
@format_option
@pass_context
def storage_drift(ctx: Context, resource, facilities, states, report_path, verbose):
    """Every drift item from the latest quota report, re-checked against live SAM."""
    sys.exit(StorageDriftCommand(ctx).execute(resource=resource, facilities=facilities,
                                              states=states, report_path=report_path))


@cli.group()
def masks():
    """Unix group masks: an operator's add/remove over a mirrored group (docs/plans/UNIX_GROUP_MASK.md)."""


@masks.command('list')
@click.option('--all', 'everything', is_flag=True, help='Closed masks too (default: open only)')
@click.option('--kind', type=click.Choice(['adhoc', 'project']), help='One kind of group')
@click.option('--state', 'states', multiple=True,
              type=click.Choice(['pending', 'confirmed', 'expired', 'withdrawn']))
@click.option('--flag', 'flags', multiple=True,
              type=click.Choice(['ticket closed', 'no upid', 'no ticket']))
@click.option('-q', '--search', 'q', metavar='TEXT', help='Group or member substring')
@verbose_option()
@format_option
@pass_context
def masks_list(ctx: Context, everything, kind, states, flags, q, verbose):
    """Every mask, newest first, with its state, flags and NUSD ticket."""
    sys.exit(MasksCommand(ctx).list(open_only=not everything, kind=kind, states=states, flags=flags, q=q))


@masks.command('open')
@click.argument('target', metavar='GROUP|PROJCODE|GID')
@click.argument('usernames', nargs=-1, required=True, metavar='USERNAME...')
@click.option('--remove', is_flag=True, help='Remove the members instead of adding them')
@click.option('--until', metavar='DAYS|DATE',
              help='Expiry as 7d/2w or YYYY-MM-DD; a project grant defaults to 7 days (90 at most)')
@click.option('--note', metavar='TEXT', help='Why, and the ticket that asked for it')
@click.option('--allow-protected', is_flag=True,
              help='Touch a group that grants a SAMuel role (the webapp needs MANAGE_ROLES)')
@click.option('--dry-run', is_flag=True, help='Run every guard, write nothing')
@verbose_option()
@format_option
@pass_context
def masks_open(ctx: Context, target, usernames, remove, until, note, allow_protected, dry_run, verbose):
    """Open one batch of masks (one ticket for an adhoc group); JSON only with --dry-run."""
    sys.exit(MasksCommand(ctx).open(target=target, usernames=usernames,
                                    op='remove' if remove else 'add', until=until, note=note,
                                    allow_protected=allow_protected, dry_run=dry_run))


@masks.command('withdraw')
@click.argument('mask_id', type=int)
@click.option('--dry-run', is_flag=True, help='Show what would close, write nothing')
@verbose_option()
@format_option
@pass_context
def masks_withdraw(ctx: Context, mask_id, dry_run, verbose):
    """Withdraw an open mask (an adhoc one takes its entry rows back); JSON only with --dry-run."""
    sys.exit(MasksCommand(ctx).withdraw(mask_id=mask_id, dry_run=dry_run))


@cli.command()
@click.option('--seed', is_flag=True,
              help='Write the factory-default roles and grants into EMPTY samuel_role_* tables')
@click.option('--keys', is_flag=True,
              help='Every enabled API key with its active grant count; a key with none is denied everywhere')
@click.option('--effective', metavar='SUBJECT',
              help='Resolved permissions with provenance: user:NAME (or a bare username), '
                   'group:NAME, apikey:NAME')
@click.option('--diff', is_flag=True, help='Tables versus the factory defaults')
@click.option('--grant', metavar='SUBJECT',
              help='Add a grant to user:NAME / group:NAME / apikey:NAME (with --role or --permission)')
@click.option('--role', metavar='NAME', help='[grant] The role to hand out')
@click.option('--permission', metavar='VALUE', help='[grant] One permission, e.g. view_projects')
@click.option('--facility', metavar='NAME', help='[grant] Limit the grant to one facility')
@click.option('--note', metavar='TEXT', help='[grant] Why')
@click.option('--revoke', type=int, metavar='ID', help='Revoke a grant by id (a stamp, not a delete)')
@click.option('--include-revoked', 'include_revoked', is_flag=True,
              help='[list] Show revoked grants too')
@verbose_option()
@format_option
@pass_context
def rbac(ctx: Context, seed, keys, effective, diff, grant, role, permission,
         facility, note, revoke, include_revoked, verbose):
    """The role catalog (samuel_role_*): list, seed, check a subject, grant, revoke.

    Always reads the tables, whatever RBAC_SOURCE the webapp runs with.
    """
    modes = [bool(seed), bool(keys), bool(effective), bool(diff),
             bool(grant), revoke is not None]
    if sum(modes) > 1:
        usage_error(ctx, 'Error: --seed, --keys, --effective, --diff, --grant '
                         'and --revoke are mutually exclusive')
    if (role or permission or facility or note) and not grant:
        usage_error(ctx, 'Error: --role, --permission, --facility and --note require --grant')
    sys.exit(RbacCommand(ctx).execute(
        seed=seed, keys=keys, effective=effective, diff=diff,
        grant=grant, revoke=revoke, role=role, permission=permission,
        facility=facility, note=note, include_revoked=include_revoked,
    ))


if __name__ == '__main__':
    cli()
