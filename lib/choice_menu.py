"""One fixed-choice picker; editing and final confirmation remain plain prompts."""
import os
import sys


def choose(label, choices, current):
    """Choices are (saved value, short input alias, display name)."""
    keys = [key for key, _, _ in choices]
    if current not in keys:
        raise ValueError(f'Invalid {label.lower()} default.')
    idx = keys.index(current)
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb'):
        try:
            import curses
        except ImportError:
            pass
        else:
            def pick(window):
                pos = idx
                while True:
                    height, width = window.getmaxyx()
                    if height < len(choices) + 4 or width < 40:
                        return None
                    window.erase()
                    window.addnstr(0, 0, label, width - 1)
                    for i, (_, _, name) in enumerate(choices):
                        window.addnstr(i + 1, 0, f'{i + 1}. {name}', width - 1,
                                       curses.A_REVERSE if i == pos else curses.A_NORMAL)
                    window.addnstr(len(choices) + 2, 0, 'Up/Down or number; Enter selects; q cancels.', width - 1)
                    window.refresh()
                    key = window.getch()
                    if key in (curses.KEY_UP, ord('k')):
                        pos = (pos - 1) % len(choices)
                    elif key in (curses.KEY_DOWN, ord('j')):
                        pos = (pos + 1) % len(choices)
                    elif ord('1') <= key < ord('1') + len(choices):
                        pos = key - ord('1')
                    elif key in (10, 13, curses.KEY_ENTER):
                        return keys[pos]
                    elif key in (27, ord('q')):
                        raise ValueError('Selection cancelled; configuration unchanged.')
            try:
                value = curses.wrapper(pick)
            except curses.error:
                value = None
            if value is not None:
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
        if answer in ('q', 'quit'):
            raise ValueError('Selection cancelled; configuration unchanged.')
        print('Choose a listed number or name, or q to cancel.')
