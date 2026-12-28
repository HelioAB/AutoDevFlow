"""r-09 configuration-continuity checks.

Pure classification/validation logic, execution-plan construction, native-record
helpers and the safe exclusive record store.  The module never reads credentials
or the process environment; it only inspects non-sensitive configuration fields,
command arguments and native rollout records.  Live Orca I/O lives in probe.py.
"""
from __future__ import annotations

import hashlib
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import stat
import tomllib
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HOME_CODEX = Path.home() / '.codex'
READY_PROMPT = '只回复 READY，不操作文件'
READY_REPLY = 'READY'
FOLLOWUP_PROMPT = '上一轮你回复了什么？只输出原文，不解释，不操作文件。'

TARGETS = {
    'ds': {
        'profile': 'ds',
        'model': 'deepseek-flash',
        'effort': 'high',
        'provider': 'ds',
        'baseUrl': 'https://api.deepseek.com',
        'envKey': 'CODEX_SWITCH_DS_KEY',
        'wireApi': 'responses',
    },
    'glm': {
        'profile': 'glm',
        'model': 'glm-5.3',
        'effort': 'high',
        'provider': 'glm',
        'baseUrl': 'https://open.bigmodel.cn/api/v1',
        'envKey': 'CODEX_SWITCH_GLM_KEY',
        'wireApi': 'responses',
    },
}

PROTECTED_ROOTS = {
    'model_provider', 'model_providers', 'model_catalog_json', 'model_catalog_url',
    'profile', 'profiles', 'oss_provider', 'openai_base_url', 'chatgpt_base_url',
    'env_key', 'base_url', 'wire_api', 'http_headers', 'query_params',
    'requires_openai_auth', 'experimental_bearer_token', 'auth',
    'credential_file', 'credential_export',
}

UUID_RE = re.compile(
    r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b'
)
RUN_NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,100}\Z')


class Stop(Exception):
    pass


class EffortDrift(Stop):
    """A mismatch limited to reasoning effort, eligible for automatic repair."""

    def __init__(self, reason: str, *, scope=None, actual=None, expected=None):
        super().__init__(reason)
        self.reason = reason
        self.scope = scope
        self.actual = actual
        self.expected = expected

    def summary(self):
        return {
            'reason': self.reason,
            'scope': self.scope,
            'actual': self.actual,
            'expected': self.expected,
        }


def require(condition, reason):
    if not condition:
        raise Stop(reason)


def digest_text(text: str):
    raw = text.encode('utf-8')
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _expected_catalog_path(profile: str, base: Path):
    return base / 'codex-switch' / (profile + '.json')


def _read_supported_efforts(profile: str, cfg: dict, home: Path | None = None):
    base = home or HOME_CODEX
    expected = _expected_catalog_path(profile, base)
    raw_path = cfg.get('model_catalog_json')
    require(isinstance(raw_path, str) and raw_path, profile + ': catalog path missing')
    actual = Path(raw_path)
    require(actual.is_absolute() and actual.resolve() == expected.resolve(),
            profile + ': catalog path drift')
    require(actual.is_file() and not actual.is_symlink(), profile + ': catalog file missing')
    data = json.loads(actual.read_text())
    models = data.get('models') if isinstance(data, dict) else None
    require(isinstance(models, list), profile + ': catalog models missing')
    selected = [m for m in models
                if isinstance(m, dict) and m.get('slug') == TARGETS[profile]['model']]
    require(len(selected) == 1, profile + ': target model missing or duplicated in catalog')
    levels = selected[0].get('supported_reasoning_levels') or []
    out = []
    for item in levels:
        if isinstance(item, dict) and isinstance(item.get('effort'), str) and item['effort']:
            out.append(item['effort'])
    out = list(dict.fromkeys(out))
    require(bool(out), profile + ': supported reasoning levels missing')
    return out


def snapshot_profile_config(profile: str, home: Path | None = None):
    """Read whitelisted non-sensitive fields and classify structural drift.

    A differing default reasoning effort is recorded separately from a structural
    mismatch: it is correctable per process with a local override and therefore
    must not by itself block execution.
    """
    base = home or HOME_CODEX
    path = base / (profile + '.config.toml')
    try:
        text = path.read_text()
    except FileNotFoundError:
        raise Stop(profile + ': config missing') from None
    except OSError:
        raise Stop(profile + ': config unreadable') from None
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise Stop(profile + ': config invalid') from None
    providers = raw.get('model_providers') or {}
    conn = providers.get(profile) if isinstance(providers, dict) else None
    if not isinstance(conn, dict):
        conn = {}
    cfg = {
        'profile': profile,
        'model': raw.get('model'),
        'model_reasoning_effort': raw.get('model_reasoning_effort'),
        'model_provider': raw.get('model_provider'),
        'model_catalog_json': raw.get('model_catalog_json'),
        'model_catalog_url': raw.get('model_catalog_url'),
        'providerKeys': sorted(providers.keys()) if isinstance(providers, dict) else [],
        'provider': {
            'name': conn.get('name'),
            'base_url': conn.get('base_url'),
            'env_key': conn.get('env_key'),
            'wire_api': conn.get('wire_api'),
        },
        'hasProfiles': 'profiles' in raw,
        'hasTopLevelModel': 'model' in raw,
        'configPath': str(path),
        'configMtime': path.stat().st_mtime,
        'supportedEfforts': None,
        'catalogError': None,
        'structuralMatch': None,
        'effortMatchesTarget': None,
        'matchesTarget': None,
        'drift': None,
    }
    try:
        cfg['supportedEfforts'] = _read_supported_efforts(profile, cfg, home=base)
    except Exception as exc:  # catalog problems become explicit plan blockers
        cfg['catalogError'] = str(exc) or type(exc).__name__
        cfg['supportedEfforts'] = []
    try:
        validate_profile_config(profile, cfg)
        cfg['structuralMatch'] = True
        cfg['drift'] = None
    except Stop as exc:
        cfg['structuralMatch'] = False
        cfg['drift'] = str(exc)
    cfg['effortMatchesTarget'] = cfg.get('model_reasoning_effort') == TARGETS[profile]['effort']
    cfg['matchesTarget'] = bool(
        cfg['structuralMatch'] and cfg['effortMatchesTarget'] and not cfg['catalogError']
        and TARGETS[profile]['effort'] in (cfg.get('supportedEfforts') or [])
    )
    return cfg


def load_profile_config(profile: str, home: Path | None = None):
    """Strict loader for structural profile fields; effort is planned separately."""
    cfg = snapshot_profile_config(profile, home=home)
    validate_profile_config(profile, cfg)
    return cfg


