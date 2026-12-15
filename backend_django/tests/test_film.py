"""The film room on Django models (ported from tests/test_film.py): links, clips and cut-ups, notes at a time (encrypted),
quick grades and summaries, playlists, drawings with conflict check, skill checks, film packs (token link, private notes
blocked, revoke), homework drafts, and coach-only access."""
import json
import os

import pytest
from django.conf import settings
from django.db import connection
from django.test import Client

pytestmark = pytest.mark.django_db(transaction=True)


def signed_in(who):
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json').status_code == 200
    return c


def send(c, method, url, body=None):
    return getattr(c, method)(url, json.dumps(body or {}), content_type='application/json')


def test_links_clips_notes_grades_playlists_and_summaries():
    c = signed_in('coach')
    assert send(c, 'post', '/api/films', {'title': 'x', 'source_type': 'link', 'url': 'http://youtu.be/dQw4w9WgXcQ', 'film_date': '2026-11-20', 'kind': 'game'}).status_code == 422
    film = send(c, 'post', '/api/films', {'title': 'Week 12 vs North', 'source_type': 'link', 'url': 'https://youtu.be/dQw4w9WgXcQ', 'film_date': '2026-11-20',
                                          'kind': 'game', 'player_ids': ['p01', 'p02']}).json()
    assert (film['link_kind'], film['embed_id'], film['playable'], film['player_ids']) == ('youtube', 'dQw4w9WgXcQ', True, ['p01', 'p02'])
    clip = send(c, 'post', f"/api/films/{film['id']}/clips", {'start_s': 10, 'end_s': 18, 'label': 'Slant', 'down': 3, 'distance': 'Long',
                                                              'play_type': 'Pass', 'tags': ['Route-Running'], 'player_ids': ['p01']}).json()
    assert (clip['distance'], clip['play_type'], clip['tags']) == ('long', 'pass', ['route-running'])
    assert send(c, 'post', f"/api/films/{film['id']}/clips", {'start_s': 10, 'end_s': 5}).status_code == 422
    assert [x['id'] for x in c.get('/api/clips', {'down': 3, 'play_type': 'PASS'}).json()] == [clip['id']]
    note = send(c, 'post', f"/api/films/{film['id']}/notes", {'t_seconds': 12, 'text': 'SECRET film note: eyes to the safety', 'tone': 'improve',
                                                              'player_ids': ['p01'], 'show_in_pack': True}).json()
    if os.environ.get('DATA_ENCRYPTION_KEY'):
        with connection.cursor() as cur:
            cur.execute('SELECT text FROM film_filmnote WHERE id = %s', [note['id']])
            assert 'SECRET' not in cur.fetchone()[0]
    assert c.get('/api/film-notes', {'player_id': 'p01'}).json()[0]['text'].startswith('SECRET film note')
    graded = send(c, 'put', f"/api/clips/{clip['id']}/grades/p01", {'result': 'won', 'technique': 1, 'effort': 1}).json()
    assert graded[0]['result'] == 'won'
    send(c, 'put', f"/api/clips/{clip['id']}/grades/p01", {'result': 'critical'})
    summary = c.get(f"/api/films/{film['id']}/grade-summary").json()
    assert summary['p01']['plays'] == 1
    assert not {'percent', 'label', 'won', 'critical'} & set(summary['p01'])   # play checks are never turned into a grade
    assert 'percent' not in str(c.get('/api/players/p01/film-summary').json())
    assert send(c, 'put', f"/api/clips/{clip['id']}/grades/p01", {'result': 'great'}).status_code == 422
    send(c, 'put', f"/api/films/{film['id']}/summary/p01", {'coaching_points': 'Eyes first', 'work_on': 'Release', 'summary': 'Good week'})
    assert c.get(f"/api/films/{film['id']}/grade-summary").json()['p01']['written']['work_on'] == 'Release'
    playlist = send(c, 'post', '/api/playlists', {'title': 'Third downs', 'kind': 'teach', 'clip_ids': [clip['id']]}).json()
    assert playlist['clip_ids'] == [clip['id']]
    assert send(c, 'post', '/api/playlists', {'title': 'x', 'clip_ids': [999999]}).status_code == 422
    draft = send(c, 'post', f"/api/film-notes/{note['id']}/homework", {'due_date': '2099-01-01'}).json()
    assert draft['meeting']['meeting_type'] == 'individual' and draft['items'][0]['film_note_id'] == note['id']
    recap = send(c, 'post', f"/api/films/{film['id']}/recap", {'mode': 'live'}).json()  # Private mode: code only
    assert recap['origin'] == 'demo' and recap['label'] == 'From your notes, not from the video'
    assert c.delete(f"/api/clips/{clip['id']}").status_code == 204
    assert c.get(f"/api/film-notes/{note['id']}") .status_code in (404, 405)
    assert c.get('/api/film-notes').json()[0]['clip_id'] is None  # the note keeps its time
    assert c.delete(f"/api/films/{film['id']}").status_code == 204
    assert c.get(f"/api/films/{film['id']}").status_code == 404


