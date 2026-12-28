"""r-09 configuration-continuity checks.

Pure classification/validation logic plus small native-record helpers.  The
module never reads credentials or the process environment; it only inspects
non-sensitive configuration fields, command arguments and native rollout
records.  Live Orca I/O lives in probe.py.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import tomllib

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


class Stop(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Stop(reason)


def digest_text(text: str):
    raw = text.encode('utf-8')
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}


def snapshot_profile_config(profile: str, home: Path | None = None):
    """Read only whitelisted non-sensitive fields, reporting drift instead of raising."""
    target = TARGETS[profile]
    base = home or HOME_CODEX
    path = base / (profile + '.config.toml')
    raw = tomllib.loads(path.read_text())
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
    }
    try:
        validate_profile_config(profile, cfg)
        cfg['matchesTarget'] = True
        cfg['drift'] = None
    except Stop as exc:
        cfg['matchesTarget'] = False
        cfg['drift'] = str(exc)
    return cfg


def load_profile_config(profile: str, home: Path | None = None):
    """Strict loader used for the profile being probed."""
    cfg = snapshot_profile_config(profile, home=home)
    validate_profile_config(profile, cfg)
    return cfg


def validate_profile_config(profile: str, cfg: dict):
    target = TARGETS[profile]
    require(cfg.get('profile') == profile, profile + ': profile name drift')
    require(cfg.get('model') == target['model'], profile + ': default model drift')
    require(cfg.get('model_reasoning_effort') == target['effort'],
            profile + ': default effort drift')
    require(cfg.get('model_provider') == profile, profile + ': provider drift')
    require(cfg.get('providerKeys') == [profile], profile + ': unexpected providers')
    conn = cfg.get('provider') or {}
    require(conn.get('name') == profile, profile + ': provider name drift')
    require(conn.get('base_url') == target['baseUrl'], profile + ': base_url drift')
    require(conn.get('env_key') == target['envKey'], profile + ': env_key drift')
    require(conn.get('wire_api') == target['wireApi'], profile + ': wire_api drift')
    require(cfg.get('hasProfiles') is False, profile + ': unexpected profiles table')
    require(cfg.get('model_catalog_url') is None, profile + ': catalog url drift')
    return {
        'profile': profile,
        'model': cfg['model'],
        'effort': cfg['model_reasoning_effort'],
        'provider': cfg['model_provider'],
        'baseUrl': conn['base_url'],
        'wireApi': conn['wire_api'],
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


def classify_sources(final_args, caller_args, cfg, new_session=True):
    """Classify where each effective setting came from.

    caller_args: arguments the caller asked the managed entry to pass (no
    executable).  final_args: actual Codex argv after the wrapper (also no
    executable).  The classification is independent of whether values match.
    """
    target = TARGETS[cfg['profile']]
    caller = parse_cli_args(caller_args)
    final = parse_cli_args(final_args)
    require(not caller['profileFlags'], 'caller profile override refused')
    require(all(not c['protected'] for c in caller['configs']),
            'caller protected config override refused')
    require(all(not c['protected'] for c in final['configs']),
            'final argv contains protected config override')
    require(final['profileFlags'] == [cfg['profile']], 'final -p profile missing or conflicting')
    require(not final['resumeLike'], 'resume/fork not allowed for new-process proof')
    require(not caller['resumeLike'], 'caller resume/fork not allowed for new-process proof')
    require('gpt' not in ' '.join(final_args).lower(), 'GPT fallback in argv')

    cm = [v for v in caller['modelFlags']] + _explicit_model_from_configs(caller['configs'])
    fm = list(final['modelFlags']) + _explicit_model_from_configs(final['configs'])
    require(len(set(fm)) <= 1, 'conflicting final model flags')
    if cm:
        require(len(set(cm)) == 1, 'conflicting caller model flags')
        require(fm == [cm[0]], 'caller model flag not effective in final argv')
        model_source = 'caller-explicit'
    elif fm:
        require(new_session, 'wrapper only injects model for a new session')
        require(fm == [cfg['model']], 'wrapper model injection differs from profile model')
        model_source = 'wrapper-injected'
    else:
        # Resume/fork (not covered by r-09 live proof) falls back to profile default.
        model_source = 'profile-default'

    ce = _effort_overrides(caller['configs'])
    fe = _effort_overrides(final['configs'])
    require(len(set(ce)) <= 1, 'conflicting caller effort flags')
    if ce:
        require(fe == [ce[0]], 'caller effort flag not effective in final argv')
        effort_source = 'caller-explicit'
    elif fe:
        raise Stop('unexpected wrapper effort injection')
    else:
        effort_source = 'profile-default'

    require(final['modelFlags'] == ([] if not fm else [fm[0]]), 'duplicate or extra model flags')
    values = {
        'profile': cfg['profile'],
        'model': fm[0] if fm else cfg['model'],
        'effort': fe[0] if fe else cfg['model_reasoning_effort'],
        'provider': cfg['model_provider'],
        'baseUrl': cfg['provider']['base_url'],
    }
    sources = {
        'profile': 'wrapper-forced',
        'model': model_source,
        'effort': effort_source,
        'route': 'profile-config',
    }
    require(values['profile'] == target['profile'], 'profile value drift')
    require(values['model'] == target['model'], 'model value drift')
    require(values['effort'] == target['effort'], 'effort value drift')
    require(values['provider'] == target['provider'], 'provider value drift')
    require(values['baseUrl'] == target['baseUrl'], 'base_url value drift')
    return {'values': values, 'sources': sources,
            'callerExplicit': {'model': bool(cm), 'effort': bool(ce)}}


def validate_observed(profile: str, observed: dict, require_turns=True):
    """Validate observed runtime evidence against the target profile."""
    target = TARGETS[profile]
    tui = observed.get('tui') or ''
    require(f"{target['model']} {target['effort']}" in tui, 'TUI model/effort mismatch')
    require('gpt' not in tui.lower(), 'TUI GPT fallback')
    meta = observed.get('session_meta') or {}
    require(meta.get('model_provider') == profile, 'native provider drift')
    if 'cwd' in meta:
        require(Path(meta['cwd']).resolve() == ROOT.resolve(), 'native cwd drift')
    if 'source' in meta:
        require(meta.get('source') == 'cli', 'native source drift')
    if 'thread_source' in meta:
        require(meta.get('thread_source') == 'user', 'native thread_source drift')
    if 'originator' in meta:
        require(meta.get('originator') == 'codex-tui', 'native originator drift')
    require(not meta.get('forked_from_id'), 'native session is forked')
    contexts = observed.get('turn_contexts') or []
    if require_turns:
        require(bool(contexts), 'missing turn_context')
    for ctx in contexts:
        require(ctx.get('model') == target['model'], 'turn_context model drift')
        require(ctx.get('effort') == target['effort'], 'turn_context effort drift')
        if 'cwd' in ctx:
            require(Path(ctx['cwd']).resolve() == ROOT.resolve(), 'turn_context cwd drift')
    settings = observed.get('thread_settings') or []
    if require_turns:
        require(bool(settings), 'missing thread_settings_applied')
    for ts in settings:
        require(ts.get('model') == target['model'], 'thread_settings model drift')
        require(ts.get('model_provider_id') == profile, 'thread_settings provider drift')
        require(ts.get('reasoning_effort') == target['effort'],
                'thread_settings effort drift')
    for model in observed.get('response_models') or []:
        require(model == target['model'], 'response model drift')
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
             require_turns=True):
    """Full source + observed-value evaluation; raises Stop on any drift."""
    target = TARGETS[profile]
    validate_profile_config(profile, cfg)
    source_info = classify_sources(final_args, caller_args, cfg, new_session=new_session)
    values = validate_observed(profile, observed, require_turns=require_turns)
    require(values['model'] == source_info['values']['model'], 'process/observed model mismatch')
    require(values['effort'] == source_info['values']['effort'], 'process/observed effort mismatch')
    require(values['provider'] == source_info['values']['provider'],
            'process/observed provider mismatch')
    require(values['baseUrl'] == source_info['values']['baseUrl'],
            'process/observed base_url mismatch')
    return {'profile': profile, 'target': target, 'values': values,
            'sources': source_info['sources'], 'callerExplicit': source_info['callerExplicit']}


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
                # Codex 0.177.1 emits thread_settings_applied for a follow-up
                # turn immediately before that turn's task_started.
                pending_settings.append(ts)
        elif typ == 'token_usage_record':
            require(cur is not None, 'token_usage_record outside turn')
            cur['responses'].append({
                'model': p.get('model'),
                'turnId': p.get('turn_id'),
                'usage': p.get('usage') or {},
            })
        elif typ == 'response_item':
            if cur is not None and p.get('type') in ('function_call', 'custom_tool_call',
                                                     'local_shell_call', 'web_search_call'):
                cur['tools'].append(p.get('name') or p.get('type'))
        elif typ in ('world_state', 'response_item', 'event_msg', 'token_usage_record'):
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


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_process_command(command: str):
    parts = shlex.split(command)
    require(bool(parts) and Path(parts[0]).name == 'codex', 'not a codex process')
    parsed = parse_cli_args(parts[1:])
    require(parsed['profileFlags'] == parsed['profileFlags'][:1] and parsed['profileFlags'],
            'process profile flag missing or duplicated')
    require(len(set(parsed['modelFlags'])) == 1, 'process model flag missing or conflicting')
    return {
        'executable': parts[0],
        'profile': parsed['profileFlags'][0],
        'model': parsed['modelFlags'][0],
        'configs': parsed['configs'],
        'positionals': parsed['positionals'],
    }
