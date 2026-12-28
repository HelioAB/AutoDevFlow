"""Local-only samples for r-09 check logic (no Orca, no network, no agents)."""
from __future__ import annotations

import copy
import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continuity as c


def cfg(profile, effort='high'):
    t = c.TARGETS[profile]
    return {
        'profile': profile,
        'model': t['model'],
        'model_reasoning_effort': effort,
        'model_provider': t['provider'],
        'model_catalog_json': '/tmp/codex-switch/' + profile + '.json',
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
        'supportedEfforts': ['low', 'high', 'max'],
        'catalogError': None,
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


def native_rows(profile='ds', effort='high', model=None, provider=None):
    t = c.TARGETS[profile]
    model = model or t['model']
    provider = provider or profile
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
        {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
            'content': [{'text': c.READY_PROMPT}]}},
        {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
            'content': [{'text': c.READY_REPLY}]}},
        {'type': 'token_usage_record', 'payload': {'model': model, 'turn_id': parent,
            'usage': {'total_tokens': 10, 'input_tokens': 9, 'output_tokens': 1}}},
        {'type': 'event_msg', 'payload': {'type': 'task_complete', 'turn_id': parent,
            'root_turn_id': parent, 'duration_ms': 5,
            'last_agent_message': 'READY'}},
    ]