def validate_profile_config(profile: str, cfg: dict):
    """Validate structural profile/route facts, excluding the default effort."""
    target = TARGETS[profile]
    require(cfg.get('profile') == profile, profile + ': profile name drift')
    require(cfg.get('model') == target['model'], profile + ': default model drift')
    require(cfg.get('model_provider') == profile, profile + ': provider drift')
    require(cfg.get('providerKeys') == [profile], profile + ': unexpected providers')
    conn = cfg.get('provider') or {}
    require(conn.get('name') == profile, profile + ': provider name drift')
    require(conn.get('base_url') == target['baseUrl'], profile + ': base_url drift')
    require(conn.get('env_key') == target['envKey'], profile + ': env_key drift')
    require(conn.get('wire_api') == target['wireApi'], profile + ': wire_api drift')
    require(cfg.get('hasProfiles') is False, profile + ': unexpected profiles table')
    require(cfg.get('model_catalog_url') is None, profile + ': catalog url drift')
    catalog_path = cfg.get('model_catalog_json')
    require(isinstance(catalog_path, str) and catalog_path,
            profile + ': catalog path missing')
    if cfg.get('configPath'):
        expected = Path(cfg['configPath']).parent / 'codex-switch' / (profile + '.json')
        require(Path(catalog_path).resolve() == expected.resolve(),
                profile + ': catalog path drift')
    return {
        'profile': profile,
        'model': cfg['model'],
        'defaultEffort': cfg.get('model_reasoning_effort'),
        'provider': cfg['model_provider'],
        'baseUrl': conn['base_url'],
        'wireApi': conn['wire_api'],
    }


def profile_structure_key(cfg: dict):
    """Non-effort profile shape used to detect real mid-run configuration drift."""
    return {
        'profile': cfg.get('profile'),
        'model': cfg.get('model'),
        'model_provider': cfg.get('model_provider'),
        'model_catalog_json': cfg.get('model_catalog_json'),
        'model_catalog_url': cfg.get('model_catalog_url'),
        'providerKeys': list(cfg.get('providerKeys') or []),
        'provider': dict(cfg.get('provider') or {}),
        'hasProfiles': cfg.get('hasProfiles'),
        'hasTopLevelModel': cfg.get('hasTopLevelModel'),
        'supportedEfforts': list(cfg.get('supportedEfforts') or []),
        'catalogError': cfg.get('catalogError'),
    }


def _parse_config_spec(spec: str):
    """Return a flat dict of TOML key paths -> value, best effort."""
    try:
        parsed = tomllib.loads(spec)
    except Exception:
        raw_key, _, raw_val = spec.partition('=')
        key = raw_key.strip()
        val = raw_val.strip().strip('"').strip("'")
        require(bool(key), 'empty config key')
        return {key: val}
    flat = {}

    def walk(node, path):
        if isinstance(node, dict) and node:
            for k, v in node.items():
                walk(v, path + [k])
        else:
            flat['.'.join(path)] = node

    walk(parsed, [])
    return flat


def _is_protected(path: str):
    first = path.split('.', 1)[0]
    low = first.lower()
    return (first in PROTECTED_ROOTS or low in PROTECTED_ROOTS
            or low.startswith('model_provider') or low.startswith('model_catalog')
            or low.startswith('profile'))


def _is_effort_spec(spec: str):
    try:
        vals = _parse_config_spec(spec)
    except Stop:
        return 'model_reasoning_effort' in spec
    return 'model_reasoning_effort' in vals


def parse_cli_args(args):
    """Parse a Codex argument vector (without the executable token)."""
    profile_flags, model_flags, configs, positionals = [], [], [], []
    i = 0
    boundary = False
    long_with_value = {
        '--profile', '--model', '--config', '--sandbox', '--ask-for-approval',
        '--cd', '--add-dir', '--image', '--output-last-message', '--output-schema',
        '--color', '--enable', '--disable', '--remote', '--remote-auth-token-env',
        '--local-provider', '--env', '--thread-source', '--base', '--commit',
        '--title', '--cyber-access-program',
    }
    short_with_value = set('cmpSsaCio')
    while i < len(args):
        tok = args[i]
        i += 1
        if boundary:
            positionals.append(tok)
            continue
        if tok == '--':
            boundary = True
            continue
        if tok.startswith('--'):
            name, eq, attached = tok.partition('=')
            if name in ('--help', '--version'):
                continue
            if name not in long_with_value:
                continue
            if eq:
                value = attached
            elif i < len(args) and (args[i] == '-' or not args[i].startswith('-')):
                value = args[i]
                i += 1
            else:
                value = None
            if name == '--profile' and value is not None:
                profile_flags.append(value)
            elif name == '--model' and value is not None:
                model_flags.append(value)
            elif name == '--config' and value is not None:
                configs.append(value)
            continue
        if tok.startswith('-') and tok != '-':
            chars = tok[1:]
            j = 0
            while j < len(chars):
                flag = chars[j]
                if flag in short_with_value:
                    attached = chars[j + 1:]
                    if attached.startswith('='):
                        attached = attached[1:]
                    if attached:
                        value = attached
                    elif i < len(args) and (args[i] == '-' or not args[i].startswith('-')):
                        value = args[i]
                        i += 1
                    else:
                        value = None
                    if flag == 'p' and value is not None:
                        profile_flags.append(value)
                    elif flag == 'm' and value is not None:
                        model_flags.append(value)
                    elif flag == 'c' and value is not None:
                        configs.append(value)
                    break
                j += 1
            continue
        positionals.append(tok)
    parsed_configs = []
    for spec in configs:
        vals = _parse_config_spec(spec)
        parsed_configs.append({
            'raw': spec,
            'values': vals,
            'protected': sorted(p for p in vals if _is_protected(p)),
        })
    resume_like = bool(positionals) and (
        positionals[0] in ('resume', 'fork')
        or (positionals[0] in ('exec', 'e') and len(positionals) > 1
            and positionals[1] in ('resume', 'fork'))
    )
    return {
        'profileFlags': profile_flags,
        'modelFlags': model_flags,
        'configs': parsed_configs,
        'positionals': positionals,
        'resumeLike': resume_like,
    }


def _effort_overrides(configs):
    out = []
    for item in configs:
        for key, val in item['values'].items():
            if key == 'model_reasoning_effort':
                out.append(val)
    return out


def _explicit_model_from_configs(configs):
    out = []
    for item in configs:
        for key, val in item['values'].items():
            if key == 'model':
                out.append(val)
    return out


