"""The re-post wait: refused XRAS posts linked to the post that applied them."""
from datetime import datetime, timedelta

import pytest

from factories import (make_account_request, make_contract, make_external_ticket,
                       make_mnemonic_code, make_notification_log, make_user,
                       make_xras_action, make_xras_remediation_event, next_int, next_seq)
from sam.integration.xras import XrasRequestOverride
from sam.queries import xras_repost_wait as rw
from sam.queries.xras_request_tickets import ENTITY_TYPE, LEDGER_KIND
from sam.xras import errors

# Far from any committed audit row another test may leave behind.
T0 = datetime(2031, 3, 2, 9, 0)
SINCE, UNTIL = T0 - timedelta(days=1), T0 + timedelta(days=30)


def h(hours):
    return T0 + timedelta(hours=hours)


def rid():
    return 7_000_000 + next_int('repost_rid')


def post(session, when, status, *, request_id, action_id, action_type='New',
         errors_=None, projcode=None, **kw):
    row = make_xras_action(
        session, status=status, action_type=action_type,
        http_status=422 if status in ('failed', 'duplicate') else 200,
        request_number=next_seq('NCAR'), errors=errors_, received_time=when,
        projcode_result=projcode, action_id=action_id, **kw)
    row.request_id = request_id
    session.flush()
    return row


def episodes(session):
    return rw.repost_wait_episodes(session, since=SINCE, until=UNTIL)


def one(session, request_id):
    found = [e for e in episodes(session) if e.request_id == request_id]
    assert len(found) == 1, found
    return found[0]


def test_placeholder_merge_splits_the_wait_into_both_phases(session):
    r, placeholder = rid(), next_seq('jane-user-')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.pi_not_in_database(placeholder)])
    make_xras_remediation_event(session, status='verified', username=placeholder,
                                target_username='jane', when=h(5))
    ticket = make_external_ticket(session, entity_type=ENTITY_TYPE, entity_id=r,
                                  origin='created', when=h(0.5))
    make_notification_log(session, kind=LEDGER_KIND, channel='ticket',
                          entity_type=ENTITY_TYPE, entity_id=r,
                          dedup_key=f'xras_ticket:{r}:merged:{placeholder}', when=h(5.25))
    post(session, h(29), 'processed', request_id=r, action_id=r, projcode='UXYZ0001')

    e = one(session, r)
    assert (e.refusals, e.linked_by, e.projcode) == (1, 'action_id', 'UXYZ0001')
    assert e.blockers[0].kind == 'placeholder' and e.blockers[0].source == 'merge_person'
    assert e.cleared_at == h(5)
    ph = e.phases(UNTIL)
    assert (ph['a'], ph['b'], ph['c']) == (timedelta(hours=5), timedelta(hours=24),
                                           timedelta(hours=29))
    assert (e.ticket_key, e.ticket_opened, e.repost_asked) == (ticket.ticket_key, h(0.5), h(5.25))


def test_account_request_merge_also_clears_a_placeholder(session):
    r, placeholder = rid(), next_seq('ann-user-')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.username_missing(placeholder)])
    request = make_account_request(session, purpose='submission', xras_username=placeholder)
    request.merged_at = h(3)
    session.flush()
    post(session, h(4), 'processed', request_id=r, action_id=r)
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(3), 'account_request.merged_at')


def test_several_refusals_then_a_new_action_id_links_by_request(session):
    r, grant = rid(), next_seq('AGS-')
    core = f'{900000 + next_int("repost_core")}'
    lines = [errors.cannot_find_contract(grant, core)]
    for n, hour in enumerate((0, 2, 6)):
        post(session, h(hour), 'failed', request_id=r, action_id=r * 10 + n,
             action_type='Renewal', errors_=lines)
    contract = make_contract(session, contract_number=grant)
    contract.creation_time = h(7)
    session.flush()
    post(session, h(10), 'processed', request_id=r, action_id=r * 10 + 9,
         action_type='Renewal')

    e = one(session, r)
    assert (e.refusals, e.last_refused, e.linked_by) == (3, h(6), 'request_id')
    assert (e.blockers[0].kind, e.blockers[0].source) == ('contract', 'contract.creation_time')
    assert e.phases(UNTIL)['b'] == timedelta(hours=3)


def test_still_waiting_without_a_clearing_signal_reports_its_age(session):
    r = rid()
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.mnemonic_internal_failed('jdoe', 'CISL')])
    e = one(session, r)
    assert e.applied_at is None and e.cleared_at is None
    assert e.phases(UNTIL)['age'] == UNTIL - h(0)


