"""Capture a real terminal frame of the offline rehearsal, without a display."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tui_driver import Terminal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', choices=('list', 'menu', 'details', 'files', 'diff', 'plan'))
    parser.add_argument('--cols', type=int, default=120)
    parser.add_argument('--rows', type=int, default=35)
    parser.add_argument('--color', action='store_true', help='include ANSI colors')
    args = parser.parse_args()
    if not (62 <= args.cols <= 300 and 20 <= args.rows <= 100):
        parser.error('use 62–300 columns and 20–100 rows')
    ui = Terminal(Path(__file__).with_name('skill_fixture.py'))
    try:
        ui.start(args.cols, args.rows)
        ui.wait('TBO SKILL MANAGER', footer='Q Quit')
        if args.page != 'list':
            ui.keys('/', 'workspace-git', 'Enter')
            ui.wait('1/1', 'tbo-workspace-git')
            if args.page in ('menu', 'plan'):
                ui.keys('Space')
                ui.wait('V Details', 'Enter Select')
                if args.page == 'plan':
                    ui.keys('r', 's')
                    ui.wait('PLAN PREVIEW', 'Delete:1')
            else:
                ui.keys('Enter')
                ui.wait('Skill: tbo-workspace-git')
                if args.page in ('files', 'diff'):
                    ui.keys('f')
                    ui.wait('Differences only', 'handover.md')
                    if args.page == 'diff':
                        ui.keys('Enter')
                        ui.wait('For preview handovers')
        sys.stdout.write(ui.capture(colors=args.color))
    finally:
        ui.close()


if __name__ == '__main__':
    main()
