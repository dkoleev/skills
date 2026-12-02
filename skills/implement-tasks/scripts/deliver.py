#!/usr/bin/env python3
"""Deliver and verify prompts and peer messages sent to an hc agent terminal."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

import run_state

POINTER_TEMPLATE = 'Read and follow {path}'
PASTED_MARKER = 'pasted content'  # Codex / Claude Code collapse marker for an unsent paste
LEFTOVER_LINES = 12               # screen tail scanned for unsent input
MATCH_CHARS = 48                  # message head/tail matched against the screen tail
READY_STATES = ('idle', 'done')   # hc reports 'done' after a finished turn; both accept input
# Slow Windows harnesses (pwsh shim + codex boot) can exceed a 31-poll budget before
# accepting the initial prompt, so POSIX keeps 31 while Windows gets a larger allowance.
STARTUP_POLLS = 91 if os.name == 'nt' else 31  # initial probe plus (N-1) one-second intervals
BUSY_POLLS = 300
COMPOSER_PROMPT = re.compile(r'^\s*[›❯>](?:\s|$)')


class DeliveryFailure(Exception):
    """Delivery could not proceed; `kind` names the failing condition."""

    def __init__(self, message, kind):
        super().__init__(message)
        self.kind = kind


def hc_command(argv):
    """Default injectable runner: execute `argv` (which starts with 'hc'); return
    (returncode, stdout, stderr)."""
    completed = subprocess.run(argv, capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
    return completed.returncode, completed.stdout, completed.stderr


def log(text):
    print(text, file=sys.stderr, flush=True)


def call(run, argv, what):
    """Run one hc command and return its parsed JSON output; raise DeliveryFailure on error."""
    code, out, err = run(['hc', *argv])
    data = None
    for text in (out, err):
        try:
            parsed = json.loads(text)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            data = parsed
            break
    if code != 0 or (data is not None and 'error' in data):
        error = (data or {}).get('error') or {}
        detail = error.get('message') or (out or err).strip()[:200] or f'hc exited with {code}'
        raise DeliveryFailure(f'{what}: {detail}', error.get('kind') or 'error')
    return data or {}


def agent_state(run, terminal):
    """Return (live, status_state, turn) for the terminal's agent."""
    data = call(run, ['get', '--json', terminal], f'hc get {terminal}')
    status = data.get('status') or {}
    return data.get('state') == 'live', status.get('state'), data.get('turn') or 0


def wait_stable_ready(run, terminal, *, stable_polls, idle_polls, startup_polls, interval):
    """Poll hc get until status.state is a ready state (idle, or done) on stable_polls
    consecutive polls; return (state, turn) from the last poll."""
    streak = 0
    remaining_startup = startup_polls
    while idle_polls > 0:
        live, state, turn = agent_state(run, terminal)
        if not live:
            raise DeliveryFailure(f'{terminal} is not live', 'gone')
        if state is None:
            remaining_startup -= 1
            if remaining_startup <= 0:
                hint = (f' after {startup_polls} startup polls' if startup_polls > 1 else '')
                raise DeliveryFailure(f'{terminal} reports no agent status{hint} (plain shell?)', 'error')
            time.sleep(interval)
            continue
        startup_polls = remaining_startup = 1  # missing status after detection is a delivery error
        idle_polls -= 1
        if state in READY_STATES:
            streak += 1
            if streak >= stable_polls:
                return state, turn
        elif state == 'blocked':
            raise DeliveryFailure(f'{terminal} is blocked; confirm its dialog and re-run', 'blocked')
        elif state == 'error':
            raise DeliveryFailure(f'{terminal} status is error', 'error')
        else:  # working or a transient startup flip: restart the ready streak
            streak = 0
        time.sleep(interval)
    raise DeliveryFailure(
        f'{terminal} never showed {stable_polls} consecutive ready-state polls', 'busy')


def send_once(run, terminal, message, state):
    """Paste and submit the message. The --if idle guard types nothing unless idle; after a
    finished turn hc reports 'done', which --if rejects (idle/working only), so send plain."""
    guard = ['--if', 'idle'] if state == 'idle' else []
    call(run, ['send', *guard, '--json', terminal, message], f'hc send {terminal}')


def read_screen(run, terminal, lines):
    """Return the terminal's screen (plus `lines` of history) as text."""
    data = call(run, ['read', '--json', '--lines', str(lines), terminal], f'hc read {terminal}')
    return data.get('text') or ''


def press_enter(run, terminal):
    call(run, ['keys', terminal, 'enter'], f'hc keys {terminal} enter')


def verify_submitted(run, terminal, baseline_turn, *, polls, interval):
    """True once status.state turns working or the turn counter increments past baseline."""
    for _ in range(polls):
        live, state, turn = agent_state(run, terminal)
        if not live:
            raise DeliveryFailure(f'{terminal} is not live', 'gone')
        if state == 'working' or turn > baseline_turn:
            return True
        time.sleep(interval)
    return False