def test_cleared_but_not_reposted_is_counted_apart(session):
    r, name = rid(), next_seq('rpw')
    post(session, h(0), 'failed', request_id=r, action_id=r, action_type='Supplement',
         errors_=[errors.username_missing(name)])
    make_user(session, username=name, creation_time=h(1))
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(1), 'users.creation_time')

    report = rw.repost_wait_report(session, since=SINCE, until=UNTIL)
    assert report['waiting']['cleared_not_reposted'] >= 1
    assert report['by_action_type']['Supplement']['waiting'] >= 1


def test_a_signal_outside_the_episode_does_not_clear_it(session):
    r, name = rid(), next_seq('rpw')
    make_user(session, username=name, creation_time=h(-2))      # existed already
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.username_missing(name)])
    post(session, h(1), 'processed', request_id=r, action_id=r)
    e = one(session, r)
    assert e.cleared_at is None and e.phases(UNTIL)['c'] == timedelta(hours=1)


def test_a_refusal_after_the_apply_opens_a_second_episode(session):
    r = rid()
    lines = [errors.mnemonic_internal_failed('jdoe', 'CISL')]
    post(session, h(0), 'failed', request_id=r, action_id=r, errors_=lines)
    post(session, h(2), 'processed', request_id=r, action_id=r)
    post(session, h(5), 'failed', request_id=r, action_id=r + 1, errors_=lines)
    found = [e for e in episodes(session) if e.request_id == r]
    assert [(e.first_refused, e.applied_at) for e in found] == [(h(0), h(2)), (h(5), None)]


def test_an_episode_begun_before_the_window_is_not_cut_short(session):
    r = rid()
    lines = [errors.mnemonic_internal_failed('jdoe', 'CISL')]
    post(session, SINCE - timedelta(days=1), 'failed', request_id=r, action_id=r, errors_=lines)
    post(session, h(0), 'failed', request_id=r, action_id=r, errors_=lines)
    post(session, h(10), 'processed', request_id=r, action_id=r)
    assert [e for e in episodes(session) if e.request_id == r] == []
    found = [e for e in rw.repost_wait_episodes(session, since=SINCE - timedelta(days=2),
                                                until=UNTIL) if e.request_id == r]
    assert [(e.first_refused, e.refusals) for e in found] == [(SINCE - timedelta(days=1), 2)]


def test_rechecks_and_duplicates_are_not_refusals(session):
    r = rid()
    first = post(session, h(0), 'failed', request_id=r, action_id=r,
                 errors_=[errors.missing_title()])
    post(session, h(1), 'failed', request_id=r, action_id=r,
         source_action_id=first.xras_action_log_id, errors_=[errors.missing_title()])
    post(session, h(2), 'duplicate', request_id=r, action_id=r)
    e = one(session, r)
    assert e.refusals == 1 and e.kinds == ['other']


def test_report_groups_by_type_and_blocker(session):
    r1, r2 = rid(), rid()
    ph = next_seq('bob-user-')
    post(session, h(0), 'failed', request_id=r1, action_id=r1,
         errors_=[errors.pi_not_in_database(ph), errors.missing_title()])
    post(session, h(3), 'processed', request_id=r1, action_id=r1)
    post(session, h(0), 'failed', request_id=r2, action_id=r2, action_type='Renewal',
         errors_=[errors.pi_not_in_database(next_seq('cy-user-'))])

    report = rw.repost_wait_report(session, since=SINCE, until=UNTIL, include_episodes=True)
    assert report['by_blocker']['placeholder']['episodes'] >= 2
    assert report['by_blocker']['other']['applied'] >= 1
    assert report['by_action_type']['New']['c']['n'] >= 1
    assert report['waiting']['count'] >= 1
    assert {e['request_id'] for e in report['episodes']} >= {r1, r2}


@pytest.mark.parametrize('hours,expected', [
    ([], {'n': 0, 'median_h': None, 'p90_h': None, 'max_h': None}),
    ([1], {'n': 1, 'median_h': 1.0, 'p90_h': 1.0, 'max_h': 1.0}),
    ([4, 1, 3, 2], {'n': 4, 'median_h': 2.5, 'p90_h': 4.0, 'max_h': 4.0}),
    (list(range(1, 11)), {'n': 10, 'median_h': 5.5, 'p90_h': 9.0, 'max_h': 10.0}),
])
def test_wait_stats(hours, expected):
    assert rw.wait_stats(timedelta(hours=x) for x in hours) == expected


def test_person_lookup_ignores_case(session):
    # Capitals on both sides: the message's spelling and the stored one each fold.
    r, name = rid(), next_seq('rpwcase')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.pi_not_in_database(name.capitalize())])
    make_user(session, username=name.upper(), creation_time=h(2))
    assert one(session, r).cleared_at == h(2)