def _replace_effort_override(args, target_effort):
    """Drop existing effort config flags while preserving every other argument."""
    out = []
    i = 0
    boundary = False
    while i < len(args):
        tok = args[i]
        i += 1
        if boundary:
            out.append(tok)
            continue
        if tok == '--':
            boundary = True
            out.append(tok)
            continue
        if tok.startswith('--config='):
            spec = tok.split('=', 1)[1]
            if _is_effort_spec(spec):
                continue
            out.append(tok)
            continue
        if tok == '--config':
            if i < len(args) and _is_effort_spec(args[i]):
                i += 1
                continue
            out.append(tok)
            if i < len(args) and (args[i] == '-' or not args[i].startswith('-')):
                out.append(args[i])
                i += 1
            continue
        if tok == '-c':
            if i < len(args) and _is_effort_spec(args[i]):
                i += 1
                continue
            out.append(tok)
            if i < len(args) and (args[i] == '-' or not args[i].startswith('-')):
                out.append(args[i])
                i += 1
            continue
        if tok.startswith('-c=') and len(tok) > 3:
            if _is_effort_spec(tok[3:]):
                continue
            out.append(tok)
            continue
        if tok.startswith('-c') and len(tok) > 2 and not tok.startswith('--'):
            if _is_effort_spec(tok[2:]):
                continue
            out.append(tok)
            continue
        out.append(tok)
    out.extend(['-c', f'model_reasoning_effort="{target_effort}"'])
    return out


def build_execution_plan(profile: str, cfg: dict, caller_args=None):
    """Build the one shared plan used by preflight, launch, validation and record.

    The plan keeps raw defaults, caller arguments, the planned wrapper argv and
    the expected runtime values/sources separate.  Only reasoning effort is
    automatically corrected; every other structural or route mismatch blocks.
    """
    require(profile in TARGETS, 'unknown target profile')
    target = TARGETS[profile]
    validate_profile_config(profile, cfg)
    supported = cfg.get('supportedEfforts')
    require(isinstance(supported, list) and supported,
            profile + ': supported reasoning levels unavailable'
            + (': ' + str(cfg.get('catalogError')) if cfg.get('catalogError') else ''))
    require(target['effort'] in supported, profile + ': target effort unsupported')

    caller_args = list(caller_args or [])
    caller = parse_cli_args(caller_args)
    require(not caller['profileFlags'], 'caller profile override refused')
    require(all(not c['protected'] for c in caller['configs']),
            'caller protected config override refused')
    require(not caller['resumeLike'], 'caller resume/fork not allowed for new-process proof')
    require('gpt' not in ' '.join(caller_args).lower(), 'GPT fallback in caller argv')

    cm = list(caller['modelFlags']) + _explicit_model_from_configs(caller['configs'])
    require(len(set(cm)) <= 1, 'conflicting caller model flags')
    if cm:
        require(cm == [target['model']], 'caller model drift')
    model_source = 'caller-explicit' if cm else 'wrapper-injected'

    ce = _effort_overrides(caller['configs'])
    require(len(set(ce)) <= 1, 'conflicting caller effort flags')
    if len(ce) > 1:
        raise Stop('duplicate caller effort flags')

    raw_effort = cfg.get('model_reasoning_effort')
    default_differs = raw_effort != target['effort']
    default_difference = None
    if default_differs:
        default_difference = {
            'field': 'model_reasoning_effort',
            'default': raw_effort,
            'target': target['effort'],
            'defaultSupported': raw_effort in supported,
        }

    planned_caller_args = list(caller_args)
    if ce:
        if ce[0] == target['effort']:
            effort_source = 'caller-explicit'
            action = {'kind': 'use-caller-effort', 'target': target['effort']}
        else:
            planned_caller_args = _replace_effort_override(caller_args, target['effort'])
            effort_source = 'auto-override'
            action = {
                'kind': 'replace-caller-effort',
                'scope': 'process',
                'from': ce[0],
                'target': target['effort'],
                'args': ['-c', f'model_reasoning_effort="{target["effort"]}"'],
            }
    elif default_differs:
        planned_caller_args = list(caller_args) + [
            '-c', f'model_reasoning_effort="{target["effort"]}"']
        effort_source = 'auto-override'
        action = {
            'kind': 'add-effort-override',
            'scope': 'process',
            'fromDefault': raw_effort,
            'target': target['effort'],
            'args': ['-c', f'model_reasoning_effort="{target["effort"]}"'],
        }
    else:
        effort_source = 'profile-default'
        action = {'kind': 'omit-optional-override', 'target': target['effort']}

    injected_model = [] if cm else ['-m', cfg['model']]
    expected_final = ['-p', profile, *injected_model, *planned_caller_args]
    expected_values = {
        'profile': profile,
        'model': cfg['model'],
        'effort': target['effort'],
        'provider': cfg['model_provider'],
        'baseUrl': cfg['provider']['base_url'],
    }
    sources = {
        'profile': 'wrapper-forced',
        'model': model_source,
        'effort': effort_source,
        'route': 'profile-config',
    }
    return {
        'profile': profile,
        'target': dict(target),
        'rawDefaults': {
            'model': cfg.get('model'),
            'model_reasoning_effort': raw_effort,
            'model_provider': cfg.get('model_provider'),
            'provider': dict(cfg.get('provider') or {}),
        },
        'supportedEfforts': list(supported),
        'configStructure': profile_structure_key(cfg),
        'configPath': cfg.get('configPath'),
        'configMtime': cfg.get('configMtime'),
        'callerArgs': list(caller_args),
        'plannedCallerArgs': list(planned_caller_args),
        'expectedFinalArgs': list(expected_final),
        'expectedValues': expected_values,
        'sources': sources,
        'callerExplicit': {'model': bool(cm), 'effort': bool(ce)},
        'defaultDifference': default_difference,
        'action': action,
        'actions': [action],
        'defaultMatched': not default_differs,
        'targetSupported': True,
    }


def plan_summary(plan):
    if not plan:
        return None
    return {
        'profile': plan['profile'],
        'target': dict(plan['target']),
        'rawDefaults': dict(plan['rawDefaults']),
        'supportedEfforts': list(plan['supportedEfforts']),
        'callerArgs': list(plan['callerArgs']),
        'plannedCallerArgs': list(plan['plannedCallerArgs']),
        'expectedFinalArgs': list(plan['expectedFinalArgs']),
        'expectedValues': dict(plan['expectedValues']),
        'sources': dict(plan['sources']),
        'callerExplicit': dict(plan['callerExplicit']),
        'defaultMatched': plan['defaultMatched'],
        'defaultDifference': plan.get('defaultDifference'),
        'actions': list(plan.get('actions') or []),
    }