def unsent_input(screen, message):
    """True when the screen tail shows the message (or a paste block) waiting in the input box."""
    tail = ' '.join(' '.join(screen.splitlines()[-LEFTOVER_LINES:]).split()).casefold()
    if PASTED_MARKER in tail:
        return True
    collapsed = ' '.join(message.split()).casefold()
    head, end = collapsed[:MATCH_CHARS], collapsed[-MATCH_CHARS:]
    return bool(head) and (head in tail or end in tail)


def peer_input(screen, message):
    # Transcript entries can use the same prompt as the composer at the bottom.
    lines = screen.splitlines()
    for index in range(len(lines) - 1, -1, -1):
        if COMPOSER_PROMPT.match(lines[index]):
            lines = lines[index:]
            break
    return unsent_input('\n'.join(lines), message)


def check_after_busy_turn(run, terminal, message, baseline_turn, *, polls, interval, read_lines):
    """Return (turn, leftover, consumed) once the original turn has ended."""
    finished_turn = baseline_turn + 1
    for _ in range(polls):
        live, state, turn = agent_state(run, terminal)
        if not live:
            raise DeliveryFailure(f'{terminal} is not live', 'gone')
        if state not in (*READY_STATES, 'working'):
            raise DeliveryFailure(f'{terminal} cannot accept input (status: {state})', 'unverified')
        newer_turn = state == 'working' and turn >= finished_turn
        if state in READY_STATES or newer_turn:
            leftover = peer_input(read_screen(run, terminal, read_lines), message)
            if state in READY_STATES or not leftover:
                return max(turn, finished_turn), leftover, newer_turn or turn > finished_turn
        time.sleep(interval)
    raise DeliveryFailure(f'{terminal} stayed busy; submission unverified, inspect it with hc read', 'busy')


def send_peer(run, terminal, message, *, busy_polls=BUSY_POLLS, verify_polls=6,
              interval=1.0, read_lines=40):
    """Send once, then verify submission and recover a leftover draft with one Enter."""
    try:
        live, state, turn = agent_state(run, terminal)
        if not live:
            raise DeliveryFailure(f'{terminal} is not live', 'gone')
        receipt = call(run, ['send', '--json', terminal, message], f'hc send {terminal}')
        # A send can wait behind a draft. Prefer the snapshot at the time of the paste.
        if isinstance(receipt.get('status'), str):
            state = receipt['status']
        if isinstance(receipt.get('turn'), int):
            turn = receipt['turn']

        result = {'outcome': 'submitted', 'terminal': terminal, 'detail': message, 'was': state}
        if state == 'working':
            turn, leftover, consumed = check_after_busy_turn(
                run, terminal, message, turn, polls=busy_polls, interval=interval, read_lines=read_lines)
        else:
            if verify_submitted(run, terminal, turn, polls=verify_polls, interval=interval):
                return result
            leftover = peer_input(read_screen(run, terminal, read_lines), message)
            consumed = False

        if not leftover:
            if consumed:
                return result
            raise DeliveryFailure('submission unverified; inspect the pane with hc read', 'unverified')

        press_enter(run, terminal)
        if verify_submitted(run, terminal, turn, polls=verify_polls, interval=interval):
            return {**result, 'enter': True}
        raise DeliveryFailure('submission still unsent after one Enter press; inspect the pane with hc read',
                              'unsent')
    except DeliveryFailure as failure:
        kind = 'gone' if failure.kind == 'not_found' else failure.kind
        return {'outcome': kind, 'terminal': terminal, 'detail': str(failure)}


def deliver(run, terminal, message, *, stable_polls=2, idle_polls=300, startup_polls=1, send_retries=3,
            verify_polls=6, enter_retries=2, interval=1.0, read_lines=40):
    """Deliver one message to an agent terminal; return {'outcome', 'terminal', 'detail'}.

    Allows a newly launched terminal startup_polls to report agent status before waiting
    for a stable ready state (idle, or done after a finished turn). Sends once — with
    the --if idle guard when idle, plain when done — then verifies submission (status turns
    working or the turn counter increments). Unsent input is submitted with Enter, never by
    re-pasting the message. Every retry count is bounded.
    """
    try:
        for _ in range(send_retries + 1):
            state, turn = wait_stable_ready(run, terminal, stable_polls=stable_polls,
                                            idle_polls=idle_polls, startup_polls=startup_polls,
                                            interval=interval)
            try:
                send_once(run, terminal, message, state)
                break
            except DeliveryFailure as failure:
                if failure.kind != 'status_mismatch':
                    raise
                # Nothing was typed: the terminal flipped busy between the ready poll and the send.
                log(f'{terminal} flipped busy before typing; waiting for a ready state again')
        else:
            raise DeliveryFailure(
                f'{terminal} stayed busy through {send_retries} status_mismatch retries', 'busy')
        for _ in range(enter_retries):
            if verify_submitted(run, terminal, turn, polls=verify_polls, interval=interval):
                return {'outcome': 'submitted', 'terminal': terminal, 'detail': message}
            screen = read_screen(run, terminal, read_lines)
            if not unsent_input(screen, message):
                return {'outcome': 'unverified', 'terminal': terminal,
                        'detail': 'status stayed idle and no unsent input is visible; '
                                  f'inspect {terminal} with hc read'}
            log(f'{terminal} has unsent input; pressing Enter')
            press_enter(run, terminal)
        if verify_submitted(run, terminal, turn, polls=verify_polls, interval=interval):
            return {'outcome': 'submitted', 'terminal': terminal, 'detail': message}
        return {'outcome': 'unsent', 'terminal': terminal,
                'detail': f'input still unsent after {enter_retries} Enter presses; '
                          'submit it in the pane and re-check with hc read'}
    except DeliveryFailure as failure:
        kind = 'gone' if failure.kind == 'not_found' else failure.kind
        return {'outcome': kind, 'terminal': terminal, 'detail': str(failure)}


