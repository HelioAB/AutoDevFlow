"""Match a transcript to native turns and actual mailbox consumption."""
import json
from managed import ROOT, old, require
from materials import exact


def clean(text):
    require(not old.has_truncation_marker(text), 'truncated')


def notification(handle):
    return f'You have 1 orchestration message. Run `orca orchestration check --terminal {handle}`.'


def turns(rows):
    result = []
    current = None
    for row in rows:
        p = row['payload']
        kind = p.get('type')
        if row['type'] == 'event_msg' and kind == 'task_started':
            require(current is None and p['turn_id'] == p['root_turn_id'], 'shared turn')
            current = dict(id=p['turn_id'], items=[], contexts=[])
        elif row['type'] == 'event_msg' and kind == 'task_complete':
            require(current and current['id'] == p['turn_id'] == p['root_turn_id']
                    and current['contexts'] == [p['turn_id']], 'turn mismatch')
            current.update(reply=p['last_agent_message'], duration=p.get('duration_ms'))
            result.append(current)
            current = None
        elif row['type'] == 'turn_context':
            require(current, 'outside context')
            current['contexts'].append(p['turn_id'])
        elif row['type'] == 'response_item':
            require(current, 'inherited item')
            if kind != 'reasoning':
                current['items'].append(p)
        elif row['type'] == 'event_msg':
            require(kind not in ('turn_aborted', 'error', 'context_compacted'), 'abnormal')
        else:
            require(row['type'] in ('session_meta', 'token_usage_record', 'world_state'),
                    'unknown history')
    require(current is None and len({t['id'] for t in result}) == len(result), 'unfinished or reused')
    return result


def text(item, role):
    require(item['type'] == 'message' and item['role'] == role, 'message order')
    part, = item['content']
    clean(part['text'])
    return part['text']


def ready(snap, rows, forbidden):
    old.check_baseline(snap['entries'], snap['state'])
    require(snap['source'] == 'transcript', 'source')
    raw = json.dumps(rows, ensure_ascii=False)
    require(not any(v in raw for v in forbidden), 'prompt leak')
    turn, = turns(rows)
    *prefix, user, answer = turn['items']
    agents = f'# AGENTS.md instructions for {ROOT}\n\n<INSTRUCTIONS>\n' + (
        ROOT / 'AGENTS.md').read_text().rstrip() + '\n\n</INSTRUCTIONS>'
    developer, project = prefix
    require(developer['type'] == project['type'] == 'message'
            and developer['role'] == 'developer' and project['role'] == 'user', 'prefix')
    skills, permissions, apps = developer['content']
    instructions, env = project['content']
    require(instructions['text'] == agents and f'<cwd>{ROOT}</cwd>' in env['text'], 'project')
    for part, tag in zip((skills, permissions, apps, env),
                         ('skills_instructions', 'permissions instructions',
                          'apps_instructions', 'environment_context')):
        require(part['text'].startswith('<' + tag + '>')
                and part['text'].endswith('</' + tag + '>'), 'inherited history')
    require(text(user, 'user') == old.READY_USER and
            text(answer, 'assistant') == turn['reply'] == 'READY', 'initial prompt')
    return turn['id']


def progress(snap, baseline, handle):
    entries = snap['entries']
    require(snap['source'] == 'transcript' and snap['state'] in ('working', 'done')
            and entries[:len(baseline)] == baseline, 'baseline or state')
    delta = entries[len(baseline):]
    for item in delta:
        clean(item.get('text', ''))
    if not delta:
        return False
    require(delta[0]['role'] == 'user' and delta[0]['text'] == notification(handle)
            and sum(i['role'] == 'user' for i in delta) == 1, 'unexpected wake')
    return snap['state'] == 'done' and delta[-1]['role'] == 'assistant'


def tool(call, output, cmd):
    require(call['type'] == 'function_call' and call['name'] == 'exec_command'
            and output['type'] == 'function_call_output'
            and call['call_id'] == output['call_id'], 'tool chain')
    args = json.loads(call['arguments'])
    require(args.keys() <= {'cmd', 'workdir', 'yield_time_ms', 'max_output_tokens'}
            and args.get('workdir', str(ROOT)) == str(ROOT) and args['cmd'] == cmd, 'tool scope')
    clean(output['output'])
    header, data = output['output'].split('Output:\n', 1)
    require('Process exited with code 0\n' in header, 'tool failed')
    return data


def verify(turn, request, sender, handle, cmd, answer, a, c):
    items = turn['items']
    if items[0].get('role') == 'developer':
        skills = text(items[0], 'developer')
        require(skills.startswith('<skills_instructions>') and
                skills.endswith('</skills_instructions>') and a not in skills and c not in skills,
                'unexpected developer context')
        items = items[1:]
    user, *setup, check, mail, action, output, final = items
    # The Orca skill may be loaded before the worker opens its mailbox.
    allowed = [f'cat {ROOT.home()}/.agents/skills/orca-cli/SKILL.md',
               'echo "ORCA_CLI_COMMAND=$ORCA_CLI_COMMAND"; echo "ORCA_DEV_REPO_ROOT=$ORCA_DEV_REPO_ROOT"; echo "ORCA_TERMINAL_HANDLE=$ORCA_TERMINAL_HANDLE"',
               'orca skills get orca-cli']
    require(len(setup) % 2 == 0, 'skill pairs')
    for call, result in zip(setup[::2], setup[1::2]):
        name = json.loads(call['arguments'])['cmd']
        require(name in allowed, 'unexpected pre-mail command')
        allowed = allowed[allowed.index(name)+1:]
        data = tool(call, result, name)
        require(a not in data and c not in data, 'skill leak')
    require(text(user, 'user') == notification(handle), 'native wake')
    command = 'orca orchestration check --terminal ' + handle
    actual = json.loads(check['arguments'])['cmd']
    if actual in (command + ' --json', 'orca orchestration check --json --terminal ' + handle):
        body = json.loads(tool(check, mail, actual))
        expected_mail = dict(id=request['id'], type='dispatch', subject=request['subject'],
                             body=request['body'], **{'from': sender})
        require(body == dict(ok=True, result=dict(messages=[expected_mail])), 'wrong JSON mail')
    else:
        body = tool(check, mail, command)
        header = f"{request['id']} dispatch from {sender}\n  {request['subject']}\n  "
        require(body.rstrip('\n') == header + request['body'], 'wrong mail')
    data = tool(action, output, cmd)
    phase = request['phase']
    if phase == 'review':
        exact(data.encode(), a)
    else:
        require(not data.strip(), 'extra output')
    require(text(final, 'assistant') == turn['reply'] == answer, 'native answer')
    expected = {'impl': a + '\n' + c, 'review': a + '\nFIX', 'fix': 'FIX\n' + c}
    exact(answer.encode(), expected[phase])
