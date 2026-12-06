"""Checks that experiment switches preserve requirements and survive recovery."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chinatravel.personalization import trip_recovery as recovery


class SupplementProtocolTests(unittest.TestCase):
    def test_initial_ablation_keeps_common_time_and_candidate_limits(self):
        spec = {'items': []}
        with TemporaryDirectory() as tmp, \
             patch.object(recovery, 'normalize_saved_spec', side_effect=lambda s: s), \
             patch.object(recovery, 'save'), \
             patch.object(recovery, 'run_trip_plan', return_value={'state':'complete'}) as run:
            recovery.run_trip_with_recovery(spec, Path(tmp), None, None,
                model=False, seconds=24, candidates=15, quality_seconds=30,
                improve_meals=False, extend_search=False, search_deadline=100)
        self.assertIs(run.call_args.args[0], spec)
        self.assertEqual(run.call_args.kwargs, dict(model=False,seconds=24,candidates=15,
            quality_seconds=30,search_deadline=100,improve_meals=False,extend_search=False))

    def test_recovery_does_not_reenable_extended_search(self):
        spec={'items':[]}
        failure={'state':'no_verified_candidate','message':'No candidate'}
        with TemporaryDirectory() as tmp, \
             patch.object(recovery,'normalize_saved_spec',side_effect=lambda s:s), \
             patch.object(recovery,'save'), \
             patch.object(recovery,'perf_counter',return_value=0), \
             patch.object(recovery,'_proposals',return_value=[(spec,None,'retry',True)]), \
             patch.object(recovery,'run_trip_plan',side_effect=[failure,{'state':'complete','message':'ok','candidate_count':1}]) as run:
            recovery.run_trip_with_recovery(spec,Path(tmp),None,None,
                quality_seconds=0,extend_search=False,search_deadline=60,candidates=15)
        self.assertEqual(run.call_count,2)
        self.assertTrue(all(not c.kwargs['extend_search'] for c in run.call_args_list))
        self.assertTrue(all(c.kwargs['quality_seconds']==0 for c in run.call_args_list))
        self.assertTrue(all(c.kwargs['search_deadline']==60 for c in run.call_args_list))

    def test_defaults_keep_both_modules_enabled(self):
        with TemporaryDirectory() as tmp, \
             patch.object(recovery,'normalize_saved_spec',side_effect=lambda s:s), \
             patch.object(recovery,'save'), \
             patch.object(recovery,'run_trip_plan',return_value={'state':'complete'}) as run:
            recovery.run_trip_with_recovery({'items':[]},Path(tmp),None,None)
        self.assertTrue(run.call_args.kwargs['improve_meals'])
        self.assertTrue(run.call_args.kwargs['extend_search'])

if __name__=='__main__': unittest.main()
