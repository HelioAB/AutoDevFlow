"""Local-only samples for r-09 check logic (no Orca, no network, no agents)."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continuity as c


def cfg(profile):
    t = c.TARGETS[profile]
    return {
        'profile': profile,
        'model': t['model'],
        'model_reasoning_effort': t['effort'],
        'model_provider': t['provider'],
        'model_catalog_json': '/tmp/catalog.json',
        'model_catalog_url': None,
        'providerKeys': [profile],
        'provider': {
            'name': profile,
            'base_url': t['baseUrl'],
            'env_key': t['envKey'],
            'wire_api': t['wireApi'],
        },
        'hasProfiles': False,
        'hasTopLevelModel': True,
        'configPath': '/tmp/' + profile + '.config.toml',
    }


def observed(profile, effort=None, model=None, provider=None, tui=None):
    t = c.TARGETS[profile]
    model = model or t['model']
    effort = effort or t['effort']
    return {
        'tui': tui if tui is not None else f'{t["model"]} {t["effort"]} · main · 01a2bbbb-0000-7000-8000-000000000001',
        'session_meta': {
            'id': '01a2bbbb-0000-7000-8000-000000000001',
            'cwd': str(c.ROOT), 'source': 'cli', 'thread_source': 'user',
            'model_provider': provider or profile, 'originator': 'codex-tui',
        },
        'turn_contexts': [{'model': model, 'effort': effort, 'cwd': str(c.ROOT)}],
        'thread_settings': [{
            'model': model, 'model_provider_id': provider or profile,
            'reasoning_effort': effort,
        }],
        'response_models': [model],
    }


class SourceClassificationTests(unittest.TestCase):
    def test_default_wrapper_and_profile_sources(self):
        res = c.evaluate(
            'ds', cfg('ds'), observed('ds'),
            final_args=['-p', 'ds', '-m', 'deepseek-flash'],
            caller_args=[], new_session=True,
        )
        self.assertEqual(res['sources'], {
            'profile': 'wrapper-forced', 'model': 'wrapper-injected',
            'effort': 'profile-default', 'route': 'profile-config',
        })
        self.assertEqual(res['callerExplicit'], {'model': False, 'effort': False})
        self.assertEqual(res['values']['model'], 'deepseek-flash')
        self.assertEqual(res['values']['effort'], 'high')

    def test_same_values_different_sources_are_not_conflated(self):
        default = c.evaluate(
            'glm', cfg('glm'), observed('glm'),
            final_args=['-p', 'glm', '-m', 'glm-5.3'], caller_args=[],
        )
        explicit = c.evaluate(
            'glm', cfg('glm'), observed('glm'),
            final_args=['-p', 'glm', '-m', 'glm-5.3', '-c', 'model_reasoning_effort="high"'],
            caller_args=['-m', 'glm-5.3', '-c', 'model_reasoning_effort="high"'],
        )
        self.assertEqual(default['values'], explicit['values'])
        self.assertNotEqual(default['sources'], explicit['sources'])
        self.assertEqual(default['sources']['model'], 'wrapper-injected')
        self.assertEqual(default['sources']['effort'], 'profile-default')
        self.assertEqual(explicit['sources']['model'], 'caller-explicit')
        self.assertEqual(explicit['sources']['effort'], 'caller-explicit')
        self.assertEqual(explicit['callerExplicit'], {'model': True, 'effort': True})
        # Equal observed values never become evidence of inheritance.
        for res in (default, explicit):
            self.assertNotIn('inherited', set(res['sources'].values()))
            self.assertNotIn('retained', res['sources'].values())

    def test_attached_and_long_flags(self):
        p = c.parse_cli_args(['--profile=ds', '-mdeepseek-flash',
                              '--config', 'model_reasoning_effort="high"'])
        self.assertEqual(p['profileFlags'], ['ds'])
        self.assertEqual(p['modelFlags'], ['deepseek-flash'])
        self.assertEqual(p['configs'][0]['values'], {'model_reasoning_effort': 'high'})
        p2 = c.parse_cli_args(['-c=model_reasoning_effort="high"'])
        self.assertEqual(p2['configs'][0]['values'], {'model_reasoning_effort': 'high'})

    def test_explicit_model_without_effort_leaves_effort_default(self):
        res = c.evaluate(
            'ds', cfg('ds'), observed('ds'),
            final_args=['-p', 'ds', '-m', 'deepseek-flash'],
            caller_args=['-m', 'deepseek-flash'],
        )
        self.assertEqual(res['sources']['model'], 'caller-explicit')
        self.assertEqual(res['sources']['effort'], 'profile-default')

    def test_resume_not_accepted_as_new_process_proof(self):
        with self.assertRaises(c.Stop):
            c.evaluate('ds', cfg('ds'), observed('ds'),
                       final_args=['-p', 'ds', '-m', 'deepseek-flash'],
                       caller_args=['resume', 'abc'], new_session=False)


class DriftRejectionTests(unittest.TestCase):
    def assertRejected(self, profile='ds', **overrides):
        cfg_ = overrides.pop('cfg', cfg(profile))
        obs = overrides.pop('obs', observed(profile))
        final_args = overrides.pop('final_args', ['-p', profile, '-m', c.TARGETS[profile]['model']])
        caller_args = overrides.pop('caller_args', [])
        with self.assertRaises(c.Stop):
            c.evaluate(profile, cfg_, obs, final_args, caller_args,
                       new_session=overrides.pop('new_session', True))

    def test_turn_context_effort_drift(self):
        self.assertRejected(obs=observed('ds', effort='low'))

    def test_thread_settings_effort_drift(self):
        obs = observed('ds')
        obs['thread_settings'][0]['reasoning_effort'] = 'medium'
        self.assertRejected(obs=obs)

    def test_response_model_drift(self):
        obs = observed('ds')
        obs['response_models'] = ['deepseek-v4-pro']
        self.assertRejected(obs=obs)

    def test_provider_drift(self):
        self.assertRejected(obs=observed('ds', provider='openai'))

    def test_tui_gpt_fallback(self):
        self.assertRejected(obs=observed('ds', tui='gpt-6.3-astra high'))

    def test_missing_turn_context(self):
        obs = observed('ds')
        obs['turn_contexts'] = []
        self.assertRejected(obs=obs)

    def test_default_argv_model_does_not_match_profile(self):
        self.assertRejected(final_args=['-p', 'ds', '-m', 'glm-5.3'])

    def test_explicit_argv_ignored_by_wrapper(self):
        self.assertRejected(final_args=['-p', 'ds', '-m', 'deepseek-flash'],
                            caller_args=['-m', 'deepseek-v4-pro'])

    def test_protected_config_override_in_final_argv(self):
        self.assertRejected(final_args=['-p', 'ds', '-m', 'deepseek-flash',
                                        '-c', 'model_provider="openai"'])

    def test_protected_config_override_from_caller(self):
        self.assertRejected(caller_args=['-c', 'model_providers.ds.base_url="https://evil.example"'])

    def test_caller_profile_override(self):
        self.assertRejected(caller_args=['-p', 'glm'])

    def test_profile_config_default_drift(self):
        bad = cfg('ds')
        bad['model_reasoning_effort'] = 'low'
        self.assertRejected(cfg=bad)

    def test_explicit_effort_not_matching_observed(self):
        self.assertRejected(
            final_args=['-p', 'ds', '-m', 'deepseek-flash', '-c', 'model_reasoning_effort="low"'],
            caller_args=['-c', 'model_reasoning_effort="low"'])


class ContinuityTests(unittest.TestCase):
    def snap(self, pid=100, uid='native-1', turns=1, effort='high'):
        return {
            'pid': pid, 'nativeSessionId': uid, 'turnCount': turns,
            'values': {'profile': 'ds', 'model': 'deepseek-flash', 'effort': effort,
                       'provider': 'ds', 'baseUrl': c.TARGETS['ds']['baseUrl']},
        }

    def test_same_process_same_session_one_more_turn(self):
        res = c.verify_continuation(self.snap(turns=1), self.snap(turns=2))
        self.assertTrue(res['retained'])
        self.assertEqual((res['turnsBefore'], res['turnsAfter']), (1, 2))

    def test_extra_observation_counts_do_not_count_as_value_change(self):
        a = self.snap(turns=1)
        b = self.snap(turns=2)
        a['values'] = dict(a['values'], turnContexts=1, responses=1)
        b['values'] = dict(b['values'], turnContexts=2, responses=2)
        res = c.verify_continuation(a, b)
        self.assertTrue(res['retained'])

    def test_pid_change_is_not_continuation(self):
        with self.assertRaises(c.Stop):
            c.verify_continuation(self.snap(), self.snap(pid=101, turns=2))

    def test_native_session_change_is_not_continuation(self):
        with self.assertRaises(c.Stop):
            c.verify_continuation(self.snap(), self.snap(uid='native-2', turns=2))

    def test_value_change_is_not_continuation(self):
        with self.assertRaises(c.Stop):
            c.verify_continuation(self.snap(), self.snap(turns=2, effort='low'))

    def test_turn_count_must_advance_by_one(self):
        with self.assertRaises(c.Stop):
            c.verify_continuation(self.snap(), self.snap(turns=3))

    def test_new_process_requires_new_pid_and_session(self):
        ok = c.verify_new_process({99}, {'native-old'}, 100, 'native-1', {}, 1)
        self.assertTrue(ok['cleanInitialHistory'])
        with self.assertRaises(c.Stop):
            c.verify_new_process({100}, {'native-old'}, 100, 'native-1', {}, 1)
        with self.assertRaises(c.Stop):
            c.verify_new_process({99}, {'native-1'}, 100, 'native-1', {}, 1)
        with self.assertRaises(c.Stop):
            c.verify_new_process({99}, {'native-old'}, 100, 'native-1',
                                 {'forked_from_id': 'native-old'}, 1)


class NativeRowsTests(unittest.TestCase):
    def rows(self, effort='high', model='deepseek-flash', provider='ds'):
        parent = 'turn-1'
        return [
            {'type': 'session_meta', 'payload': {
                'id': 'native-1', 'cwd': str(c.ROOT), 'source': 'cli',
                'model_provider': provider, 'originator': 'codex-tui',
                'thread_source': 'user'}},
            {'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': parent,
                                              'root_turn_id': parent, 'started_at': 1}},
            {'type': 'turn_context', 'payload': {'model': model, 'effort': effort,
                                                 'cwd': str(c.ROOT), 'turn_id': parent}},
            {'type': 'event_msg', 'payload': {'type': 'thread_settings_applied',
                'turn_settings': {}, 'thread_settings': {'model': model,
                    'model_provider_id': provider, 'reasoning_effort': effort}}},
            {'type': 'token_usage_record', 'payload': {'model': model, 'turn_id': parent,
                'usage': {'total_tokens': 10, 'input_tokens': 9, 'output_tokens': 1}}},
            {'type': 'event_msg', 'payload': {'type': 'task_complete', 'turn_id': parent,
                'root_turn_id': parent, 'duration_ms': 5,
                'last_agent_message': 'READY'}},
        ]

    def test_turn_parse_and_usage(self):
        rows = self.rows()
        turns = c.turns_from_rows(rows)
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]['id'], 'turn-1')
        self.assertEqual(turns[0]['responses'], 1)
        self.assertEqual(turns[0]['tokens']['total_tokens'], 10)
        self.assertEqual(turns[0]['reply'], 'READY')
        obs = c.native_observed(rows)
        obs['tui'] = 'deepseek-flash high · main · native-1'
        conf = cfg('ds')
        res = c.evaluate('ds', conf, obs, ['-p', 'ds', '-m', 'deepseek-flash'], [])
        self.assertEqual(res['values']['effort'], 'high')

    def test_native_drift_rejected_even_if_cmd_matches(self):
        rows = self.rows(effort='low')
        obs = c.native_observed(rows)
        obs['tui'] = 'deepseek-flash high · main · native-1'
        with self.assertRaises(c.Stop):
            c.evaluate('ds', cfg('ds'), obs, ['-p', 'ds', '-m', 'deepseek-flash'], [])

    def test_unfinished_turn_rejected(self):
        rows = self.rows()[:-1]
        with self.assertRaises(c.Stop):
            c.turns_from_rows(rows)

    def test_thread_settings_before_task_started_attaches_to_next_turn(self):
        rows = self.rows()
        # Simulate Codex 0.177.1 shape for turn 2: settings appear right after
        # the previous task_complete, before the next task_started.
        t2 = 'turn-2'
        rows += [
            {'type': 'event_msg', 'payload': {'type': 'thread_settings_applied',
                'thread_settings': {'model': 'deepseek-flash',
                    'model_provider_id': 'ds', 'reasoning_effort': 'high'}}},
            {'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': t2,
                                              'root_turn_id': t2, 'started_at': 2}},
            {'type': 'turn_context', 'payload': {'model': 'deepseek-flash', 'effort': 'high',
                                                 'cwd': str(c.ROOT), 'turn_id': t2}},
            {'type': 'token_usage_record', 'payload': {'model': 'deepseek-flash', 'turn_id': t2,
                'usage': {'total_tokens': 12, 'input_tokens': 10, 'output_tokens': 2}}},
            {'type': 'event_msg', 'payload': {'type': 'task_complete', 'turn_id': t2,
                'root_turn_id': t2, 'duration_ms': 6,
                'last_agent_message': 'READY'}},
        ]
        turns = c.turns_from_rows(rows)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[1]['threadSettings'][0]['effort'], 'high')
        self.assertEqual(turns[1]['id'], t2)
        obs = c.native_observed(rows)
        obs['tui'] = 'deepseek-flash high · main · native-1'
        res = c.evaluate('ds', cfg('ds'), obs, ['-p', 'ds', '-m', 'deepseek-flash'], [])
        self.assertEqual(res['values']['effort'], 'high')

    def test_dangling_thread_settings_rejected(self):
        rows = self.rows() + [{'type': 'event_msg', 'payload': {
            'type': 'thread_settings_applied', 'thread_settings': {'model': 'deepseek-flash'}}}]
        with self.assertRaises(c.Stop):
            c.turns_from_rows(rows)


if __name__ == '__main__':
    unittest.main()