def classify_sources(final_args, caller_args, cfg=None, new_session=True, plan=None):
    """Verify actual wrapper argv against the shared execution plan."""
    if plan is None:
        require(isinstance(cfg, dict), 'cfg or plan required')
        plan = build_execution_plan(cfg['profile'], cfg, caller_args)
    profile = plan['profile']
    target = plan['target']
    final = parse_cli_args(final_args)
    require(not final['resumeLike'], 'resume/fork not allowed for new-process proof')
    require(all(not c['protected'] for c in final['configs']),
            'final argv contains protected config override')
    require(final['profileFlags'] == [profile],
            'final -p profile missing or conflicting')
    require('gpt' not in ' '.join(final_args).lower(), 'GPT fallback in argv')

    fm = list(final['modelFlags']) + _explicit_model_from_configs(final['configs'])
    require(len(final['modelFlags']) <= 1, 'duplicate model flags')
    require(len(set(fm)) == 1 and fm[0] == target['model'],
            'process model flags missing or drifting')
    require(not final['modelFlags'] or len(final['modelFlags']) == 1,
            'conflicting final model flags')

    fe = _effort_overrides(final['configs'])
    require(len(set(fe)) <= 1, 'conflicting final effort flags')
    require(len(fe) <= 1, 'duplicate final effort flags')
    expected_fe = [] if plan['sources']['effort'] == 'profile-default' else [target['effort']]
    if fe != expected_fe:
        if len(fe) == 1 and fe[0] != target['effort'] and fe[0] in plan['supportedEfforts']:
            raise EffortDrift('process argv effort mismatch', scope='process',
                              actual=fe[0], expected=target['effort'])
        if not fe and expected_fe:
            raise EffortDrift('planned effort override missing in process argv',
                              scope='process', actual=plan['rawDefaults']['model_reasoning_effort'],
                              expected=target['effort'])
        raise Stop('process argv does not match execution plan')

    return {
        'values': dict(plan['expectedValues']),
        'sources': dict(plan['sources']),
        'callerExplicit': dict(plan['callerExplicit']),
        'actualFinalArgs': list(final_args),
    }


def tui_effort(profile: str, preview: str):
    target = TARGETS[profile]
    require(isinstance(preview, str) and preview, 'TUI preview missing')
    require('gpt' not in preview.lower(), 'TUI GPT fallback')
    require(target['model'] in preview, 'TUI model mismatch')
    matches = re.findall(re.escape(target['model']) + r'\s+([A-Za-z0-9_-]+)', preview)
    require(bool(matches), 'TUI effort missing')
    efforts = set(matches)
    require(len(efforts) == 1, 'TUI effort ambiguous')
    return next(iter(efforts))


def validate_tui_effort(profile: str, preview: str):
    target = TARGETS[profile]
    actual = tui_effort(profile, preview)
    if actual != target['effort']:
        raise EffortDrift('TUI effort mismatch', scope='tui',
                          actual=actual, expected=target['effort'])
    return actual


def validate_observed(profile: str, observed: dict, require_turns=True):
    """Validate non-effort observations strictly; effort drift is typed for repair."""
    target = TARGETS[profile]
    preview = observed.get('tui') or ''
    require(preview, 'TUI preview missing')
    require('gpt' not in preview.lower(), 'TUI GPT fallback')
    require(target['model'] in preview, 'TUI model mismatch')
    matches = re.findall(re.escape(target['model']) + r'\s+([A-Za-z0-9_-]+)', preview)
    require(bool(matches), 'TUI effort missing')
    require(len(set(matches)) == 1, 'TUI effort ambiguous')
    tui_actual_effort = matches[0]

    meta = observed.get('session_meta') or {}
    require(meta.get('model_provider') == profile, 'native provider drift')
    require(isinstance(meta.get('cwd'), str) and bool(meta['cwd']),
            'native cwd missing')
    require(Path(meta['cwd']).resolve() == ROOT.resolve(), 'native cwd drift')
    require(meta.get('source') == 'cli', 'native source drift')
    require(meta.get('thread_source') == 'user', 'native thread_source drift')
    require(meta.get('originator') == 'codex-tui', 'native originator drift')
    require(not meta.get('forked_from_id'), 'native session is forked')

    contexts = observed.get('turn_contexts') or []
    if require_turns:
        require(bool(contexts), 'missing turn_context')
    effort_issues = []
    if tui_actual_effort != target['effort']:
        effort_issues.append({'scope': 'tui', 'actual': tui_actual_effort})
    for ctx in contexts:
        require(ctx.get('model') == target['model'], 'turn_context model drift')
        if 'cwd' in ctx:
            require(Path(ctx['cwd']).resolve() == ROOT.resolve(), 'turn_context cwd drift')
        require(ctx.get('effort') is not None, 'turn_context effort missing')
        if ctx.get('effort') != target['effort']:
            effort_issues.append({'scope': 'turn_context', 'actual': ctx.get('effort')})

    settings = observed.get('thread_settings') or []
    if require_turns:
        require(bool(settings), 'missing thread_settings_applied')
    for ts in settings:
        require(ts.get('model') == target['model'], 'thread_settings model drift')
        require(ts.get('model_provider_id') == profile, 'thread_settings provider drift')
        require(ts.get('reasoning_effort') is not None, 'thread_settings effort missing')
        if ts.get('reasoning_effort') != target['effort']:
            effort_issues.append({'scope': 'thread_settings',
                                  'actual': ts.get('reasoning_effort')})

    for model in observed.get('response_models') or []:
        require(model == target['model'], 'response model drift')

    if effort_issues:
        first = effort_issues[0]
        raise EffortDrift(
            'observed effort mismatch: ' + ', '.join(i['scope'] for i in effort_issues),
            scope=first['scope'], actual=effort_issues, expected=target['effort'])

    return {
        'profile': profile,
        'model': target['model'],
        'effort': target['effort'],
        'provider': profile,
        'baseUrl': target['baseUrl'],
        'turnContexts': len(contexts),
        'threadSettings': len(settings),
        'responses': len(observed.get('response_models') or []),
    }


def evaluate(profile, cfg, observed, final_args, caller_args, new_session=True,
             require_turns=True, plan=None):
    """Full source + observed-value evaluation against the shared plan."""
    if plan is None:
        plan = build_execution_plan(profile, cfg, caller_args)
    elif cfg is not None:
        validate_profile_config(profile, cfg)
    target = TARGETS[profile]
    source_info = classify_sources(final_args, caller_args, cfg,
                                   new_session=new_session, plan=plan)
    values = validate_observed(profile, observed, require_turns=require_turns)
    require(values['model'] == plan['expectedValues']['model'], 'process/observed model mismatch')
    require(values['effort'] == plan['expectedValues']['effort'], 'process/observed effort mismatch')
    require(values['provider'] == plan['expectedValues']['provider'],
            'process/observed provider mismatch')
    require(values['baseUrl'] == plan['expectedValues']['baseUrl'],
            'process/observed base_url mismatch')
    return {
        'profile': profile,
        'target': target,
        'values': values,
        'sources': source_info['sources'],
        'callerExplicit': source_info['callerExplicit'],
        'actualFinalArgs': source_info['actualFinalArgs'],
        'rawDefaultEffort': plan['rawDefaults']['model_reasoning_effort'],
        'defaultDifference': plan.get('defaultDifference'),
        'action': plan.get('action'),
        'defaultMatched': plan.get('defaultMatched'),
    }