def test_a_role_level_line_clears_on_a_verified_roster_change(session):
    r = rid()
    post(session, h(0), 'failed', request_id=r, action_id=r, errors_=[errors.missing_pi_role()])
    make_xras_remediation_event(session, operation='add_role', status='attempted',
                                username='x', request_id=r, when=h(1))
    make_xras_remediation_event(session, operation='add_role', status='verified',
                                username='newpi', request_id=r, when=h(3))
    post(session, h(4), 'processed', request_id=r, action_id=r)
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(3), 'roster_change')


def test_a_named_person_clears_only_on_their_own_removal(session):
    r, name = rid(), next_seq('rpwgone')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.username_inactive(name)])
    make_xras_remediation_event(session, operation='add_role', status='verified',
                                username='someone', request_id=r, when=h(1))
    assert one(session, r).cleared_at is None
    make_xras_remediation_event(session, operation='remove_role', status='verified',
                                username=name, request_id=r, when=h(2))
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(2), 'remove_role')


def _override(session, r, number, kind, when, code=None):
    row = XrasRequestOverride.set(session, request_number=number, kind=kind, created_by='op',
                                  request_id=r, mnemonic_code_id=code)
    row.creation_time = when
    session.flush()


def test_a_mnemonic_override_clears_a_mnemonic_line(session):
    r = rid()
    refusal = post(session, h(0), 'failed', request_id=r, action_id=r,
                   errors_=[errors.mnemonic_internal_failed('jdoe', 'Some Org')])
    _override(session, None, refusal.request_number, 'mnemonic', h(6),
              code=make_mnemonic_code(session).mnemonic_code_id)
    post(session, h(8), 'processed', request_id=r, action_id=r)
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(6), 'override.mnemonic')


def test_an_ignore_contract_override_clears_a_contract_line(session):
    r = rid()
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.cannot_find_contract(next_seq('XYZ-'), '1')])
    _override(session, r, next_seq('NCAR'), 'ignore_contract', h(1))
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(1), 'override.ignore_contract')


def test_a_new_code_for_the_named_institution_clears_it(session):
    r, inst = rid(), next_seq('Repost Wait University ')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.mnemonic_external_failed('jdoe', inst, 'Boulder')])
    make_mnemonic_code(session, description=f'{inst} Other').creation_time = h(1)
    make_mnemonic_code(session, description=f'{inst}, Boulder').creation_time = h(2)
    session.flush()
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(2), 'mnemonic_code.creation_time')


def test_a_new_code_for_the_lab_clears_by_the_soft_key(session):
    r, lab = rid(), next_seq('Repost Wait Laboratory ')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.mnemonic_internal_failed('jdoe', 'A Section', lab)])
    code = make_mnemonic_code(session, description=lab.replace('Laboratory', 'Lab'))
    code.creation_time = h(5)
    session.flush()
    assert one(session, r).cleared_at == h(5)


def test_by_blocker_times_a_blocker_its_episode_hides(session):
    r, name = rid(), next_seq('rpwhid')
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.pi_not_in_database(name)])
    make_user(session, username=name, creation_time=h(2))
    post(session, h(3), 'failed', request_id=r, action_id=r,
         errors_=[errors.mnemonic_internal_failed(name, 'Nowhere Org')])
    post(session, h(9), 'processed', request_id=r, action_id=r)
    assert one(session, r).cleared_at is None

    person = rw.repost_wait_report(session, since=SINCE, until=UNTIL)['by_blocker']['person']
    assert person['blockers_cleared'] >= 1 and person['blocker_a']['n'] >= 1
    assert person['sources'].get('users.creation_time', 0) >= 1
    assert person['blockers'] >= person['blockers_cleared']


def _contract_statements(session):
    from sqlalchemy import event
    seen = []
    engine = session.get_bind()

    def spy(conn, cursor, statement, *a):
        if 'FROM contract ' in statement or 'FROM contract\n' in statement:
            seen.append(statement)
    event.listen(engine, 'before_cursor_execute', spy)
    try:
        rw.repost_wait_episodes(session, since=SINCE, until=UNTIL)
    finally:
        event.remove(engine, 'before_cursor_execute', spy)
    return seen


def _refuse_grant(session, grant, core='1'):
    r = rid()
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.cannot_find_contract(grant, core)])
    return r


def test_contract_lookups_do_not_grow_with_distinct_grants(session):
    for _ in range(8):
        _refuse_grant(session, next_seq('NOPE-'), f'{700000 + next_int("repost_core")}')
    assert len(_contract_statements(session)) == 3


def test_a_batched_exact_or_spaced_number_still_clears(session):
    exact, spaced = next_seq('EXA-'), next_seq('SPC-')
    r1, r2 = _refuse_grant(session, exact), _refuse_grant(session, spaced)
    make_contract(session, contract_number=exact).creation_time = h(5)
    make_contract(session, contract_number=spaced[:3] + ' ' + spaced[3:]).creation_time = h(6)
    session.flush()
    got = {e.request_id: e.cleared_at for e in episodes(session)}
    assert (got[r1], got[r2]) == (h(5), h(6))


