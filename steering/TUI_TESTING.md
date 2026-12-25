# Offline terminal review for the Skill Manager

Run in a disposable, unprivileged Linux test environment with a clean checkout, Python 3.10+, curses, UTF-8, terminfo and tmux (tested with 3.5a). Do not mount credentials, cluster configuration or live service sockets. Deny external networking. A PTY is not a security sandbox.

## Run the regression tests

From the repository root:

```sh
python3 -B -m unittest discover -s tests -p test_skill_terminal.py -v
```

Without tmux this module reports skips, **not** a successful terminal qualification. The tests use one private server per case, no user tmux configuration, an isolated Python child, a temporary working directory and an explicit environment. Use a short temporary path for Unix sockets. No running display or existing tmux session is needed.

`tests/tui_driver.py` sends keys to the real PTY and polls the rendered pane for expected text with a deadline. Use `addCleanup` before `start`, or `finally: ui.close()`. Do not pass an arbitrary program, operator input or live instance to this trusted fixture runner. A failed assertion includes the tail of the synthetic screen.

## Inspect a frame or drive the UI

```sh
python3 -IB tests/tui_preview.py plan --cols 120 --rows 35
python3 -IB tests/tui_preview.py files --cols 80 --rows 24 --color
python3 -IB tests/skill_fixture.py
```

Choose `list`, `menu`, `details`, `files`, `diff` or `plan`. A capture is one viewport, not a complete plan. The last command opens the interactive rehearsal in the current terminal. Use `/` to find `workspace-git`, Enter to finish search, Space then R to stage Reset, and S for the preview. Q discards; Y returns a simulated save request and exits without persisting it. Start again for a fresh inventory.

For paired review, exchange the plain captures or share the rendered terminal via a trusted screen-sharing channel. Where two terminals already share a dedicated test account on the same host, start a separate named tmux server and attach the second terminal read-only:

```sh
tmux -L skill-review -f /dev/null new-session -s demo python3 -IB "$PWD/tests/skill_fixture.py"
```

```sh
tmux -L skill-review attach-session -r -t demo
```

Choose an unused server name. Run only the fixture there. Never expose a socket or grant access to an operator account. Read-only attach prevents accidental input, not access by other processes of the same user. Quit the fixture to end the session. No shared server is started by the automated tests.

## Boundaries

The screen deliberately says LIVE / PLAN because it uses the real planning screen. `offline-demo` identifies the synthetic namespace. This is a test-only script, not a new installer command. It uses real catalog files, inventory classification, navigation, comparison and plan calculations. Installed files, activity, locks, revision label and gateway responses are synthetic. Stock inspection is unavailable. No plan is saved, no apply function runs and no lock is written.

The fixture includes an absent optional package, a changed file with a local addition, an eligible catalog update, a locked custom package and a divergent Stock entry. Tests check visible decisions, not cluster writes. Size checks cover the small-window guard and seven larger layouts; they do not prove every string fits or that colors are accessible. Review long text and contrast visually. See [MS7 acceptance](MS7_QA.md) for separate live requirements.
