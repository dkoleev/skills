#!/usr/bin/env python3
"""Unit tests for deliver.py against a scripted fake hc runner; no real terminal is touched."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import deliver

TERMINAL = 't1b2'
POINTER = 'Read and follow C:/w/.implement-tasks/T41/prompt.md'


class FakeHC:
    """Injectable hc runner simulating one agent terminal.

    `status_sequence` overrides the polled status once per `get`; `send_results` queues
    (code, error-dict) results returned by `hc send` before falling back to success;
    `on_get` / `on_send` / `on_enter` hooks mutate the simulated terminal.
    """

    def __init__(self, status='idle', turn=0, screen='', state='live'):
        self.status = status
        self.turn = turn
        self.screen = screen
        self.state = state
        self.status_sequence = []
        self.send_results = []
        self.sends = []
        self.enters = 0
        self.log = []
        self.on_get = None
        self.on_send = None
        self.on_enter = None

    def __call__(self, argv):
        self.log.append(list(argv))
        assert argv[0] == 'hc', f'expected an hc command, got {argv}'
        command, args = argv[1], argv[2:]
        if command == 'get':
            if self.on_get:
                self.on_get()
            if self.status_sequence:
                self.status = self.status_sequence.pop(0)
            if self.state != 'live':
                body = {'error': {'kind': 'not_found', 'message': f'no terminal "{args[-1]}"'}}
                return 3, json.dumps(body), ''
            body = {'state': self.state, 'turn': self.turn}
            body['status'] = {'state': self.status} if self.status is not None else None
            return 0, json.dumps(body), ''
        if command == 'send':
            message = args[-1]
            self.sends.append(message)
            if self.on_send:
                self.on_send(message)
            if self.send_results:
                code, error = self.send_results.pop(0)
                return code, json.dumps({'error': error}), ''
            return 0, '{}', ''
        if command == 'read':
            return 0, json.dumps({'complete': True, 'how': 'history', 'text': self.screen}), ''
        if command == 'keys':
            assert args[-1] == 'enter', f'expected a bare Enter, got {argv}'
            self.enters += 1
            if self.on_enter:
                self.on_enter()
            return 0, '{}', ''
        raise AssertionError(f'unexpected hc command: {argv}')


def mismatch():
    return 10, {'kind': 'status_mismatch', 'message': f'{TERMINAL} is working, not idle',
                'hint': 'nothing was typed'}


def run_delivery(fake, message=POINTER, **overrides):
    overrides.setdefault('interval', 0)
    overrides.setdefault('idle_polls', 50)
    return deliver.deliver(fake, TERMINAL, message, **overrides)


class DeliverTests(unittest.TestCase):

    def test_submitted_first_try(self):
        fake = FakeHC()
        fake.on_send = lambda message: setattr(fake, 'status', 'working')
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [POINTER])
        self.assertEqual(fake.enters, 0)
        send = next(argv for argv in fake.log if argv[1] == 'send')
        self.assertIn('--if', send)
        self.assertIn('idle', send)
        gets_before_send = sum(1 for argv in fake.log[:fake.log.index(send)] if argv[1] == 'get')
        self.assertGreaterEqual(gets_before_send, 2)

    def test_needs_enter_for_leftover_pointer(self):
        fake = FakeHC(screen=f'pi\n> {POINTER}')
        fake.on_enter = lambda: setattr(fake, 'status', 'working')
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [POINTER])  # never re-pasted
        self.assertEqual(fake.enters, 1)

    def test_needs_enter_for_pasted_content_block(self):
        fake = FakeHC(screen='pi\n[ Pasted Content 64 chars ]')
        fake.on_enter = lambda: setattr(fake, 'status', 'working')
        message = 'SHIP_PR task=TASK-41 token=x base=main'
        result = run_delivery(fake, message=message)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [message])
        self.assertEqual(fake.enters, 1)

    def test_done_delivered_without_if_guard(self):
        fake = FakeHC(status='done')
        fake.on_send = lambda message: setattr(fake, 'status', 'working')
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [POINTER])
        send = next(argv for argv in fake.log if argv[1] == 'send')
        self.assertNotIn('--if', send)  # --if accepts only idle/working; done sends plain
        self.assertEqual(fake.enters, 0)

    def test_done_verified_by_turn_increment(self):
        fake = FakeHC(status='done', turn=2)
        fake.on_send = lambda message: setattr(fake, 'turn', 3)  # fast agent: back to done
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [POINTER])
        send = next(argv for argv in fake.log if argv[1] == 'send')
        self.assertNotIn('--if', send)
        self.assertEqual(fake.enters, 0)

    def test_startup_status_mismatch_then_success(self):
        fake = FakeHC()
        fake.status_sequence = ['idle', 'idle', 'working', 'idle', 'idle']
        fake.on_send = lambda message: setattr(fake, 'status', 'working')
        fake.send_results = [mismatch()]
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [POINTER, POINTER])  # first attempt typed nothing
        for argv in fake.log:
            if argv[1] == 'send':
                self.assertIn('--if', argv)  # idle state keeps the mismatch-capable guard
        self.assertEqual(fake.enters, 0)

    def test_gives_up_after_send_retries(self):
        fake = FakeHC()
        fake.on_send = lambda message: setattr(fake, 'status', 'working')
        fake.on_get = lambda: fake.status == 'working' and setattr(fake, 'status', 'idle')
        fake.send_results = [mismatch() for _ in range(4)]  # send_retries=3 -> 4 attempts
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'busy')
        self.assertEqual(len(fake.sends), 4)
        self.assertEqual(fake.enters, 0)

    def test_gives_up_waiting_for_idle(self):
        fake = FakeHC(status='working')
        result = run_delivery(fake, idle_polls=5)
        self.assertEqual(result['outcome'], 'busy')
        self.assertEqual(fake.sends, [])

    def test_gives_up_unsent_after_enter_retries(self):
        fake = FakeHC(screen=f'pi\n> {POINTER}')
        result = run_delivery(fake)  # Enter presses never submit the leftover input
        self.assertEqual(result['outcome'], 'unsent')
        self.assertEqual(fake.sends, [POINTER])
        self.assertEqual(fake.enters, 2)

    def test_unverified_when_no_leftover_visible(self):
        fake = FakeHC(screen='pi\n$ ')
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'unverified')
        self.assertEqual(fake.sends, [POINTER])
        self.assertEqual(fake.enters, 0)

    def test_stable_idle_requires_consecutive_polls(self):
        fake = FakeHC()
        fake.status_sequence = ['idle', 'working', 'idle', 'idle']
        fake.on_send = lambda message: setattr(fake, 'status', 'working')
        result = run_delivery(fake)
        self.assertEqual(result['outcome'], 'submitted')
        send = next(argv for argv in fake.log if argv[1] == 'send')
        gets_before_send = sum(1 for argv in fake.log[:fake.log.index(send)] if argv[1] == 'get')
        self.assertEqual(gets_before_send, 4)  # the single 'working' poll resets the streak

    def test_blocked_terminal_fails_fast(self):
        result = run_delivery(FakeHC(status='blocked'))
        self.assertEqual(result['outcome'], 'blocked')

    def test_shell_without_agent_status(self):
        result = run_delivery(FakeHC(status=None))
        self.assertEqual(result['outcome'], 'error')

    def test_missing_terminal(self):
        result = run_delivery(FakeHC(state='dead'))
        self.assertEqual(result['outcome'], 'gone')


    def test_startup_poll_budget_is_platform_aware(self):
        self.assertGreaterEqual(deliver.STARTUP_POLLS, 31)
        expected = 91 if os.name == 'nt' else 31
        self.assertEqual(deliver.STARTUP_POLLS, expected)

    def test_extended_startup_budget_survives_missing_status_past_31_polls(self):
        fake = FakeHC(status=None)  # pwsh + codex still booting: no agent status yet
        polls = {'count': 0}

        def count_and_boot():
            polls['count'] += 1
            if polls['count'] > 40:  # ready only after the old 31-poll budget would expire
                fake.status = 'idle'

        fake.on_get = count_and_boot
        fake.on_send = lambda message: setattr(fake, 'turn', fake.turn + 1)
        result = run_delivery(fake, startup_polls=91)  # the Windows budget
        self.assertEqual(result['outcome'], 'submitted')
        self.assertGreater(polls['count'], 31)
        self.assertEqual(fake.sends, [POINTER])


class MainTests(unittest.TestCase):

    def setUp(self):
        self.fake = FakeHC()
        self.fake.on_send = lambda message: setattr(self.fake, 'status', 'working')

    def test_prompt_file_pointer_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'worker-prompt.md'
            source.write_text('# Worker prompt\n', encoding='utf-8')
            dest_dir = Path(tmp) / 'artifacts'
            code = deliver.main([TERMINAL, '--prompt-file', str(source),
                                 '--dest-dir', str(dest_dir), '--interval', '0'], run=self.fake)
            self.assertEqual(code, 0)
            copied = dest_dir / 'prompt.md'
            self.assertEqual(copied.read_text(encoding='utf-8'), '# Worker prompt\n')
            self.assertEqual(self.fake.sends, [f'Read and follow {copied.as_posix()}'])

    def test_message_delivery(self):
        message = 'SHIP_PR task=TASK-41 token=x base=main'
        code = deliver.main([TERMINAL, '--message', message, '--interval', '0'], run=self.fake)
        self.assertEqual(code, 0)
        self.assertEqual(self.fake.sends, [message])

    def test_peer_cli_recovers_a_collapsed_paste_after_the_busy_turn(self):
        fake = FakeHC(status='working', turn=3)
        fake.status_sequence = ['working', 'working', 'done']

        def paste(message):
            fake.screen = '› [Pasted Content 64 chars]'

        def submit():
            fake.status, fake.turn, fake.screen = 'working', 4, ''

        fake.on_send, fake.on_enter = paste, submit
        code = deliver.main([TERMINAL, '--peer', '--message', 'round fixed', '--interval', '0'], run=fake)
        self.assertEqual(code, 0)
        self.assertEqual(fake.sends, ['round fixed'])
        self.assertEqual(fake.enters, 1)

    def test_peer_does_not_resubmit_a_consumed_agy_message(self):
        message = 'round fixed'
        fake = FakeHC(status='working', turn=3)

        def send_to_agy(_):
            fake.status, fake.turn = 'done', 5
            fake.screen = f'> {message}\n\nReviewed the fix.\n\n  > \n  ctrl+c to exit'

        fake.on_send = send_to_agy
        result = deliver.send_peer(fake, TERMINAL, message, interval=0, verify_polls=1)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [message])
        self.assertEqual(fake.enters, 0)

    def test_peer_submits_a_draft_in_the_agy_composer(self):
        message = 'round fixed'
        fake = FakeHC(status='working', turn=3)

        def leave_draft(_):
            fake.status, fake.turn = 'done', 4
            fake.screen = f'> Previous request\n\nDone.\n\n  > {message}\n  ctrl+c to exit'

        fake.on_send = leave_draft
        fake.on_enter = lambda: setattr(fake, 'status', 'working')
        result = deliver.send_peer(fake, TERMINAL, message, interval=0, verify_polls=1)
        self.assertEqual(result['outcome'], 'submitted')
        self.assertEqual(fake.sends, [message])
        self.assertEqual(fake.enters, 1)

    def test_peer_cli_times_out_without_touching_the_busy_composer(self):
        fake = FakeHC(status='working', turn=3, screen='› round fixed')
        code = deliver.main([TERMINAL, '--peer', '--message', 'round fixed',
                             '--idle-polls', '2', '--interval', '0'], run=fake)
        self.assertEqual(code, 1)
        self.assertEqual(fake.sends, ['round fixed'])
        self.assertEqual(fake.enters, 0)
        self.assertFalse(any(argv[1] == 'read' for argv in fake.log))

    def test_nonzero_exit_when_delivery_fails(self):
        fake = FakeHC(screen='pi')
        code = deliver.main([TERMINAL, '--message', 'ping', '--interval', '0'], run=fake)
        self.assertEqual(code, 1)
        self.assertEqual(fake.sends, ['ping'])

    def test_mode_arguments_are_exclusive(self):
        with self.assertRaises(SystemExit):
            deliver.main([TERMINAL, '--message', 'x', '--prompt-file', 'y', '--dest-dir', 'z'])
        with self.assertRaises(SystemExit):
            deliver.main([TERMINAL, '--prompt-file', 'y'])

    def test_prompt_file_must_exist(self):
        with self.assertRaises(SystemExit):
            deliver.main([TERMINAL, '--prompt-file', 'nope.md', '--dest-dir', 'z'],
                         run=self.fake)


if __name__ == '__main__':
    unittest.main()