def test_a_contract_added_under_another_prefix_clears_the_grant(session):
    """Ingest accepts it by core number (``resolve_contract``), so the wait must too."""
    core = f'{800000 + next_int("repost_core")}'
    r = _refuse_grant(session, next_seq('GONE-'), core)
    make_contract(session, contract_number='plr-' + core).creation_time = h(4)
    session.flush()
    assert one(session, r).cleared_at == h(4)


def test_two_contracts_with_one_core_clear_nothing(session):
    core = f'{800000 + next_int("repost_core")}'
    r = _refuse_grant(session, next_seq('GONE-'), core)
    for prefix in ('PLR-', 'AGS-'):
        make_contract(session, contract_number=prefix + core).creation_time = h(4)
    session.flush()
    assert one(session, r).cleared_at is None


@pytest.mark.parametrize('spellings', [
    ('{p}-77', '{p}- 77'),
    ('{p}-77', '{P}-77'),
])
def test_subjects_that_fold_to_one_number_all_clear(session, spellings):
    prefix = next_seq('FOLD').replace('-', '')
    a, b = (s.format(p=prefix, P=prefix.lower()) for s in spellings)
    r1, r2 = _refuse_grant(session, a), _refuse_grant(session, b)
    make_contract(session, contract_number=f'{prefix} -77').creation_time = h(5)
    session.flush()
    got = {e.request_id: e.cleared_at for e in episodes(session)}
    assert (got[r1], got[r2]) == (h(5), h(5))


def _status_event(session, user, change, when):
    from sam.core.users import UserStatusEvent
    row = UserStatusEvent.record(session, user, change, source='cli', when=when)
    assert row is not None
    return row


def _inactive_line(session, name):
    r = rid()
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.username_missing(name)])
    return r


def test_a_reactivation_inside_the_episode_clears_a_person_line(session, status_events_on):
    name = next_seq('rpwev')
    user = make_user(session, username=name)
    r = _inactive_line(session, name)
    _status_event(session, user, 'reactivated', h(2))
    e = one(session, r)
    assert (e.cleared_at, e.blockers[0].source) == (h(2), 'user_status_event')


def test_an_unlock_also_clears_and_the_username_folds_case(session, status_events_on):
    name = next_seq('rpwev')
    user = make_user(session, username=name)
    r = rid()
    post(session, h(0), 'failed', request_id=r, action_id=r,
         errors_=[errors.username_missing(name.upper())])
    _status_event(session, user, 'unlocked', h(3))
    assert one(session, r).cleared_at == h(3)


def test_a_reactivation_outside_the_episode_does_not(session, status_events_on):
    name = next_seq('rpwev')
    user = make_user(session, username=name)
    r = _inactive_line(session, name)
    _status_event(session, user, 'reactivated', h(-5))
    assert one(session, r).cleared_at is None


def test_another_users_reactivation_does_not(session, status_events_on):
    name = next_seq('rpwev')
    make_user(session, username=name)
    other = make_user(session, username=next_seq('rpwev'))
    r = _inactive_line(session, name)
    _status_event(session, other, 'reactivated', h(2))
    assert one(session, r).cleared_at is None


def test_deactivation_canceled_does_not_clear(session, status_events_on):
    name = next_seq('rpwev')
    user = make_user(session, username=name)
    r = _inactive_line(session, name)
    _status_event(session, user, 'deactivation_canceled', h(2))
    assert one(session, r).cleared_at is None


def _statements_on(session, table):
    from sqlalchemy import event
    seen = []
    engine = session.get_bind()

    def spy(conn, cursor, statement, *a):
        if table in statement:
            seen.append(statement)
    event.listen(engine, 'before_cursor_execute', spy)
    try:
        rw.repost_wait_episodes(session, since=SINCE, until=UNTIL)
    finally:
        event.remove(engine, 'before_cursor_execute', spy)
    return seen


def test_person_sources_stay_one_query_each(session, status_events_on):
    for _ in range(6):
        name = next_seq('rpwev')
        make_user(session, username=name)
        _inactive_line(session, name)
    assert len(_statements_on(session, 'FROM user_status_event')) == 1


def test_with_the_setting_off_the_table_is_not_queried(session, monkeypatch):
    from sam.core.users import UserStatusEvent
    monkeypatch.delenv('USER_STATUS_EVENTS_ENABLED', raising=False)
    name = next_seq('rpwev')
    user = make_user(session, username=name)
    r = _inactive_line(session, name)
    session.add(UserStatusEvent(user_id=user.user_id, username=name, change='reactivated',
                                source='cli', event_time=h(2)))
    session.flush()
    assert _statements_on(session, 'user_status_event') == []
    assert one(session, r).cleared_at is None
