"""Drift gates for the ticket-provider levers in the chart.

Production ships armed (API create, mail fallback); the CronJob never inherits
the webapp's write levers, and production's tasks env grants them to the
writers, xras_request_tickets and storage_quota_tickets; samuel-dev ships
mute, its writers on the dry-run provider. Flipping any of these is
a deliberate edit here as well as in the values file.
"""
import yaml

from _paths import REPO_ROOT

HELM = REPO_ROOT / 'helm'
WEBAPP_ONLY = ('JIRA_WRITE_ENABLED', 'TICKET_PROVIDER')
READ_KEYS = ('JIRA_ENABLED', 'JIRA_BASE_URL', 'JIRA_AUTH', 'JIRA_USER', 'JIRA_PROJECT_KEY',
             'JIRA_SERVICE_DESK_ID', 'JIRA_REQUEST_TYPE_ID')


def _values(name='values.yaml'):
    return yaml.safe_load((HELM / name).read_text())


def _code(path):
    return '\n'.join(line for line in (HELM / path).read_text().splitlines()
                     if not line.lstrip().startswith('#'))


class TestProduction:
    def test_the_levers_are_armed_on_purpose(self):
        env = _values()['webapp']['env']
        assert (env['TICKET_PROVIDER'], env['JIRA_ENABLED'], env['JIRA_WRITE_ENABLED']) == (
            'jira-servicedesk', '1', '1')

    def test_the_request_type_is_add_a_user_on_the_rc_desk(self):
        env = _values()['webapp']['env']
        assert (env['JIRA_BASE_URL'], env['JIRA_PROJECT_KEY'], env['JIRA_SERVICE_DESK_ID'],
                env['JIRA_REQUEST_TYPE_ID']) == ('https://ithelp.ucar.edu', 'RC', '3', '20')

    def test_the_group_mask_kind_files_as_general_help(self):
        """Webapp-only: the mask's ticket is filed from the form (UNIX_GROUP_MASK.md section 5)."""
        env = _values()['webapp']['env']
        assert (env['JIRA_HPC_GROUP_REQUEST_TYPE_ID'],
                env['JIRA_HPC_GROUP_LABELS']) == ('31', 'sam-hpc-group')

    def test_the_token_comes_from_openbao(self):
        creds = _values()['webapp']['jiraCredentials']
        assert creds == {'enabled': True, 'useExternalSecret': True,
                         'secretStoreRefName': 'csg-ro',
                         'secretPath': 'csg/sam-jira-token', 'tokenKey': 'token'}

    def test_the_selector_names_a_registered_provider(self):
        from sam.integration.tickets.registry import MAIL_NAMES, PROVIDERS
        name = _values()['webapp']['env']['TICKET_PROVIDER']
        assert name in PROVIDERS or name in MAIL_NAMES


class TestTaskKinds:
    def test_the_kinds_set_in_tasks_env_are_the_task_kinds(self):
        """The Configuration card hides ``TASK_KINDS``: the webapp pod never sees their settings."""
        from sam.integration.tickets.base import KINDS, TASK_KINDS

        def named(env):
            return {k for k in KINDS if any(key.startswith(f'JIRA_{k.upper()}_') for key in env)}

        values = _values()
        assert named(values['tasks']['env']) == set(TASK_KINDS)
        assert not named(values['webapp']['env']) & set(TASK_KINDS)


class TestTheCronJobWritesThroughOneTaskOnly:
    def test_production_tasks_env_grants_the_one_writer(self):
        """Armed with a floor, so the first run opens no backlog (XRAS_PHASE_C_AND_TICKETS.md § 4)."""
        tasks_env = _values()['tasks']['env']
        assert (tasks_env['TICKET_PROVIDER'], tasks_env['JIRA_WRITE_ENABLED'],
                tasks_env['XRAS_REQUEST_TICKETS_ENABLED']) == ('jira-servicedesk', '1', '1')
        from datetime import date
        assert date.fromisoformat(tasks_env['SAM_TASKS_XRAS_TICKETS_SINCE'])

    def test_no_other_task_reaches_a_ticket_writer(self):
        """The grant is safe only while these two file, each behind its own lever."""
        tasks = REPO_ROOT / 'src' / 'scheduling' / 'tasks'
        writers = sorted(p.name for p in tasks.glob('*.py')
                         if 'provider_from_environment' in p.read_text())
        assert writers == ['storage_quota_tickets.py', 'xras_request_tickets.py']

    def test_storage_quota_tickets_files_as_general_help_in_production(self):
        """Prod's tasks.env already arms Jira writes; the lever alone returns it to shadow."""
        env = _values()['tasks']['env']
        assert (env['STORAGE_QUOTA_TICKETS_ENABLED'], env['JIRA_STORAGE_QUOTA_REQUEST_TYPE_ID'],
                env['JIRA_STORAGE_QUOTA_LABELS'], env['JIRA_STORAGE_QUOTA_COMPONENTS']) == (
            '1', '31', 'sam-storage-quota', 'HSG')
        assert 'storage_quota_tickets' not in env['SAM_TASKS_DISABLED'].split(',')

    def test_storage_quota_tickets_stays_in_shadow_on_dev(self):
        env = _values('values-dev.yaml')['tasks']['env']
        assert env['STORAGE_QUOTA_TICKETS_ENABLED'] == '0'
        assert 'storage_quota_tickets' not in env['SAM_TASKS_DISABLED'].split(',')

    def test_the_ticket_task_files_on_the_allocations_type(self):
        """Smoked as RC-40559 (2026-10-15). The CronJob forwards no JIRA_<KIND>_* by
        name, so the kind's settings ride tasks.env, which it renders as-is."""
        tasks_env = _values()['tasks']['env']
        assert (tasks_env['JIRA_XRAS_REQUEST_REQUEST_TYPE_ID'],
                tasks_env['JIRA_XRAS_REQUEST_LABELS']) == ('18', 'sam-xras-request')

    def test_the_task_runs_in_production(self):
        disabled = _values()['tasks']['env']['SAM_TASKS_DISABLED'].split(',')
        assert 'xras_request_tickets' not in disabled

    def test_dev_tasks_file_through_dry_run_alone(self):
        tasks_env = _values('values-dev.yaml')['tasks']['env']
        assert tasks_env['TICKET_PROVIDER'] == 'dry-run'
        assert tasks_env['JIRA_WRITE_ENABLED'] == '0'
        assert 'xras_request_tickets' not in tasks_env['SAM_TASKS_DISABLED'].split(',')

    def test_dry_run_is_never_selected_in_production(self):
        values = _values()
        for env in (values['webapp']['env'], values['tasks']['env']):
            assert env.get('TICKET_PROVIDER', '') != 'dry-run'

    def test_the_manifest_never_names_a_write_key(self):
        body = _code('templates/cronjob-tasks.yaml')
        for key in WEBAPP_ONLY:
            assert key not in body, f'the task pod must never carry {key}'

    def test_the_manifest_carries_every_read_key_and_the_token(self):
        body = _code('templates/cronjob-tasks.yaml')
        for key in READ_KEYS + ('JIRA_TOKEN',):
            assert f'name: {key}' in body, key
        assert '-jira-credentials' in body


class TestDev:
    def test_dev_is_mute_and_holds_no_token(self):
        dev = _values('values-dev.yaml')['webapp']
        env = dev['env']
        assert (env['TICKET_PROVIDER'], env['JIRA_ENABLED'], env['JIRA_WRITE_ENABLED']) == (
            '', '0', '0')
        assert dev['jiraCredentials']['enabled'] is False
