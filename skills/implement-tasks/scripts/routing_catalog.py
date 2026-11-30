"""Discover selectable model IDs through the installed Harness CLIs."""

import json
import re
import shutil
import subprocess


COMMANDS = {
    'codex': ('debug', 'models'),
    'agy': ('models',),
    'kimi': ('provider', 'list', '--json'),
    'opencode': ('models',),
    'crush': ('models',),
    'pi': ('--list-models',),
}

EFFORTS = ('default', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra')
# Opus 5.5, Sonnet 5.5, and Haiku 5.5 behind the Claude Code aliases all accept these.
CLAUDE_EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
# The pi --thinking vocabulary (off, minimal, low, medium, high, xhigh, max) meets the routing efforts here.
PI_EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
PI_COLUMNS = ('provider', 'model', 'context', 'max-out', 'thinking', 'images')
EFFORT_NAME = re.compile(r'\((low|medium|high|xhigh|max|ultra)\)$', re.IGNORECASE)

FAMILIES = {
    'GPT': r'(?:gpt[-.]|o[1-9](?:$|[-.]))',
    'Claude': r'(?:claude[-.]|haiku$|sonnet$|opus$)',
    'Gemini': r'gemini[-.]',
    'Kimi': r'(?:kimi[-.]|k[0-9](?:$|[-.]))',
    'GLM': r'glm[-.]',
    'DeepSeek': r'deepseek[-.]',
    'Qwen': r'qwen(?:$|[-.0-9])',
    'Grok': r'grok[-.]',
    'Llama': r'llama(?:$|[-.0-9])',
    'MiniMax': r'minimax[-.]',
}


def detected_family(model):
    if model is None:
        return None
    short_id = model.rsplit('/', 1)[-1].casefold()
    return next((family for family, prefix in FAMILIES.items() if re.match(prefix, short_id)), None)


def merge_variants(rows):
    """Fold agy rows such as `gemini-x-high<TAB>Gemini X (High)` into base IDs with their efforts."""
    models = {}
    for row in rows:
        if '\t' not in row:
            continue
        model, name = (part.strip() for part in row.split('\t', 1))
        match = EFFORT_NAME.search(name)
        effort = match and match[1].lower()
        if effort and model.endswith(f'-{effort}'):
            base = model.removesuffix(f'-{effort}')
            models[base] = [*(models.get(base) or []), effort]
        else:
            models.setdefault(model, None)
    return models


def known_efforts(levels):
    efforts = sorted({level for level in levels if level in EFFORTS[1:]}, key=EFFORTS.index)
    return efforts or None


def pi_models(rows):
    """Fold `pi --list-models` rows into `provider/id` IDs with the efforts their thinking column allows."""
    for position, row in enumerate(rows):
        if row.split() == list(PI_COLUMNS):
            break
    else:
        raise ValueError('pi printed no model table.')
    starts = []
    cursor = 0
    for column in PI_COLUMNS:
        cursor = row.index(column, cursor)
        starts.append(cursor)
        cursor += len(column)
    models = {}
    for line in rows[position + 1:]:
        cells = [line[start:stop].strip() for start, stop in zip(starts, [*starts[1:], None])]
        provider, model, _, _, thinking, _ = cells
        if provider and model:
            models[f'{provider}/{model}'] = list(PI_EFFORTS) if thinking.casefold() == 'yes' else None
    return models


def catalog(harness, root):
    """Return {model ID: supported efforts, or None when the catalog does not say}."""
    if harness == 'claude':
        return dict.fromkeys(['haiku', 'sonnet', 'opus'], list(CLAUDE_EFFORTS))
    if harness not in COMMANDS:
        return {}
    binary = shutil.which(harness)
    if not binary:
        raise ValueError(f'{harness} is unavailable on PATH.')
    try:
        result = subprocess.run([binary, *COMMANDS[harness]], cwd=root, capture_output=True,
                                encoding='utf-8', errors='replace', check=True, timeout=15)
        if harness == 'codex':
            models = {model['slug']: known_efforts(level['effort'] for level in model.get('supported_reasoning_levels') or [])
                      for model in json.loads(result.stdout)['models']}
        elif harness == 'kimi':
            models = dict.fromkeys(json.loads(result.stdout)['models'])
        elif harness == 'agy':
            models = {model: efforts and known_efforts(efforts)
                      for model, efforts in merge_variants(result.stdout.splitlines()).items()}
        elif harness == 'pi':
            models = pi_models(result.stdout.splitlines())
        else:
            models = dict.fromkeys(row for row in result.stdout.splitlines() if re.fullmatch(r'[^/\s]+/\S+', row))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f'Could not read the {harness} model catalog.') from error
    return {model: efforts for model, efforts in models.items() if isinstance(model, str) and model.strip()}
