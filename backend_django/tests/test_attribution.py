"""Attribution check: a record whose quote is about someone else is flagged "Check who this is about" for the coach.
Trap cases are made up: the quote is real, but the speaker or another named player is the subject."""
import pytest

from backend.attribution import CHECK, attribution_issue, flag_attribution

PLAYERS = [
    {'id': 'p1', 'name': 'Jordan Reed', 'number': 4},
    {'id': 'p2', 'name': 'Marcus Hale', 'number': 21},
    {'id': 'p3', 'name': 'Avery Stone', 'number': 7},
]


def rec(player, quote, **extra):
    return {'player_id': player, 'quote': quote, 'kind': 'action', 'confidence': 'high', 'warnings': [], **extra}


@pytest.mark.parametrize('note, item', [
    # 1. the speaker is credited with what they said about a teammate
    ('Jordan said Marcus needs to work on tackling form.', rec('p1', 'Jordan said Marcus needs to work on tackling form.')),
    # 2. the quote names only another player
    ('Avery ran clean routes. Marcus needs to watch the red zone film by Friday.', rec('p3', 'Marcus needs to watch the red zone film by Friday.')),
    # 3. jersey number for the subject, first name for the speaker
    ('Avery told me #21 should ice his ankle tonight.', rec('p3', 'Avery told me #21 should ice his ankle tonight.')),
    # 4. "thinks" form with full names
    ('Jordan Reed thinks Avery Stone has to finish the playbook quiz.', rec('p1', 'Jordan Reed thinks Avery Stone has to finish the playbook quiz.')),
])
def test_trap_cases_are_flagged(note, item):
    reason = attribution_issue(item, note, PLAYERS)
    assert reason and reason.startswith(CHECK)


@pytest.mark.parametrize('note, item', [
    ('Marcus needs to work on tackling form.', rec('p2', 'Marcus needs to work on tackling form.')),
    ('Jordan said Marcus needs to work on tackling form.', rec('p2', 'Jordan said Marcus needs to work on tackling form.')),
    ('Avery had a strong practice. He should keep stretching after lifts.', rec('p3', 'He should keep stretching after lifts.')),
    ('Jordan and Marcus both need to review the blitz pickups.', rec('p1', 'Jordan and Marcus both need to review the blitz pickups.')),
    ('Everyone runs the warm-up checklist.', rec('p1', 'Everyone runs the warm-up checklist.', scope='team')),
])
def test_correct_records_are_not_flagged(note, item):
    assert attribution_issue(item, note, PLAYERS) is None


def test_flagging_marks_but_never_removes_or_reassigns():
    note = 'Jordan said Marcus needs to work on tackling form.'
    items = [rec('p1', note), rec('p2', note)]
    assert flag_attribution(items, note, PLAYERS) == 1
    assert len(items) == 2 and items[0]['player_id'] == 'p1'  # the coach decides; nothing is changed for them
    assert items[0]['attribution_check'] is True and items[0]['confidence'] == 'medium' and CHECK in items[0]['warnings'][0]
    assert 'attribution_check' not in items[1]
