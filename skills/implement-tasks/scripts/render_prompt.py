#!/usr/bin/env python3
"""Render a Worker, Reviewer, SHIP_PR or CI-failure prompt from the Run Record and the Backlog task card."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_state import parse_pairs, read, state_dir

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL_DIR / 'templates'
PLACEHOLDER = re.compile(r'\{\{(\w+)\}\}')
DEFAULTS = {'runner_notes': 'None.', 'rules_file': '(path not recorded by the Runner)'}
SEND_CMD = {'gui': 'hc send', 'tui': 'herdr agent prompt'}


def card_values(card):
    criteria = card.get('acceptanceCriteria') or []
    documents = [*(card.get('documentation') or []), *(card.get('references') or [])]
    return {
        'task_title': card['title'],
        'task_description': (card.get('description') or '').strip() or '(no description)',
        'acceptance_criteria': '\n'.join(f"- [{'x' if c.get('checked') else ' '}] #{c['index']} {c['text']}"
                                         for c in criteria) or '(none)',
        'task_documents': '\n'.join(f'- {d}' for d in documents) or '(none)',
    }


def fill(text, values):
    missing = sorted({name for name in PLACEHOLDER.findall(text) if values.get(name) in (None, '')})
    if missing:
        raise SystemExit(f"missing value for placeholder(s): {', '.join(missing)}")
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), text)


def render(template, values):
    values = {**DEFAULTS, **{k: v for k, v in values.items() if v not in (None, '')}}
    text = (TEMPLATES / f'{template}.md').read_text(encoding='utf-8')
    if '{{guardrails}}' in text:
        values['guardrails'] = fill((TEMPLATES / 'guardrails.md').read_text(encoding='utf-8'), values)
    return fill(text, values)


def load_card(task_id, cwd):
    out = subprocess.run([shutil.which('backlog') or 'backlog', 'task', 'view', task_id, '--json'], cwd=cwd,
                         capture_output=True, text=True, encoding='utf-8', check=True).stdout
    return json.loads(out)['task']


def collect(task_id, base, overrides, card_loader=load_card):
    session, run = read(base / 'session.json'), read(base / task_id / 'run.json')
    values = {**session, **run, 'task_id': task_id, 'skill_dir': SKILL_DIR.as_posix(),
              'runner_terminal_id': os.environ.get('HC_TERMINAL_ID')}
    values.update(card_values(card_loader(task_id, values.get('primary_checkout') or None)))
    values.update(overrides)
    values.setdefault('send_cmd', SEND_CMD.get(values.get('backend')))
    return values


def write_prompt(template, task_id, base, overrides, card_loader=load_card):
    text = render(template, collect(task_id, base, overrides, card_loader))
    path = base / task_id / f'{template}-prompt.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('template', choices=sorted(p.stem for p in TEMPLATES.glob('*.md') if p.stem != 'guardrails'))
    parser.add_argument('task_id')
    parser.add_argument('pairs', nargs='*', help='key=value overrides, e.g. runner_notes="verification gap: no device"')
    args = parser.parse_args(argv)
    print(write_prompt(args.template, args.task_id, state_dir(), parse_pairs(args.pairs)))


if __name__ == '__main__':
    main()
