"""Chat rules on Django models, ported line by line from backend/chat.py (same JSON for the frontend).
Messages are never sent to Aivana or any AI and never logged."""
import json

from django.db import transaction
from django.db.models import Max, Q

from accounts.models import User

from .models import Block, Chat, Member, Message, Report

MAX_TEXT = 2000
MAX_GROUP = 60


class ChatError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def iso(dt):
    return dt.isoformat(timespec='seconds')


def team_users(me):
    return list(User.objects.filter(team_id=me.team_id, is_active=True))


def names(me):
    return {u.id: (u.name or 'Team member', u.role) for u in User.objects.filter(team_id=me.team_id)}


def blocked_ids(user_id):
    return set(Block.objects.filter(user_id=user_id).values_list('blocked_id', flat=True))


def blocks_between(a, b):
    return Block.objects.filter(Q(user_id=a, blocked_id=b) | Q(user_id=b, blocked_id=a)).exists()


def _roster():
    from backend.core import DEMO
    return {p['id']: p for p in DEMO['players']}


def _detail(user, roster):
    if user.role == 'coach':
        return 'Coach'
    p = roster.get(user.player_id)
    return f"Player · #{p['number']} {p.get('position') or ''}".strip() if p else 'Player'


def people(me):
    """Everyone on my team I could chat with: coaches and players with accounts, then roster players who have no
    account yet (a coach can invite them with the existing invite codes; nobody can message them until they join)."""
    blocked, roster = blocked_ids(me.id), _roster()
    users = team_users(me)
    out = [{'id': u.id, 'name': u.name or 'Team member', 'role': u.role, 'detail': _detail(u, roster), 'blocked': u.id in blocked,
            'has_account': True} for u in users if u.id != me.id]
    linked = {u.player_id for u in users if u.player_id}
    pending = {}
    if me.role == 'coach':
        from accounts.models import Invite
        from django.utils import timezone
        for inv in Invite.objects.filter(team_id=me.team_id, player_id__isnull=False, revoked=False, used_by__isnull=True,
                                         expires_at__gt=timezone.now()).order_by('created_at'):
            pending[inv.player_id] = inv.code
    for pid, p in roster.items():
        if pid in linked or p.get('active') is False:
            continue
        out.append({'id': None, 'player_id': pid, 'name': p['name'], 'role': 'player', 'detail': f"Player · #{p['number']} {p.get('position') or ''}".strip(),
                    'blocked': False, 'has_account': False, 'can_invite': me.role == 'coach', 'invite_code': pending.get(pid)})
    order = {'coach': 0, 'player': 1}
    return sorted(out, key=lambda x: (not x['has_account'], order.get(x['role'], 2), x['name'].lower()))


def _team_ids(me, ids):
    """Only whole numbers of people on my team; anyone else is refused with 403 (never added quietly)."""
    wanted = {m for m in ids or [] if isinstance(m, int) and not isinstance(m, bool)}
    if len(wanted) != len([m for m in ids or []]):
        raise ChatError('Choose people from your team.')
    if not wanted <= {u.id for u in team_users(me)}:
        raise ChatError('You can only add people on your team.', 403)
    return wanted


def block(me, other_id, on=True):
    if other_id == me.id or other_id not in {u.id for u in team_users(me)}:
        raise ChatError('Choose someone on your team.', 404)
    if on:
        Block.objects.get_or_create(user_id=me.id, blocked_id=other_id)
    else:
        Block.objects.filter(user_id=me.id, blocked_id=other_id).delete()


def membership(chat_id, user_id):
    m = Member.objects.filter(chat_id=chat_id, user_id=user_id).select_related('chat').first()
    if m is None:
        raise ChatError('You are not in this chat.', 403)  # members only, coaches included
    return m


def is_member(chat_id, user_id):
    return Member.objects.filter(chat_id=chat_id, user_id=user_id).exists()


def member_ids(chat_id):
    return list(Member.objects.filter(chat_id=chat_id).values_list('user_id', flat=True))


def last_id():
    return Message.objects.aggregate(m=Max('id'))['m'] or 0


def open_direct(me, other_id):
    if not isinstance(other_id, int) or isinstance(other_id, bool) or other_id == me.id:
        raise ChatError('Choose someone on your team.')
    if other_id not in {u.id for u in team_users(me)}:
        raise ChatError('You can only chat with people on your team.', 403)
    if blocks_between(me.id, other_id):
        raise ChatError('You can\'t message this person.', 403)
    key = f'{min(me.id, other_id)}:{max(me.id, other_id)}'
    with transaction.atomic():
        chat = Chat.objects.filter(direct_key=key).first()
        if chat is None:
            chat = Chat.objects.create(kind='direct', direct_key=key, created_by=me)
            Member.objects.bulk_create([Member(chat=chat, user_id=me.id), Member(chat=chat, user_id=other_id)])
    return summary(me, chat.id)


