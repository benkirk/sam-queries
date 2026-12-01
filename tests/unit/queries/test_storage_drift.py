"""`sam.queries.storage_drift`: the action, the report gate, the plan and the loader."""

import pytest

from sam.queries import storage_drift as sd


def _item(account_id, target, state='ticket', facility='UNIV', category='quota_mismatch',
          shape='single'):
    return sd.DriftItem(resource='R', category=category, projcode=f'P{account_id}',
                        state=state, facility=facility, account_id=account_id,
                        target_tib=target, shape=shape)


class TestTheAction:

    @pytest.mark.parametrize('category,shape,action', [
        ('allocation_without_quota', 'single', 'create'),
        ('quota_mismatch', 'single', 'adjust'),
        ('quota_mismatch', 'multi_fileset', 'adjust'),
        ('quota_mismatch', 'subtree', 'split'),
    ])
    def test_a_ticket_item_names_its_digest_section(self, category, shape, action):
        assert _item(1, 5.0, category=category, shape=shape).action == action

    @pytest.mark.parametrize('state', ['review', 'changed', 'in_grace', 'past_grace'])
    def test_no_other_state_is_an_action(self, state):
        assert _item(1, 5.0, state=state).action is None