def validate_orca_send_receipt(result, expected_handle, expected_incarnation,
                               used_request_ids=None):
    """Validate one Orca send receipt against its bound target and prior requests.

    The local Orca host can return a limited legacy receipt
    (``input_accepted`` + ``provider=unsupported``).  That limitation is kept in
    the result and must be cross-checked against native and transcript evidence;
    it never relaxes handle, incarnation or request-id validation.
    """
    require(isinstance(result, dict), 'orca send receipt missing')
    send = result.get('send')
    require(isinstance(send, dict), 'orca send receipt missing send object')
    require(send.get('accepted') is True, 'orca send was not accepted')
    send_handle = send.get('handle')
    require(isinstance(send_handle, str) and bool(send_handle),
            'orca send handle missing')
    require(send_handle == expected_handle, 'orca send handle mismatch')
    prompt = send.get('prompt')
    require(isinstance(prompt, dict), 'orca send durable prompt receipt missing')
    stages = prompt.get('stages')
    require(isinstance(stages, list) and stages, 'orca send stages missing')
    require(all(isinstance(stage, str) and stage for stage in stages),
            'orca send stages invalid')
    require(all(not any(marker in stage.lower()
                        for marker in ('reject', 'fail', 'error', 'cancel'))
                for stage in stages), 'orca send stage conflict')
    require('input_accepted' in stages, 'orca send did not prove input acceptance')
    process_incarnation = prompt.get('processIncarnation')
    require(isinstance(process_incarnation, str) and bool(process_incarnation),
            'orca send processIncarnation missing')
    require(process_incarnation == expected_incarnation,
            'orca send processIncarnation mismatch')
    request_id = prompt.get('requestId')
    require(isinstance(request_id, str) and bool(request_id.strip()),
            'orca send requestId missing')
    if used_request_ids is not None:
        require(request_id not in used_request_ids, 'orca send requestId duplicated')
    # The local Orca host may return a legacy/unsupported provider receipt while
    # still accepting input.  Record that limitation instead of treating it as a
    # failure; the exact native turn and Orca transcript are verified below.
    provider = prompt.get('provider')
    observation = prompt.get('observation')
    require(observation not in ('permission', 'incarnation_replaced'),
            'orca send observation blocked: ' + str(observation))
    return {
        'accepted': True,
        'requestId': request_id,
        'stages': list(stages),
        'provider': provider,
        'providerReceiptLimited': provider in (None, '', 'unsupported', 'old-host'),
        'observation': observation,
        'processIncarnation': process_incarnation,
        'generation': prompt.get('generation'),
        'baselineWorkingSequence': prompt.get('baselineWorkingSequence'),
        'bytesWritten': send.get('bytesWritten'),
        'handle': send_handle,
        'handleMatch': True,
        'incarnationMatch': True,
        'requestIdReused': False,
    }


def validate_orca_transcript(snap, turn_index):
    """Require a complete, non-truncated Orca transcript for the given turn.

    ``turn_index == 0`` is the pre-send empty-conversation checkpoint for a
    newly registered Orca session.
    """
    require(turn_index in (0, 1, 2), 'unknown Orca transcript turn index')
    require(isinstance(snap, dict), 'orca transcript read missing')
    require(snap.get('state') == 'done', 'orca transcript not done')
    require(snap.get('source') == 'transcript', 'orca transcript source drift')
    limited = snap.get('limited')
    require(limited is False, 'orca transcript limited/truncated')
    entries = snap.get('entries')
    require(isinstance(entries, list), 'orca transcript entries missing')
    if turn_index == 0:
        require(entries == [], 'orca transcript is not empty')
    for entry in entries:
        require(isinstance(entry, dict), 'orca transcript entry invalid')
        text = entry.get('text')
        require(isinstance(text, str), 'orca transcript entry text missing')
        require('… (truncated)' not in text and '... (truncated)' not in text,
                'orca transcript shows truncation marker')
        if entry.get('role') == 'assistant':
            require(not entry.get('tools'), 'orca READY turn showed tools')
    expected = (
        [] if turn_index == 0 else
        [('user', READY_PROMPT), ('assistant', READY_REPLY)] if turn_index == 1 else
        [('user', READY_PROMPT), ('assistant', READY_REPLY),
         ('user', FOLLOWUP_PROMPT), ('assistant', READY_REPLY)]
    )
    require(len(entries) == len(expected), 'orca transcript entry count mismatch')
    for entry, (role, text) in zip(entries, expected):
        require(entry.get('role') == role and entry.get('text') == text,
                'orca transcript prompt/reply mismatch')
    return {
        'state': snap.get('state'),
        'source': snap.get('source'),
        'limited': limited,
        'entries': len(entries),
        'contentDigest': digest_text(json.dumps(entries, ensure_ascii=False,
                                                sort_keys=True)),
    }


def turn_counts(rows):
    started = sum(1 for r in rows if r.get('type') == 'event_msg'
                  and (r.get('payload') or {}).get('type') == 'task_started')
    done = sum(1 for r in rows if r.get('type') == 'event_msg'
               and (r.get('payload') or {}).get('type') == 'task_complete')
    return started, done


def verify_native_checkpoint(profile, rows, baseline_rows, expected_turns):
    """Reject inserted conversation/turns and in-flight requests before a send."""
    baseline_rows = baseline_rows or []
    require(rows[:len(baseline_rows)] == baseline_rows, 'native prefix drift')
    extra = rows[len(baseline_rows):]
    drift = None
    for row in extra:
        typ = row.get('type')
        p = row.get('payload') or {}
        if typ in ('world_state',):
            continue
        if typ == 'session_meta' and expected_turns == 0 and not any(
                r.get('type') == 'session_meta' for r in baseline_rows):
            # The rollout header may be created between startup observation
            # and the first send; verify_initial_native validates it next.
            continue
        if typ == 'event_msg' and p.get('type') in ('token_count', 'thread_settings_applied'):
            if p.get('type') == 'thread_settings_applied':
                ts = p.get('thread_settings') or {}
                target = TARGETS[profile]
                require(ts.get('model') == target['model'], 'trailing thread_settings model drift')
                require(ts.get('model_provider_id') == profile,
                        'trailing thread_settings provider drift')
                if ts.get('reasoning_effort') != target['effort']:
                    drift = EffortDrift('trailing thread_settings effort mismatch',
                                      scope='thread_settings',
                                      actual=ts.get('reasoning_effort'),
                                      expected=target['effort'])
            continue
        raise Stop('native history changed before send: ' + str(typ))

    started, done = turn_counts(rows)
    require(started == done, 'native in-flight request detected')
    require(started == expected_turns and done == expected_turns,
            'native turn count changed before send')

    # Ignore trailing settings rows only for parsing completed turns; they are
    # validated above and may be emitted by the TUI just before a next turn.
    trimmed = list(rows)
    while trimmed and (trimmed[-1].get('type') == 'event_msg'
                       and (trimmed[-1].get('payload') or {}).get('type')
                       == 'thread_settings_applied'):
        trimmed.pop()
    turns = turns_from_rows(trimmed) if trimmed else []
    require(len(turns) == expected_turns, 'native turn count mismatch')
    if drift is not None:
        raise drift
    return {'turnCount': len(turns), 'rowCount': len(rows), 'inFlight': False}