def create_group(me, name, member_ids_):
    name = name.strip() if isinstance(name, str) else ''
    if not 1 <= len(name) <= 60:
        raise ChatError('Give the group a name (up to 60 characters).')
    members = _team_ids(me, member_ids_) - {me.id}
    if not members or len(members) + 1 > MAX_GROUP:
        raise ChatError(f'Choose 1 to {MAX_GROUP - 1} people from your team.')
    if any(blocks_between(me.id, m) for m in members):
        raise ChatError('You can\'t add someone you blocked or who blocked you.', 403)
    with transaction.atomic():
        chat = Chat.objects.create(kind='group', name=name, created_by=me)
        Member.objects.create(chat=chat, user_id=me.id, owner=True)
        Member.objects.bulk_create([Member(chat=chat, user_id=m) for m in sorted(members)])
    return summary(me, chat.id)


def add_members(me, chat_id, member_ids_):
    """Any member of a group can add people from the same team (not from another team, not someone blocked)."""
    mine = membership(chat_id, me.id)
    if mine.chat.kind != 'group':
        raise ChatError('Start a group to chat with more people.', 422)
    new = _team_ids(me, member_ids_) - set(member_ids(chat_id))
    if not new:
        raise ChatError('Choose people from your team who are not in this group yet.')
    if len(new) + len(member_ids(chat_id)) > MAX_GROUP:
        raise ChatError(f'A group can have up to {MAX_GROUP} people.')
    if any(blocks_between(me.id, m) for m in new):
        raise ChatError('You can\'t add someone you blocked or who blocked you.', 403)
    since = last_id()  # they see messages from now on, not the old history
    for m in sorted(new):
        Member.objects.get_or_create(chat_id=chat_id, user_id=m, defaults={'since_message': since, 'last_read': since})
    return summary(me, chat_id)


def rename(me, chat_id, name):
    name = name.strip() if isinstance(name, str) else ''
    if not 1 <= len(name) <= 60:
        raise ChatError('Give the group a name (up to 60 characters).')
    mine = membership(chat_id, me.id)
    if mine.chat.kind != 'group' or not mine.owner:
        raise ChatError('Only the group owner can rename it.', 403)
    mine.chat.name = name
    mine.chat.save(update_fields=['name'])
    return summary(me, chat_id)


def remove_member(me, chat_id, user_id):
    mine = membership(chat_id, me.id)
    leaving = user_id == me.id
    if mine.chat.kind != 'group':
        raise ChatError('You can\'t leave a 1-on-1 chat. Block the person instead.', 422)
    if not leaving and not (mine.owner or me.role == 'coach'):
        raise ChatError('Only the person who made the group or a coach can remove people.', 403)
    if not leaving and not Member.objects.filter(chat_id=chat_id, user_id=user_id).exists():
        raise ChatError('That person is not in this group.', 404)
    Member.objects.filter(chat_id=chat_id, user_id=user_id).delete()
    if leaving and mine.owner:  # hand the group to the longest-standing member
        nxt = Member.objects.filter(chat_id=chat_id).order_by('since_message', 'user_id').first()
        if nxt:
            nxt.owner = True
            nxt.save(update_fields=['owner'])


def _attachment(msg):
    return None if msg.deleted or not msg.attachment else json.loads(msg.attachment)


def summary(me, chat_id, name_map=None):
    name_map = name_map or names(me)
    mine = membership(chat_id, me.id)
    chat = mine.chat
    members = list(Member.objects.filter(chat_id=chat_id).order_by('-owner', 'user_id'))
    last = Message.objects.filter(chat_id=chat_id, id__gt=mine.since_message).order_by('-id').first()
    unread = Message.objects.filter(chat_id=chat_id, id__gt=max(mine.last_read, mine.since_message), deleted=False).exclude(user_id=me.id).count()
    ppl = [{'id': m.user_id, 'name': name_map.get(m.user_id, ('Former member', 'player'))[0], 'role': name_map.get(m.user_id, ('', 'player'))[1],
            'owner': m.owner} for m in members]
    other = next((p for p in ppl if p['id'] != me.id), None)
    title = chat.name if chat.kind == 'group' else (other['name'] if other else 'Chat')
    preview = None
    if last:
        att = _attachment(last)
        text = 'Message deleted' if last.deleted else (last.body or (f"Shared: {att['title']}" if att else ''))
        preview = {'text': text[:80], 'at': iso(last.created_at), 'mine': last.user_id == me.id}
    return {'id': chat_id, 'kind': chat.kind, 'title': title, 'members': ppl, 'owner': mine.owner, 'unread': unread, 'last': preview,
            'can_remove': chat.kind == 'group' and (mine.owner or me.role == 'coach'), 'can_add': chat.kind == 'group'}