def test_drawings_skill_checks_and_packs():
    c = signed_in('coach')
    film = send(c, 'post', '/api/films', {'title': 'Practice', 'source_type': 'link', 'url': 'https://vimeo.com/123456789', 'film_date': '2026-11-20', 'kind': 'practice'}).json()
    drawing = send(c, 'post', '/api/diagrams', {'title': 'Slant', 'template': 'play', 'objects': [{'type': 'arrow', 'points': [[1, 1], [10, 10]]}],
                                                'player_ids': ['p01'], 'film_id': film['id']}).json()
    assert drawing['objects'][0]['type'] == 'arrow' and drawing['player_ids'] == ['p01']
    conflict = send(c, 'put', f"/api/diagrams/{drawing['id']}", {'title': 'Old tab', 'objects': [], 'base_updated_at': '2000-01-01T00:00:00'})
    assert conflict.status_code == 409
    assert send(c, 'post', '/api/diagrams', {'objects': [{'type': 'laser'}]}).status_code == 422
    send(c, 'post', '/api/players/p01/skill-checks', {'skill': 'Route precision', 'why': 'Rounded the break'})
    send(c, 'post', '/api/players/p01/skill-checks', {'skill': 'Route precision', 'why': 'Sharp cut', 'check_date': '2099-01-01'})
    checks = c.get('/api/players/p01/skill-checks').json()
    skill = checks['skills']['Route precision']
    assert skill['latest']['why'] == 'Sharp cut' and skill['count'] == 2 and [h['why'] for h in skill['history']] == ['Rounded the break', 'Sharp cut']
    assert 'scale' not in checks and all('score' not in r for r in checks['checks']) and 'label' not in skill   # observations, never numbers
    assert send(c, 'post', '/api/players/p01/skill-checks', {'skill': 'x', 'score': 3, 'why': 'y'}).status_code == 422   # numbers are refused
    from film.models import SkillCheck   # an old numbered check is kept in the data, just not shown
    SkillCheck.objects.create(player_id='p01', skill='Old', score=4, why='From before', check_date='2026-01-01', created_at='2026-01-01T00:00:00')
    assert c.get('/api/players/p01/skill-checks').json()['skills']['Old']['latest']['why'] == 'From before' and SkillCheck.objects.get(skill='Old').score == 4
    assert c.get('/api/position-skills/WR').json()[0] == 'Route precision'
    clip = send(c, 'post', f"/api/films/{film['id']}/clips", {'start_s': 1, 'end_s': 5, 'player_ids': ['p01']}).json()
    private = send(c, 'post', f"/api/films/{film['id']}/notes", {'t_seconds': 2, 'text': 'Ankle injury check', 'player_ids': ['p01'], 'show_in_pack': True}).json()
    public = send(c, 'post', f"/api/films/{film['id']}/notes", {'t_seconds': 3, 'text': 'Great release', 'tone': 'praise', 'player_ids': ['p01'], 'show_in_pack': True}).json()
    blocked = send(c, 'post', '/api/film-packs', {'title': 'Week 12', 'audience_kind': 'player', 'audience_ref': 'p01', 'note_ids': [private['id']]})
    assert blocked.status_code == 422  # health words never go in a pack
    pack = send(c, 'post', '/api/film-packs', {'title': 'Week 12', 'audience_kind': 'player', 'audience_ref': 'p01', 'clip_ids': [clip['id']],
                                               'note_ids': [public['id']], 'diagram_ids': [drawing['id']], 'questions': ['What did you see?'], 'include_scores': True}).json()
    assert pack['state'] == 'ready'
    anyone = Client()  # the link works without signing in (the token is the key)
    view = anyone.get(f"/api/pack/{pack['token']}").json()
    assert [n['text'] for n in view['notes']] == ['Great release'] and len(view['clips']) == 1
    assert 'film_grade' not in view   # even an old request for scores shows the player no grade
    assert anyone.post(f"/api/pack/{pack['token']}/watched").status_code == 200
    assert any(p['watched_at'] for p in c.get('/api/film-packs').json())
    send(c, 'post', f"/api/film-packs/{pack['id']}/revoke")
    assert anyone.get(f"/api/pack/{pack['token']}").status_code == 404


def test_coach_only_and_shared_stream():
    c = signed_in('coach')
    film = send(c, 'post', '/api/films', {'title': 'Upload', 'source_type': 'upload', 'film_date': '2026-11-20', 'kind': 'game'}).json()
    jordan = signed_in('jordan')
    for path in ('/api/films', f"/api/films/{film['id']}", '/api/clips', '/api/playlists', '/api/diagrams', '/api/film-packs', '/api/next-game'):
        assert jordan.get(path).status_code == 403, path
    assert jordan.get(f"/api/films/{film['id']}/stream").status_code == 403  # not shared
    send(c, 'put', f"/api/team/shares/film/{film['id']}", {'audience': ['p02']})
    assert jordan.get(f"/api/films/{film['id']}/stream").status_code == 404  # shared, but no video uploaded yet
    assert [f['title'] for f in jordan.get('/api/me/films').json()] == ['Upload']


def test_video_upload_is_streamed_and_played_back_with_ranges(tmp_path, settings):
    settings.FILM_DIR = str(tmp_path)
    c = signed_in('coach')
    film = send(c, 'post', '/api/films', {'title': 'Scrimmage', 'source_type': 'upload', 'film_date': '2026-11-20', 'kind': 'practice'}).json()
    video = b'\x00\x00\x00\x18ftypmp42' + bytes(range(256)) * 40
    up = c.post(f"/api/films/{film['id']}/upload", video, content_type='application/octet-stream', HTTP_X_FILENAME='scrimmage.mp4')
    assert up.status_code == 200 and up.json()['playable'] and up.json()['size_bytes'] == len(video)
    assert c.post(f"/api/films/{film['id']}/upload", b'not a video', content_type='application/octet-stream').status_code == 422
    part = c.get(f"/api/films/{film['id']}/stream", HTTP_RANGE='bytes=0-99')
    assert part.status_code == 206 and part['Content-Range'] == f'bytes 0-99/{len(video)}'
    assert b''.join(part.streaming_content) == video[:100]
    whole = c.get(f"/api/films/{film['id']}/stream")
    assert whole.status_code == 200 and b''.join(whole.streaming_content) == video
    whole.close()
