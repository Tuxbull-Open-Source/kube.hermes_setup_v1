"""Use the shared screen picker when available, otherwise a numbered line prompt."""
import os
import sys


def choose(label, choices, current):
    """Choices are (saved value, short input alias, display name)."""
    keys = [key for key, _, _ in choices]
    if current not in keys:
        raise ValueError(f'Invalid {label.lower()} default.')
    idx = keys.index(current)
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb'):
        from setup_screen import session
        with session() as screen:
            if screen:
                value = screen.choose(label, choices, current)
                if value is None:
                    raise ValueError('Selection cancelled; configuration unchanged.')
                return value
    aliases = {}
    for i, (key, alias, name) in enumerate(choices, 1):
        print(f'  {i}. {name} ({alias})')
        aliases.update(dict.fromkeys((str(i), alias, key), key))
    while True:
        answer = input(f'{label} [{choices[idx][1]}]: ').strip().lower()
        if not answer:
            return current
        if answer in aliases:
            return aliases[answer]
        if answer in ('q', 'quit', '\x1b'):
            raise ValueError('Selection cancelled; configuration unchanged.')
        print('Choose a listed number or name, or q to cancel.')