def verify_continuation(prev: dict, curr: dict):
    """Same PID + same native session + unchanged values + one new turn."""
    require(prev['pid'] == curr['pid'], 'continuation PID changed')
    require(prev['nativeSessionId'] == curr['nativeSessionId'],
            'continuation native session changed')
    require(prev['turnCount'] + 1 == curr['turnCount'], 'continuation turn count mismatch')
    for key in ('profile', 'model', 'effort', 'provider', 'baseUrl'):
        require(prev['values'].get(key) == curr['values'].get(key),
                'continuation field changed: ' + key)
    return {
        'samePid': True,
        'sameNativeSession': True,
        'valuesUnchanged': True,
        'turnsBefore': prev['turnCount'],
        'turnsAfter': curr['turnCount'],
        'retained': True,
    }


def verify_new_process(before_pids, before_native_ids, new_pid, new_native_id, meta,
                       turn_count):
    require(new_pid not in before_pids, 'new process reused an old PID')
    require(new_native_id not in before_native_ids, 'new process reused an old native session')
    require(not meta.get('forked_from_id'), 'new process forked an existing session')
    require(turn_count >= 1, 'new process has no turn')
    return {
        'newPid': new_pid,
        'newNativeSession': new_native_id,
        'cleanInitialHistory': True,
        'forked': False,
        'turnCount': turn_count,
    }


def native_born_timestamp(meta):
    """Parse a native session_meta timestamp, rejecting missing/invalid values."""
    raw = meta.get('timestamp') if isinstance(meta, dict) else None
    require(isinstance(raw, str) and bool(raw), 'native session timestamp missing')
    try:
        return datetime.datetime.fromisoformat(
            raw.replace('Z', '+00:00')).timestamp()
    except Exception:
        raise Stop('native session timestamp unreadable') from None


def verify_initial_native(profile: str, rows, native_id: str,
                          min_birth_time=None, root: Path | None = None):
    """Validate an already-existing zero-turn native rollout before sending."""
    require(isinstance(rows, list) and bool(rows), 'native rollout empty')
    project_root = Path(root or ROOT).resolve()
    meta_rows = [r.get('payload') or {} for r in rows
                 if isinstance(r, dict) and r.get('type') == 'session_meta']
    require(len(meta_rows) == 1, 'expected exactly one session_meta')
    meta = meta_rows[0]
    require(meta.get('id') == native_id, 'native session id mismatch')
    require(meta.get('model_provider') == profile, 'native provider drift')
    require(isinstance(meta.get('cwd'), str) and bool(meta['cwd']),
            'native cwd missing')
    require(Path(meta['cwd']).resolve() == project_root,
            'native cwd drift')
    require(meta.get('source') == 'cli', 'native source drift')
    require(meta.get('thread_source') == 'user', 'native thread_source drift')
    require(meta.get('originator') == 'codex-tui', 'native originator drift')
    require(not meta.get('forked_from_id'), 'native session is forked')
    if min_birth_time is not None:
        require(native_born_timestamp(meta) >= min_birth_time,
                'native rollout not newly born')
    for row in rows:
        typ = row.get('type') if isinstance(row, dict) else None
        require(typ in ('session_meta', 'world_state'),
                'extra native content before first send: ' + str(typ))
    require(turn_counts(rows) == (0, 0), 'native initial turn count not zero')
    return meta


def _message_text(payload):
    return ''.join(_message_blocks(payload))


def _message_blocks(payload):
    blocks = []
    for item in payload.get('content') or []:
        if isinstance(item, dict) and isinstance(item.get('text'), str):
            blocks.append(item['text'])
    return blocks


def _is_wrapped_startup_block(block: str, tag: str):
    if not isinstance(block, str):
        return False
    normalized = block.replace('\r\n', '\n').strip('\n')
    return (normalized.startswith('<' + tag + '>\n')
            and normalized.endswith('\n</' + tag + '>'))


def is_startup_developer_block(block: str):
    """Recognize only the independently identified Codex startup wrappers."""
    return any(_is_wrapped_startup_block(block, tag) for tag in (
        'skills_instructions', 'permissions instructions', 'apps_instructions'))


def is_startup_user_block(block: str, root: Path | None = None):
    """Recognize AGENTS.md and environment wrappers, never arbitrary content."""
    if not isinstance(block, str):
        return False
    project_root = Path(root or ROOT).resolve()
    normalized = block.replace('\r\n', '\n')
    prefix = '# AGENTS.md instructions for '
    if normalized.startswith(prefix):
        rest = normalized[len(prefix):]
        newline = rest.find('\n')
        if newline <= 0:
            return False
        header_root = rest[:newline].strip()
        try:
            if Path(header_root).resolve() != project_root:
                return False
        except OSError:
            return False
        tail = rest[newline + 1:]
        if tail.startswith('\n'):
            tail = tail[1:]
        return (tail.startswith('<INSTRUCTIONS>\n')
                and tail.rstrip('\n').endswith('\n</INSTRUCTIONS>'))
    if normalized.strip().startswith('<environment_context>'):
        try:
            node = ET.fromstring(normalized.strip())
        except ET.ParseError:
            return False
        if node.tag != 'environment_context':
            return False
        cwd = node.find('cwd')
        if cwd is None or not isinstance(cwd.text, str) or not cwd.text.strip():
            return False
        try:
            return Path(cwd.text.strip()).resolve() == project_root
        except OSError:
            return False
    return False


def validate_turn_messages(turn: dict, expected_turn: int, root: Path | None = None):
    """Validate the full ordered user/developer inputs and terminal answer."""
    require(expected_turn in (1, 2), 'unexpected turn number')
    seq = turn.get('messageSequence')
    require(isinstance(seq, list) and bool(seq), 'native message sequence missing')
    if expected_turn == 1:
        # Only independently recognizable startup wrappers may precede READY.
        idx = 0
        while idx < len(seq):
            message = seq[idx]
            role = message.get('role')
            blocks = message.get('blocks') or []
            if role == 'user' and blocks == [READY_PROMPT]:
                break
            if role == 'developer':
                require(bool(blocks) and all(is_startup_developer_block(b) for b in blocks),
                        'unexpected developer input before READY')
            elif role == 'user':
                require(bool(blocks) and all(is_startup_user_block(b, root) for b in blocks),
                        'unexpected user input before READY')
            else:
                raise Stop('unexpected role before READY prompt: ' + str(role))
            idx += 1
        require(idx < len(seq) and seq[idx].get('role') == 'user'
                and seq[idx].get('blocks') == [READY_PROMPT],
                'native READY prompt mismatch')
        rest = seq[idx + 1:]
        require(bool(rest), 'native final answer missing')
        require(all(m.get('role') == 'assistant' for m in rest),
                'unexpected native input after READY prompt')
    else:
        require(seq[0].get('role') == 'user'
                and seq[0].get('blocks') == [FOLLOWUP_PROMPT],
                'native follow-up prompt mismatch')
        rest = seq[1:]
        require(bool(rest), 'native final answer missing')
        require(all(m.get('role') == 'assistant' for m in rest),
                'unexpected native input after follow-up prompt')
    assistant_texts = [''.join(m.get('blocks') or []) for m in seq
                       if m.get('role') == 'assistant']
    require(bool(assistant_texts), 'native final answer missing')
    require(all(text.strip() == READY_REPLY for text in assistant_texts),
            'native READY reply mismatch')
    return {'messageCount': len(seq), 'assistantCount': len(assistant_texts)}


