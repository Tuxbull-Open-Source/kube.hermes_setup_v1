"""Persona-specific action labels; geometry and focus belong to both managers."""
import textwrap

from tui_layout import action_columns, action_widths, fit


ACTIONS = {
    'v': ('Inspection', 'Details', '', 'Inspect memory, skills and capabilities offline.'),
    'd': ('Inspection', 'Live diff', '', 'Read the configured agent and compare with this snapshot.'),
    'o': ('Inspection', 'File diff', '', 'Select a second snapshot. Compare both offline.'),
    'i': ('Transfer', 'Import preview', 'review', 'Review the destination and selected changes before applying.'),
    'c': ('Storage', 'Copy', 'ready', 'Copy to the other store. Keep the original and never overwrite.'),
    'x': ('Storage', 'Delete', 'locked', 'Delete only this file. Confirm its store and filename.'),
    'b': ('', 'Back', '', 'Return to the list without making changes.'),
}


def action_rows(identity, opts, focus, width, height):
    _, left_width, info_width = action_widths(width)
    left = []
    previous = None
    for i, (key, label) in enumerate(opts):
        section, short, tone, explanation = ACTIONS[key]
        if section and section != previous:
            left.append((section, 'title'))
        previous = section
        if i == focus:
            right = [fit(identity, info_width), '', label + ':']
            right.extend(textwrap.wrap(explanation, info_width))
            choice = key.upper() + ' ' + label if key in ('c', 'x') else 'Enter Select'
        name = label if key == 'c' and left_width >= 30 else short
        marker = '>' if i == focus else ' '
        left.append((f'{marker} {key.upper()} {name}', 'cursor' if i == focus else tone))
    return action_columns(left, right, width, height, choice + '   Esc/B/Q Back   Up/Down or J/K')