def main(argv=None, run=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('terminal', help='hc address of the target agent terminal (e.g. t1b2)')
    parser.add_argument('--prompt-file', metavar='PATH',
                        help='full prompt file to copy into --dest-dir and deliver as a short pointer')
    parser.add_argument('--dest-dir', metavar='DIR',
                        help='destination directory for the copied prompt (worktree .implement-tasks dir)')
    parser.add_argument('--name', metavar='FILE', default='prompt.md',
                        help='copied prompt file name (default: prompt.md)')
    parser.add_argument('--resume-run', type=Path, metavar='RUN_JSON',
                        help='advance a starting Worker or Reviewer after verified prompt delivery')
    parser.add_argument('--message', metavar='TEXT',
                        help='deliver this short message directly (SHIP_PR handoff, correction pointer)')
    parser.add_argument('--peer', action='store_true',
                        help='send --message once, then verify submission after a busy turn')
    parser.add_argument('--stable-polls', type=int, default=2,
                        help='consecutive ready-state (idle/done) polls required before sending (default: 2)')
    parser.add_argument('--idle-polls', type=int, default=300,
                        help='max polls for readiness (in peer mode, after a busy send; default: 300)')
    parser.add_argument('--send-retries', type=int, default=3,
                        help='status_mismatch retries before giving up (default: 3)')
    parser.add_argument('--verify-polls', type=int, default=6,
                        help='submission polls after the send and after each Enter (default: 6)')
    parser.add_argument('--enter-retries', type=int, default=2,
                        help='max Enter presses on unsent input (default: 2)')
    parser.add_argument('--interval', type=float, default=1.0,
                        help='seconds between polls (default: 1.0)')
    parser.add_argument('--read-lines', type=int, default=40,
                        help='history lines requested from hc read (default: 40)')
    args = parser.parse_args(argv)

    if bool(args.prompt_file) == bool(args.message):
        parser.error('pass exactly one of --prompt-file (with --dest-dir) or --message')
    if args.peer and not args.message:
        parser.error('--peer requires --message')
    if args.resume_run:
        if not args.prompt_file:
            parser.error('--resume-run requires --prompt-file')
        record = run_state.read(args.resume_run)
        update = run_state.initial_prompt_update(record, args.terminal)
        if update is None or record.get('task_id') != args.resume_run.parent.name:
            parser.error(f'{args.resume_run} has no startup phase for {args.terminal}')
    if args.prompt_file:
        if not args.dest_dir:
            parser.error('--prompt-file requires --dest-dir')
        source = Path(args.prompt_file)
        if not source.is_file():
            raise SystemExit(f'prompt file not found: {source}')
        dest = Path(args.dest_dir) / args.name
        if source.resolve() != dest.resolve():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        message = POINTER_TEMPLATE.format(path=dest.as_posix())
    else:
        message = args.message

    if args.peer:
        result = send_peer(run or hc_command, args.terminal, message, busy_polls=args.idle_polls,
                           verify_polls=args.verify_polls, interval=args.interval, read_lines=args.read_lines)
    else:
        result = deliver(run or hc_command, args.terminal, message, stable_polls=args.stable_polls,
                         idle_polls=args.idle_polls, send_retries=args.send_retries,
                         verify_polls=args.verify_polls, enter_retries=args.enter_retries,
                         interval=args.interval, read_lines=args.read_lines,
                         startup_polls=STARTUP_POLLS if args.resume_run else 1)
    if result['outcome'] == 'submitted' and args.resume_run:
        latest = run_state.read(args.resume_run)
        if run_state.initial_prompt_update(latest, args.terminal) == update:
            run_state.set_run(args.resume_run.parent.parent, record['task_id'], update)
    print(json.dumps(result, indent=2))
    return 0 if result['outcome'] == 'submitted' else 1


if __name__ == '__main__':
    sys.exit(main())