def turns_from_rows(rows):
    """Parse native rollout rows into per-turn summaries; reject ambiguity."""
    turns = []
    cur = None
    pending_settings = []
    seen_ids = set()
    for row in rows:
        typ = row.get('type')
        p = row.get('payload') or {}
        kind = p.get('type')
        if typ == 'session_meta':
            require(cur is None, 'session_meta inside turn')
        elif typ == 'event_msg' and kind == 'task_started':
            require(cur is None, 'nested task_started')
            tid = p.get('turn_id')
            require(tid and tid == p.get('root_turn_id') and tid not in seen_ids,
                    'ambiguous turn id')
            seen_ids.add(tid)
            cur = {
                'id': tid, 'startedAt': p.get('started_at'), 'contexts': [],
                'threadSettings': list(pending_settings), 'responses': [], 'tools': [],
                'userMessages': [], 'assistantMessages': [],
                'userMessageBlocks': [], 'developerMessages': [],
                'developerMessageBlocks': [], 'messageSequence': [],
                'complete': None, 'rows': [],
            }
            pending_settings = []
        elif typ == 'event_msg' and kind == 'task_complete':
            require(cur is not None and cur['id'] == p.get('turn_id') == p.get('root_turn_id'),
                    'task_complete mismatch')
            require(cur['complete'] is None, 'duplicate task_complete')
            cur['complete'] = {
                'durationMs': p.get('duration_ms'),
                'timeToFirstTokenMs': p.get('time_to_first_token_ms'),
                'reply': p.get('last_agent_message'),
            }
            turns.append(cur)
            cur = None
        elif typ == 'event_msg' and kind in ('turn_aborted', 'error', 'context_compacted'):
            raise Stop('abnormal native event: ' + str(kind))
        elif typ == 'turn_context':
            require(cur is not None, 'turn_context outside turn')
            cur['contexts'].append(p)
        elif typ == 'event_msg' and kind == 'thread_settings_applied':
            ts = p.get('thread_settings') or {}
            if cur is not None:
                cur['threadSettings'].append(ts)
            else:
                # Codex 0.177.1 may emit this for a follow-up immediately
                # before that turn's task_started.
                pending_settings.append(ts)
        elif typ == 'token_usage_record':
            require(cur is not None, 'token_usage_record outside turn')
            cur['responses'].append({
                'model': p.get('model'),
                'turnId': p.get('turn_id'),
                'usage': p.get('usage') or {},
            })
        elif typ == 'response_item':
            require(cur is not None, 'response_item outside turn')
            item_type = p.get('type')
            if item_type == 'message':
                role = p.get('role')
                blocks = _message_blocks(p)
                text = ''.join(blocks)
                require(role in ('user', 'assistant', 'developer'),
                        'unexpected native message role: ' + str(role))
                cur['messageSequence'].append({'role': role, 'blocks': blocks})
                if role == 'user':
                    cur['userMessages'].append(text)
                    cur['userMessageBlocks'].append(blocks)
                elif role == 'assistant':
                    cur['assistantMessages'].append(text)
                else:
                    cur['developerMessages'].append(text)
                    cur['developerMessageBlocks'].append(blocks)
            elif item_type in ('function_call', 'custom_tool_call',
                               'local_shell_call', 'web_search_call'):
                cur['tools'].append(p.get('name') or item_type)
            elif item_type in ('reasoning', 'function_call_output',
                               'custom_tool_call_output'):
                pass
            else:
                raise Stop('unknown native response item: ' + str(item_type))
        elif typ == 'event_msg':
            if kind in ('token_count',):
                pass
            elif kind == 'item_completed':
                require(cur is not None, 'item_completed outside turn')
            else:
                raise Stop('unknown native event: ' + str(kind))
        elif typ == 'world_state':
            pass
        else:
            raise Stop('unknown native row type: ' + str(typ))
    require(cur is None, 'unfinished turn')
    require(not pending_settings, 'thread_settings_applied without a following turn')
    out = []
    for idx, t in enumerate(turns):
        require(len(t['contexts']) == 1, 'expected one turn_context per turn')
        require(len(t['threadSettings']) >= 1, 'missing thread_settings_applied')
        require(t['complete'] is not None, 'turn not complete')
        usage = [r['usage'] for r in t['responses']]
        totals = {k: sum(u.get(k, 0) or 0 for u in usage)
                  for k in ('input_tokens', 'cached_input_tokens', 'cache_write_input_tokens',
                            'output_tokens', 'reasoning_output_tokens', 'total_tokens')}
        reply = t['complete']['reply']
        out.append({
            'index': idx,
            'id': t['id'],
            'contexts': [{
                'model': c.get('model'), 'effort': c.get('effort'),
                'cwd': c.get('cwd'), 'turnId': c.get('turn_id'),
            } for c in t['contexts']],
            'threadSettings': [{
                'model': ts.get('model'), 'provider': ts.get('model_provider_id'),
                'effort': ts.get('reasoning_effort'),
            } for ts in t['threadSettings']],
            'responses': len(t['responses']),
            'responseModels': [r['model'] for r in t['responses']],
            'tokens': totals,
            'tools': t['tools'],
            'userMessages': list(t['userMessages']),
            'userMessageBlocks': [list(b) for b in t['userMessageBlocks']],
            'assistantMessages': list(t['assistantMessages']),
            'developerMessages': list(t['developerMessages']),
            'developerMessageBlocks': [list(b) for b in t['developerMessageBlocks']],
            'messageSequence': [{'role': m['role'], 'blocks': list(m['blocks'])}
                                for m in t['messageSequence']],
            'durationMs': t['complete']['durationMs'],
            'timeToFirstTokenMs': t['complete']['timeToFirstTokenMs'],
            'reply': reply,
            'replyDigest': digest_text(reply or ''),
        })
    return out


def native_observed(rows):
    meta_rows = [r['payload'] for r in rows if r.get('type') == 'session_meta']
    require(len(meta_rows) == 1, 'expected exactly one session_meta')
    meta = meta_rows[0]
    contexts = [r['payload'] for r in rows if r.get('type') == 'turn_context']
    settings = []
    for r in rows:
        p = r.get('payload') or {}
        if r.get('type') == 'event_msg' and p.get('type') == 'thread_settings_applied':
            ts = p.get('thread_settings') or {}
            settings.append({'model': ts.get('model'),
                             'model_provider_id': ts.get('model_provider_id'),
                             'reasoning_effort': ts.get('reasoning_effort')})
    models = [r['payload'].get('model') for r in rows if r.get('type') == 'token_usage_record']
    return {
        'session_meta': meta,
        'turn_contexts': contexts,
        'thread_settings': settings,
        'response_models': models,
    }


