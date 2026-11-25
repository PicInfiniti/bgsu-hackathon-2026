"""Shared synthetic samples for the Django tests."""


def board_sample():
    return {'title': 'Third down plan', 'date': '2026-11-28', 'mode': 'plan', 'opponent': 'Imaginary scout team',
            'notes': 'Coach-authored assignments', 'field_view': 'full', 'show_los': True, 'snap': False, 'los': 600, 'ball': {'x': 600, 'y': 310},
            'markers': [{'id': 'our1', 'side': 'home', 'player_id': 'p01', 'label': '4', 'name': 'Avery', 'role': 'QB', 'assignment': 'Read coverage',
                         'x': 460, 'y': 310, 'angle': 0}],
            'drawings': [{'id': 'route', 'kind': 'route', 'color': '#ff7a32', 'width': 4, 'angle': 0, 'text': '', 'points': [[560, 120], [700, 120], [760, 200]]}]}
