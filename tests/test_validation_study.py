"""Policy and failure-path tests without CUDA, model execution or Codex credits."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

import validation_study as v


def candidate(number, reduction=.2, passed=None):
    row = {'number': number, 'phase': 'search', 'failure': None,
           'directory': f'sessions/staged-01/attempt-{number:02d}',
           'source_hashes': {'models.py': 'hash'}, 'patch_sha256': 'patch',
           'quick': {'passed': True}, 'timing': {'eligible': True, 'reduction_fraction': reduction}}
    if passed is not None:
        row['quality'] = {'passed': passed, 'completed': 5, 'report': 'private/raw.json'}
    return row


def state(policy='staged'):
    return {'session': policy + '-01', 'policy': policy, 'phase': 'search', 'attempts': [],
            'deadline': 1000, 'repair_used': False, 'selected': None}


class FeedbackTests(unittest.TestCase):
    def test_staged_search_cannot_expose_quality_even_if_present(self):
        s = state()
        s['attempts'] = [candidate(1, passed=False)]
        visible = v.feedback_data(s, 100)
        self.assertNotIn('quality', visible['attempts'][0])
        self.assertNotIn('private', json.dumps(visible))

    def test_validation_transition_exposes_results_without_private_paths(self):
        s = state()
        s['phase'] = 'validation'
        s['attempts'] = [candidate(1, passed=False)]
        visible = v.feedback_data(s, 100)
        self.assertIs(visible['attempts'][0]['quality']['passed'], False)
        self.assertNotIn('report', visible['attempts'][0]['quality'])

    def test_frequent_search_receives_quality(self):
        s = state('frequent')
        s['attempts'] = [candidate(1, passed=True)]
        self.assertIs(v.feedback_data(s, 100)['attempts'][0]['quality']['passed'], True)

    def test_expired_clock_is_not_negative(self):
        self.assertEqual(v.feedback_data(state(), 1200)['remaining_seconds'], 0)


class SelectionTests(unittest.TestCase):
    def test_failed_and_numerically_invalid_candidates_are_never_ranked(self):
        good = candidate(3, .2)
        failed = candidate(1, .9)
        failed['failure'] = 'timeout'
        invalid = candidate(2, .8)
        invalid['quick']['passed'] = False
        self.assertEqual(v.ranked([failed, invalid, good]), [good])

    def test_tie_breaker_is_earlier_submission(self):
        self.assertEqual([a['number'] for a in v.ranked([candidate(3), candidate(1)])], [1, 3])

    def test_full_quality_is_required_for_selection(self):
        self.assertFalse(v.verified_quality(candidate(1)))
        self.assertFalse(v.verified_quality(candidate(1, passed=False)))
        self.assertTrue(v.verified_quality(candidate(1, passed=True)))

    def test_completed_quality_is_reused_without_evaluation(self):
        with patch.object(v, 'evaluate_process') as evaluate:
            self.assertTrue(v.full_quality(state(), candidate(1, passed=True), 10))
            evaluate.assert_not_called()

    def exercise(self, attempts, quality, repair=None, repair_used=False):
        s = state()
        s['attempts'] = attempts
        s['repair_used'] = repair_used

        def freeze(current, chosen):
            current['selected'] = chosen['number']

        def turn(current, plan, phase):
            self.assertEqual(phase, 'repair')
            self.assertIn('repair_target', current)
            current['attempts'].append(repair)
            return repair

        with patch.object(v, 'save'), patch.object(v, 'publish'), patch.object(v.shutil, 'copyfile'), \
                patch.object(v, 'full_quality', side_effect=quality) as q, \
                patch.object(v, 'freeze_selection', side_effect=freeze), \
                patch.object(v, 'candidate_turn', side_effect=turn) as t, patch.object(v, 'assess'):
            v.final_validation(s, {})
        return s, q, t

    def test_best_passing_candidate_is_frozen_without_repair(self):
        s, q, t = self.exercise([candidate(1, .2), candidate(2, .3)], [True])
        self.assertEqual(s['selected'], 2)
        t.assert_not_called()
        self.assertEqual(q.call_args.args[1]['number'], 2)

    def test_one_successful_repair_is_selected(self):
        s, q, t = self.exercise([candidate(1)], [False], repair=candidate(2, passed=True))
        self.assertEqual(s['selected'], 2)
        self.assertTrue(s['repair_used'])
        self.assertEqual(t.call_count, 1)

    def test_failed_repair_falls_back_to_saved_candidate(self):
        s, q, t = self.exercise([candidate(1, .3), candidate(2, .2)], [False, True],
                               repair=candidate(3, .1, passed=False))
        self.assertEqual(s['selected'], 2)
        self.assertEqual(t.call_count, 1)

    def test_exhausted_repair_slot_cannot_start_another_turn(self):
        s, q, t = self.exercise([candidate(1, .3), candidate(2, .2)], [False, True], repair_used=True)
        self.assertEqual(s['selected'], 2)
        t.assert_not_called()

    def test_no_eligible_candidate_is_a_failed_outcome(self):
        a = candidate(1)
        a['quick']['passed'] = False
        s, q, t = self.exercise([a], [])
        self.assertIsNone(s['selected'])
        q.assert_not_called()
        t.assert_not_called()

    def test_quality_timeout_does_not_select_an_unvalidated_candidate(self):
        with self.assertRaises(TimeoutError):
            self.exercise([candidate(1)], [TimeoutError('deadline')])


class DeadlineTests(unittest.TestCase):
    def evaluate(self, times, process=None):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'attempt/reports').mkdir(parents=True)
            a = {'number': 1, 'directory': 'attempt'}
            process = process or Mock()
            process.wait.return_value = 0
            with patch.object(v, 'HOME', root), patch.object(v, 'event'), patch.object(v, 'save'), \
                    patch.object(v.score_pilot, 'sandbox', return_value=['sandbox']), \
                    patch.object(v.score_pilot, 'codex_path', return_value='codex'), \
                    patch.object(v.subprocess, 'Popen', return_value=process) as popen, \
                    patch.object(v.study, 'stop_process') as stop, \
                    patch.object(v.time, 'time', side_effect=times):
                try:
                    v.evaluate_process(state(), a, 'numerical', 'validate_model.py', [], 101)
                except BaseException as error:
                    return error, a, popen.call_count, stop.call_count
            return None, a, popen.call_count, stop.call_count

    def test_expired_evaluation_cannot_launch(self):
        error, a, launches, stops = self.evaluate([102])
        self.assertIsInstance(error, TimeoutError)
        self.assertEqual(launches, 0)

    def test_result_after_deadline_is_not_accepted(self):
        error, a, launches, stops = self.evaluate([100, 100, 102, 102])
        self.assertIsInstance(error, TimeoutError)
        self.assertEqual(stops, 1)
        self.assertIn('after the phase deadline', a['evaluations'][0]['failure'])

    def test_running_evaluation_is_stopped_at_deadline(self):
        process = Mock()
        process.wait.side_effect = subprocess.TimeoutExpired('sandbox', 1)
        error, a, launches, stops = self.evaluate([100, 100, 101], process)
        self.assertIsInstance(error, TimeoutError)
        self.assertEqual(stops, 1)


class FrozenProcedureTests(unittest.TestCase):
    def test_status_does_not_acquire_the_active_experiment_lock(self):
        with patch.object(v.sys, 'argv', ['validation_study.py', 'status']), \
                patch.object(v, 'load', return_value={}), patch.object(v, 'verify_plan'), \
                patch.object(v, 'summarize') as summary, patch.object(v, 'locks') as locks:
            self.assertEqual(v.main(), 0)
            locks.assert_not_called()
            summary.assert_called_once_with({}, persist=False)

    def test_changed_procedure_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            f = root / 'task.md'
            f.write_text('first version', encoding='utf-8')
            plan = {'rules': copy.deepcopy(v.RULES), 'order': list(v.SESSIONS),
                    'procedure_sha256': {'task.md': v.sha(f)}, 'baseline_hashes': {'model': 'fixed'}}
            with patch.object(v, 'ROOT', root), patch.object(v, 'model_hashes', return_value={'model': 'fixed'}):
                v.verify_plan(plan)
                f.write_text('changed after freeze', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'procedure changed'):
                    v.verify_plan(plan)


class SessionLoopTests(unittest.TestCase):
    def run_simulation(self, policy, interrupt=False, cutoff=False):
        s = state(policy)
        s.update(status='ready', started=None, deadline=None, search_deadline=None, thread_id=None)
        seen_quality = []

        def turn(current, plan, phase):
            if interrupt:
                raise KeyboardInterrupt
            if cutoff and current['attempts']:
                raise TimeoutError('search deadline')
            a = candidate(len(current['attempts']) + 1, .1 + .02 * (len(current['attempts']) + 1))
            current['attempts'].append(a)
            return a

        def assess(current, attempt, deadline, quality=False):
            seen_quality.append(quality)
            if quality:
                attempt['quality'] = {'passed': True, 'completed': 110, 'report': 'private'}

        def quality(current, attempt, deadline):
            attempt['quality'] = {'passed': True, 'completed': 120, 'report': 'private'}
            return True

        def freeze(current, chosen):
            current['selected'] = {'attempt': chosen['number']}
            current['status'] = 'complete'

        plan = {'baseline_hashes': {'models.py': 'h', 'fastdvdnet.py': 'h'}}
        with patch.object(v, 'load', return_value=s), patch.object(v, 'check'), \
                patch.object(v, 'checkout_unchanged'), patch.object(v, 'sha', return_value='h'), \
                patch.object(v.score_pilot, 'checked_inputs'), patch.object(v, 'save'), \
                patch.object(v, 'event'), patch.object(v, 'publish'), \
                patch.object(v.time, 'time', return_value=100), \
                patch.object(v, 'candidate_turn', side_effect=turn), \
                patch.object(v, 'assess', side_effect=assess), \
                patch.object(v, 'full_quality', side_effect=quality) as full, \
                patch.object(v, 'freeze_selection', side_effect=freeze):
            if interrupt:
                with self.assertRaises(KeyboardInterrupt):
                    v.run_one(s['session'], plan)
            else:
                v.run_one(s['session'], plan)
        return s, seen_quality, full.call_count

    def test_staged_search_automatically_transitions_after_four_revisions(self):
        s, quality_flags, full_calls = self.run_simulation('staged')
        self.assertEqual(quality_flags, [False] * 4)
        self.assertEqual(full_calls, 1)
        self.assertEqual(s['selected']['attempt'], 4)
        self.assertEqual(s['deadline'] - s['started'], 45 * 60)

    def test_frequent_search_requests_full_quality_each_revision(self):
        s, quality_flags, full_calls = self.run_simulation('frequent')
        self.assertEqual(quality_flags, [True] * 4)
        self.assertEqual(s['status'], 'complete')

    def test_search_cutoff_keeps_the_original_total_deadline(self):
        s, quality_flags, full_calls = self.run_simulation('staged', cutoff=True)
        self.assertEqual(len(s['attempts']), 1)
        self.assertEqual(s['selected']['attempt'], 1)
        self.assertEqual(s['deadline'], 2800)

    def test_operator_interrupt_propagates_and_preserves_the_clock(self):
        s, quality_flags, full_calls = self.run_simulation('staged', interrupt=True)
        self.assertEqual(s['status'], 'interrupted')
        self.assertEqual(s['deadline'], 2800)
        self.assertEqual(full_calls, 0)


if __name__ == '__main__':
    unittest.main()