def chats(me):
    name_map = names(me)
    out = [summary(me, c, name_map) for c in Member.objects.filter(user_id=me.id).values_list('chat_id', flat=True)]
    return sorted(out, key=lambda c: (c['last'] or {}).get('at') or '', reverse=True)


def messages(me, chat_id, after=0, limit=200):
    name_map, blocked = names(me), blocked_ids(me.id)
    mine = membership(chat_id, me.id)
    rows = list(Message.objects.filter(chat_id=chat_id, id__gt=max(int(after or 0), mine.since_message)).order_by('-id')[:limit])
    if rows and rows[0].id > mine.last_read:
        Member.objects.filter(id=mine.id).update(last_read=rows[0].id)
    out = []
    for r in reversed(rows):
        if r.user_id in blocked:
            continue
        out.append({'system': r.system, 'id': r.id, 'author': {'id': r.user_id, 'name': name_map.get(r.user_id, ('Former member', ''))[0]},
                    'mine': r.user_id == me.id, 'deleted': r.deleted, 'text': None if r.deleted else r.body, 'at': iso(r.created_at),
                    'attachment': _attachment(r)})
    return out


def send(me, chat_id, text, attachment=None):
    text = text.strip() if isinstance(text, str) else ''
    if len(text) > MAX_TEXT or (not text and not attachment):
        raise ChatError(f'Write a message of up to {MAX_TEXT} characters.')
    mine = membership(chat_id, me.id)
    if mine.chat.kind == 'direct':
        other = Member.objects.filter(chat_id=chat_id).exclude(user_id=me.id).first()
        if other and blocks_between(me.id, other.user_id):
            raise ChatError('You can\'t message this person.', 403)
    msg = Message.objects.create(chat_id=chat_id, user=me, body=text, attachment=json.dumps(attachment) if attachment else None)
    Member.objects.filter(id=mine.id).update(last_read=msg.id)
    return msg.id


def system_line(chat_id, user_id, text):
    return Message.objects.create(chat_id=chat_id, user_id=user_id, body=text, system=True).id


def delete(me, message_id):
    msg = Message.objects.filter(id=message_id).first()
    if msg is None:
        raise ChatError('Message not found.', 404)
    membership(msg.chat_id, me.id)
    if msg.user_id != me.id or msg.system:
        raise ChatError('You can only delete your own messages.', 403)
    Message.objects.filter(id=message_id).update(deleted=True, body='', attachment=None)  # the text is gone, not hidden
    return msg.chat_id


def report(me, message_id, reason=''):
    msg = Message.objects.filter(id=message_id).first()
    if msg is None:
        raise ChatError('Message not found.', 404)
    membership(msg.chat_id, me.id)
    Report.objects.create(message=msg, reporter=me, reason=(reason or '')[:300])


def reports(me):
    """Coaches see only messages someone chose to report."""
    name_map = names(me)
    return [{'id': r.id, 'reported_by': name_map.get(r.reporter_id, ('?',))[0], 'author': name_map.get(r.message.user_id, ('?',))[0],
             'text': 'Message deleted' if r.message.deleted else r.message.body, 'reason': r.reason, 'at': iso(r.created_at)}
            for r in Report.objects.filter(resolved=False, message__chat__members__user__team_id=me.team_id).select_related('message').distinct().order_by('-id')]


def seed_demo(emails=('coach.demo@bgsu.edu', 'jordan.demo@bgsu.edu', 'taylor.demo@bgsu.edu')):
    """Synthetic demo chats: "Wide Receivers" (coach, Jordan, Taylor) and coach <-> Jordan. Only when there are none."""
    if Chat.objects.exists():
        return 0
    from accounts.models import email_key
    found = {e: User.objects.filter(email_key=email_key(e)).first() for e in emails}
    coach, jordan, taylor = found.values()
    if not (coach and jordan and taylor):
        return 0
    group = create_group(coach, 'Wide Receivers', [jordan.id, taylor.id])
    send(coach, group['id'], 'Film at 3:30 today. Bring your notebooks.')
    send(jordan, group['id'], 'Got it, Coach. See you there.')
    send(taylor, group['id'], 'On my way after class.')
    direct = open_direct(coach, jordan.id)
    send(coach, direct['id'], 'Nice work on the slant timing yesterday. Keep it up.')
    return 2