class PlanTests(unittest.TestCase):
    def test_default_matches_omits_optional_override(self):
        for profile in ('ds', 'glm'):
            plan = c.build_execution_plan(profile, cfg(profile), [])
            self.assertTrue(plan['defaultMatched'])
            self.assertIsNone(plan['defaultDifference'])
            self.assertEqual(plan['sources']['effort'], 'profile-default')
            self.assertEqual(plan['plannedCallerArgs'], [])
            self.assertEqual(plan['action']['kind'], 'omit-optional-override')
            self.assertNotIn('model_reasoning_effort', ' '.join(plan['expectedFinalArgs']))
            res = c.evaluate(
                profile, cfg(profile), observed(profile),
                final_args=['-p', profile, '-m', c.TARGETS[profile]['model']],
                caller_args=[])
            self.assertIsNone(res['defaultDifference'])
            self.assertEqual(res['sources']['effort'], 'profile-default')

    def test_default_max_adds_process_override_without_mutating_cfg(self):
        for profile in ('ds', 'glm'):
            bad = cfg(profile, effort='max')
            before = copy.deepcopy(bad)
            plan = c.build_execution_plan(profile, bad, [])
            self.assertEqual((bad, before), (before, before))
            self.assertEqual(plan['rawDefaults']['model_reasoning_effort'], 'max')
            self.assertEqual(plan['defaultDifference']['default'], 'max')
            self.assertEqual(plan['defaultDifference']['target'], 'high')
            self.assertEqual(plan['sources']['effort'], 'auto-override')
            self.assertEqual(plan['action']['kind'], 'add-effort-override')
            self.assertEqual(plan['plannedCallerArgs'],
                             ['-c', 'model_reasoning_effort="high"'])
            self.assertEqual(plan['expectedFinalArgs'],
                             ['-p', profile, '-m', c.TARGETS[profile]['model'],
                              '-c', 'model_reasoning_effort="high"'])
            res = c.evaluate(
                profile, bad, observed(profile),
                final_args=plan['expectedFinalArgs'], caller_args=[])
            self.assertEqual(res['values']['effort'], 'high')
            self.assertEqual(res['sources']['effort'], 'auto-override')
            self.assertEqual(res['rawDefaultEffort'], 'max')
            self.assertEqual(bad, before)

    def test_explicit_high_with_default_max_passes_same_plan(self):
        # Review regression: default max, explicit high, observed high was rejected.
        for profile in ('ds', 'glm'):
            bad = cfg(profile, effort='max')
            caller = ['-m', c.TARGETS[profile]['model'],
                      '-c', 'model_reasoning_effort="high"']
            final = ['-p', profile, *caller]
            plan = c.build_execution_plan(profile, bad, caller)
            self.assertEqual(plan['defaultDifference']['default'], 'max')
            self.assertEqual(plan['sources']['effort'], 'caller-explicit')
            self.assertEqual(plan['plannedCallerArgs'], caller)
            res = c.evaluate(profile, bad, observed(profile), final, caller, plan=plan)
            self.assertEqual(res['sources']['effort'], 'caller-explicit')
            self.assertEqual(res['values']['effort'], 'high')

    def test_bad_route_still_blocks_even_when_effort_differs(self):
        bad = cfg('glm', effort='max')
        bad['provider']['base_url'] = 'https://evil.example'
        with self.assertRaises(c.Stop):
            c.build_execution_plan('glm', bad, [])

    def test_bad_catalog_or_unsupported_target_blocks(self):
        bad = cfg('glm', effort='max')
        bad['catalogError'] = 'catalog missing'
        bad['supportedEfforts'] = []
        with self.assertRaises(c.Stop):
            c.build_execution_plan('glm', bad, [])
        bad = cfg('glm', effort='max')
        bad['supportedEfforts'] = ['low', 'max']
        with self.assertRaises(c.Stop):
            c.build_execution_plan('glm', bad, [])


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
        for res in (default, explicit):
            self.assertNotIn('inherited', set(res['sources'].values()))
            self.assertNotIn('retained', set(res['sources'].values()))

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

    def test_caller_wrong_effort_is_replaced_while_other_args_survive(self):
        caller = ['-m', 'glm-5.3', '-c', 'model_reasoning_effort="max"',
                  '-c', 'approval_policy="never"']
        plan = c.build_execution_plan('glm', cfg('glm', effort='max'), caller)
        self.assertEqual(plan['sources']['effort'], 'auto-override')
        self.assertIn('-c', plan['plannedCallerArgs'])
        self.assertIn('approval_policy="never"', ' '.join(plan['plannedCallerArgs']))
        self.assertNotIn('model_reasoning_effort="max"', ' '.join(plan['plannedCallerArgs']))
        self.assertIn('model_reasoning_effort="high"', ' '.join(plan['plannedCallerArgs']))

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
        return native_rows('ds', effort=effort, model=model, provider=provider)

    def test_turn_parse_and_usage(self):
        rows = self.rows()
        turns = c.turns_from_rows(rows)
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]['id'], 'turn-1')
        self.assertEqual(turns[0]['responses'], 1)
        self.assertEqual(turns[0]['tokens']['total_tokens'], 10)
        self.assertEqual(turns[0]['reply'], 'READY')
        self.assertEqual(turns[0]['userMessages'], [c.READY_PROMPT])
        self.assertEqual(turns[0]['assistantMessages'], ['READY'])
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
        t2 = 'turn-2'
        rows += [
            {'type': 'event_msg', 'payload': {'type': 'thread_settings_applied',
                'thread_settings': {'model': 'deepseek-flash',
                    'model_provider_id': 'ds', 'reasoning_effort': 'high'}}},
            {'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': t2,
                                              'root_turn_id': t2, 'started_at': 2}},
            {'type': 'turn_context', 'payload': {'model': 'deepseek-flash', 'effort': 'high',
                                                 'cwd': str(c.ROOT), 'turn_id': t2}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                'content': [{'text': c.FOLLOWUP_PROMPT}]}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                'content': [{'text': 'READY'}]}},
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

    def test_trailing_effort_drift_cannot_hide_later_input(self):
        base = self.rows()
        rows = base + [{'type': 'event_msg', 'payload': {
            'type': 'thread_settings_applied', 'thread_settings': {
                'model': c.TARGETS['ds']['model'], 'model_provider_id': 'ds',
                'reasoning_effort': 'max'}}}]
        with self.assertRaises(c.EffortDrift):
            c.verify_native_checkpoint('ds', rows, base, 1)
        rows.append({'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'user', 'content': [{'text': 'OTHER TASK'}]}})
        with self.assertRaisesRegex(c.Stop, 'native history changed'):
            c.verify_native_checkpoint('ds', rows, base, 1)

    def test_checkpoint_rejects_inserted_message_turn_and_inflight(self):
        base = self.rows()
        ok = c.verify_native_checkpoint('ds', base, base, 1)
        self.assertEqual(ok['turnCount'], 1)
        inserted = copy.deepcopy(base) + [{'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'user', 'content': [{'text': 'injected'}]}}]
        with self.assertRaises(c.Stop):
            c.verify_native_checkpoint('ds', inserted, base, 1)
        extra_turn = copy.deepcopy(base) + [
            {'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': 't2',
                                                'root_turn_id': 't2'}}]
        with self.assertRaises(c.Stop):
            c.verify_native_checkpoint('ds', extra_turn, base, 1)
        inflight = copy.deepcopy(base) + [
            {'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': 't2',
                                                'root_turn_id': 't2'}}]
        with self.assertRaises(c.Stop):
            c.verify_native_checkpoint('ds', inflight, [], 1)

    def test_turn_messages_accept_verified_startup_context_only(self):
        rows = self.rows()
        seq = [
            {'role': 'developer', 'blocks': [
                '<skills_instructions>\n## Skills\nsample\n</skills_instructions>',
                '<permissions instructions>\nrun sandbox\n</permissions instructions>',
                '<apps_instructions>\napps\n</apps_instructions>',
            ]},
            {'role': 'user', 'blocks': [
                f'# AGENTS.md instructions for {c.ROOT}\n\n<INSTRUCTIONS>\n'
                'same project instructions\n</INSTRUCTIONS>',
                f'<environment_context>\n  <cwd>{c.ROOT}</cwd>\n</environment_context>',
            ]},
            {'role': 'user', 'blocks': [c.READY_PROMPT]},
            {'role': 'assistant', 'blocks': [c.READY_REPLY]},
        ]
        turn = {'messageSequence': seq}
        self.assertEqual(c.validate_turn_messages(turn, 1)['assistantCount'], 1)

        bad = copy.deepcopy(seq)
        bad.insert(2, {'role': 'user', 'blocks': ['OTHER TASK']})
        with self.assertRaises(c.Stop):
            c.validate_turn_messages({'messageSequence': bad}, 1)

        bad = copy.deepcopy(seq)
        bad[1]['blocks'][0] += '\nOTHER TASK'
        with self.assertRaises(c.Stop):
            c.validate_turn_messages({'messageSequence': bad}, 1)

        bad = copy.deepcopy(seq)
        bad.insert(3, {'role': 'user', 'blocks': ['OTHER TASK']})
        with self.assertRaises(c.Stop):
            c.validate_turn_messages({'messageSequence': bad}, 1)

    def test_response_item_outside_turn_is_not_silently_dropped(self):
        rows = self.rows() + [{'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'user', 'content': [{'text': 'OTHER TASK'}]}}]
        with self.assertRaises(c.Stop):
            c.turns_from_rows(rows)

    def test_initial_native_checks_birth_empty_and_extra_content(self):
        rows = self.rows()[:1]
        rows[0]['payload']['timestamp'] = '2026-12-28T00:00:10Z'
        born = datetime.datetime.fromisoformat(
            '2026-12-28T00:00:10+00:00').timestamp()
        c.verify_initial_native('ds', rows, 'native-1',
                                min_birth_time=born - 1)
        with self.assertRaises(c.Stop):
            c.verify_initial_native('ds', rows, 'native-1',
                                    min_birth_time=born + 1)
        with self.assertRaises(c.Stop):
            c.verify_initial_native('ds', [], 'native-1')
        extra = copy.deepcopy(rows) + [{'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'user', 'content': [{'text': 'OTHER TASK'}]}}]
        with self.assertRaises(c.Stop):
            c.verify_initial_native('ds', extra, 'native-1')


class OrcaEvidenceTests(unittest.TestCase):
    def snap(self, entries, limited=False):
        return {'state': 'done', 'source': 'transcript', 'limited': limited,
                'entries': [{'role': r, 'text': t} for r, t in entries]}

    def test_transcript_requires_exact_ready_and_no_truncation(self):
        empty = self.snap([])
        self.assertEqual(c.validate_orca_transcript(empty, 0)['entries'], 0)
        working = copy.deepcopy(empty)
        working['state'] = 'working'
        with self.assertRaises(c.Stop):
            c.validate_orca_transcript(working, 0)
        extra = self.snap([('user', 'OTHER TASK')])
        with self.assertRaises(c.Stop):
            c.validate_orca_transcript(extra, 0)
        ok = self.snap([('user', c.READY_PROMPT), ('assistant', 'READY')])
        self.assertEqual(c.validate_orca_transcript(ok, 1)['limited'], False)
        wrong = self.snap([('user', c.READY_PROMPT), ('assistant', 'WRONG')])
        with self.assertRaises(c.Stop):
            c.validate_orca_transcript(wrong, 1)
        truncated = self.snap([('user', c.READY_PROMPT), ('assistant', 'READY … (truncated)')])
        with self.assertRaises(c.Stop):
            c.validate_orca_transcript(truncated, 1)
        limited = self.snap([('user', c.READY_PROMPT), ('assistant', 'READY')], limited=True)
        with self.assertRaises(c.Stop):
            c.validate_orca_transcript(limited, 1)
        missing_final = self.snap([('user', c.READY_PROMPT), ('assistant', 'READY'),
                                   ('user', c.FOLLOWUP_PROMPT)])
        with self.assertRaises(c.Stop):
            c.validate_orca_transcript(missing_final, 2)

    def test_send_receipt_requires_durable_acceptance(self):
        good = {'send': {
            'accepted': True, 'handle': 'term_1', 'bytesWritten': 12,
            'prompt': {
                'requestId': 'req-1', 'stages': ['input_accepted', 'turn_started'],
                'provider': 'codex', 'observation': 'observed',
                'processIncarnation': 'inc_1'}}}
        summary = c.validate_orca_send_receipt(good, 'term_1', 'inc_1', set())
        self.assertEqual(summary['requestId'], 'req-1')
        self.assertTrue(summary['handleMatch'])
        self.assertTrue(summary['incarnationMatch'])
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(good, 'term_1', 'inc_1', {'req-1'})
        bad = copy.deepcopy(good)
        bad['send']['accepted'] = False
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(bad, 'term_1', 'inc_1', set())
        no_prompt = {'send': {'accepted': True}}
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(no_prompt, 'term_1', 'inc_1', set())
        for field, value in (('handle', 'term_other'),):
            wrong = copy.deepcopy(good)
            wrong['send'][field] = value
            with self.assertRaises(c.Stop):
                c.validate_orca_send_receipt(wrong, 'term_1', 'inc_1', set())
        wrong = copy.deepcopy(good)
        wrong['send']['prompt']['processIncarnation'] = 'inc_other'
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(wrong, 'term_1', 'inc_1', set())
        missing = copy.deepcopy(good)
        missing['send']['prompt']['requestId'] = '  '
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(missing, 'term_1', 'inc_1', set())
        no_accept_stage = copy.deepcopy(good)
        no_accept_stage['send']['prompt']['stages'] = ['turn_started']
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(no_accept_stage, 'term_1', 'inc_1', set())
        legacy = {'send': {'accepted': True, 'prompt': {
            'requestId': 'unsupported-old-host', 'stages': ['input_accepted'],
            'provider': 'old-host', 'observation': 'unsupported',
            'processIncarnation': 'inc_1'}, 'handle': 'term_1'}}
        summary = c.validate_orca_send_receipt(legacy, 'term_1', 'inc_1', set())
        self.assertTrue(summary['providerReceiptLimited'])
        blocked = copy.deepcopy(good)
        blocked['send']['prompt']['observation'] = 'incarnation_replaced'
        with self.assertRaises(c.Stop):
            c.validate_orca_send_receipt(blocked, 'term_1', 'inc_1', set())


class SafeRecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='r09-safe-')).resolve()
        self.root = self.tmp / 'root'
        self.rel = Path('.changes/02_execution-variability/r-09/prototype/orca/runs')
        (self.root / '.changes/02_execution-variability/r-09/prototype/orca').mkdir(parents=True)
        self.runs = self.root / self.rel
        self.outside = self.tmp / 'outside'
        self.outside.mkdir()

    def test_symlink_escape_rejected_without_outside_write(self):
        self.runs.symlink_to(self.outside, target_is_directory=True)
        sentinel = self.outside / 'keep.txt'
        sentinel.write_text('unchanged')
        with self.assertRaises(c.Stop):
            c.SafeRunRecord(self.root, self.rel, 'r09-exclusive')
        self.assertEqual([p.name for p in self.outside.iterdir()], ['keep.txt'])
        self.assertEqual(sentinel.read_text(), 'unchanged')

    def test_exclusive_new_scene_and_no_overwrite(self):
        rec = c.SafeRunRecord(self.root, self.rel, 'r09-exclusive')
        rec.write({'event': 'one'})
        rec.close()
        path = self.runs / 'r09-exclusive' / 'record.md'
        self.assertEqual(path.read_text(), '{"event": "one"}\n')
        with self.assertRaises(c.Stop):
            c.SafeRunRecord(self.root, self.rel, 'r09-exclusive')
        self.assertEqual(path.read_text(), '{"event": "one"}\n')

    def test_out_of_bounds_run_name_rejected(self):
        with self.assertRaises(c.Stop):
            c.SafeRunRecord(self.root, self.rel, '../escape')
        self.assertFalse((self.tmp / 'escape').exists())

    def test_directory_replacement_detected_before_later_write(self):
        rec = c.SafeRunRecord(self.root, self.rel, 'r09-exclusive')
        rec.write({'event': 'one'})
        moved = self.runs.parent / 'moved-runs'
        self.runs.rename(moved)
        self.runs.mkdir()
        with self.assertRaises(c.Stop):
            rec.write({'event': 'two'})
        rec.close()
        self.assertEqual((moved / 'r09-exclusive' / 'record.md').read_text(),
                         '{"event": "one"}\n')
        self.assertFalse((self.runs / 'r09-exclusive').exists())


if __name__ == '__main__':
    unittest.main()