def last_total_tokens(rows):
    counts = [r['payload'] for r in rows
              if r.get('type') == 'event_msg'
              and (r.get('payload') or {}).get('type') == 'token_count']
    if not counts:
        return None
    info = counts[-1].get('info') or {}
    return info.get('total_token_usage')


def usage_summary(rows):
    turns = turns_from_rows(rows)
    totals = last_total_tokens(rows) or {}
    return {
        'responses': sum(t['responses'] for t in turns),
        'responseTokens': sum(t['tokens']['total_tokens'] for t in turns),
        'turns': len(turns),
        'toolCalls': sum(len(t['tools']) for t in turns),
        'totalTokenUsage': totals,
        'fee': None,
        'retriesObserved': 0,
    }


def parse_process_command(command: str):
    parts = shlex.split(command)
    require(bool(parts) and Path(parts[0]).name == 'codex', 'not a codex process')
    parsed = parse_cli_args(parts[1:])
    require(len(parsed['profileFlags']) == 1, 'process profile flag missing or duplicated')
    require(len(parsed['modelFlags']) == 1, 'process model flag missing or conflicting')
    require(not parsed['resumeLike'], 'process resume/fork not allowed')
    require(all(not c['protected'] for c in parsed['configs']),
            'process protected config override')
    return {
        'executable': parts[0],
        'profile': parsed['profileFlags'][0],
        'model': parsed['modelFlags'][0],
        'configs': parsed['configs'],
        'positionals': parsed['positionals'],
    }


class SafeRunRecord:
    """Exclusive, symlink-safe JSONL record writer under the real project root."""

    _DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def __init__(self, root: Path, runs_rel: Path, run_name: str):
        root = Path(root)
        require(root.is_absolute() and root.resolve() == root, 'unsafe project root')
        require(RUN_NAME_RE.fullmatch(run_name or ''), 'unsafe run name')
        parts = list(Path(runs_rel).parts)
        require(parts and not Path(runs_rel).is_absolute()
                and all(p not in ('', '.', '..') for p in parts),
                'unsafe runs path')
        self.root = root
        self.runs_rel = Path(*parts)
        self.run_name = run_name
        self.path = root / self.runs_rel / run_name / 'record.md'
        self.fh = None
        self._identities = []

        root_fd = None
        cur_fd = None
        run_fd = None
        try:
            try:
                root_fd = os.open(root, self._DIR_FLAGS)
            except OSError as exc:
                raise Stop('unsafe project root: ' + type(exc).__name__) from None
            st = os.fstat(root_fd)
            require(stat.S_ISDIR(st.st_mode), 'project root is not a directory')
            self._identities.append((root, (st.st_dev, st.st_ino)))
            cur_fd = root_fd
            root_fd = None
            for part in parts:
                try:
                    nxt = os.open(part, self._DIR_FLAGS, dir_fd=cur_fd)
                except FileNotFoundError:
                    try:
                        os.mkdir(part, 0o700, dir_fd=cur_fd)
                    except OSError as exc:
                        raise Stop('cannot create safe directory') from None
                    try:
                        nxt = os.open(part, self._DIR_FLAGS, dir_fd=cur_fd)
                    except OSError as exc:
                        raise Stop('directory component replaced: ' + part) from None
                except OSError as exc:
                    raise Stop('unsafe directory component: ' + part) from None
                st = os.fstat(nxt)
                require(stat.S_ISDIR(st.st_mode), 'unsafe directory component: ' + part)
                self._identities.append((root.joinpath(*parts[:len(self._identities)]),
                                         (st.st_dev, st.st_ino)))
                os.close(cur_fd)
                cur_fd = nxt
            try:
                os.mkdir(run_name, 0o700, dir_fd=cur_fd)
            except FileExistsError:
                raise Stop('run directory already exists') from None
            except OSError as exc:
                raise Stop('cannot create exclusive run directory') from None
            try:
                run_fd = os.open(run_name, self._DIR_FLAGS, dir_fd=cur_fd)
            except OSError as exc:
                raise Stop('run directory replaced') from None
            require(os.listdir(run_fd) == [], 'run directory is not empty')
            run_st = os.fstat(run_fd)
            self._run_identity = (run_st.st_dev, run_st.st_ino)
            try:
                record_fd = os.open(
                    'record.md', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600, dir_fd=run_fd)
            except FileExistsError:
                raise Stop('record.md already exists') from None
            except OSError as exc:
                raise Stop('cannot create exclusive record.md') from None
            rec_st = os.fstat(record_fd)
            require(stat.S_ISREG(rec_st.st_mode) and rec_st.st_nlink == 1,
                    'record.md is not a new regular file')
            self._record_identity = (rec_st.st_dev, rec_st.st_ino)
            self.fh = os.fdopen(record_fd, 'w', encoding='utf-8')
            self._verify()
        finally:
            if cur_fd is not None:
                os.close(cur_fd)
            if root_fd is not None:
                os.close(root_fd)
            if run_fd is not None:
                os.close(run_fd)

    def _verify(self):
        require(self.fh is not None and not self.fh.closed, 'record is closed')
        fd = None
        cur = None
        try:
            fd = os.open(self.root, self._DIR_FLAGS)
            st = os.fstat(fd)
            require((st.st_dev, st.st_ino) == self._identities[0][1], 'project root replaced')
            cur = fd
            fd = None
            for idx, part in enumerate(self.runs_rel.parts, start=1):
                nxt = os.open(part, self._DIR_FLAGS, dir_fd=cur)
                st = os.fstat(nxt)
                require((st.st_dev, st.st_ino) == self._identities[idx][1],
                        'directory replaced: ' + part)
                os.close(cur)
                cur = nxt
            run_fd = os.open(self.run_name, self._DIR_FLAGS, dir_fd=cur)
            st = os.fstat(run_fd)
            require((st.st_dev, st.st_ino) == self._run_identity, 'run directory replaced')
            require(os.listdir(run_fd) == ['record.md'], 'run directory contents changed')
            record_fd = os.open('record.md', os.O_RDONLY | os.O_NOFOLLOW, dir_fd=run_fd)
            try:
                st = os.fstat(record_fd)
                require((st.st_dev, st.st_ino) == self._record_identity,
                        'record.md replaced')
                require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1,
                        'record.md type changed')
            finally:
                os.close(record_fd)
            os.close(run_fd)
        finally:
            if cur is not None:
                os.close(cur)
            if fd is not None:
                os.close(fd)

    def write(self, row: dict):
        self._verify()
        self.fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        self.fh.flush()

    def close(self):
        if self.fh is not None and not self.fh.closed:
            self.fh.close()
