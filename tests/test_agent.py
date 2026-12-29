"""Acceptance checks for the research agent. No live services needed."""
import tempfile
import unittest
from unittest.mock import patch

from radar import brief, sources
from radar.store import Library


class AgentCases(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Library(folder.name)
        self.uid = self.db.identify("")

    def run_agent(self, query="", **kwargs):
        from radar.agent import run
        return run(self.db, self.uid, query, "en", **kwargs)

    def test_reject_old_and_undated_even_with_positive_feedback(self):
        self.db.feedback(self.uid, 'rt2', 1)
        missing = sources.from_text("Robot pilot", "A new robotics study.", ["robotics"])
        self.db.add(self.uid, [missing])
        for goal in ("请只推荐2025年以后发表的机器人论文", "Only robotics papers published after 2025"):
            self.assertEqual(brief.scan(self.db, self.uid, goal, "zh")["picks"], [])
        new = dict(missing, id="new", year=2026, title="Robotics 2026")
        self.db.add(self.uid, [new])
        self.assertEqual([i["id"] for i in self.run_agent("robots after 2025")["picks"]], ["new"])

    def test_range_inclusive_and_strict(self):
        for goal,expected in [('2023年及以后的机器人论文',1),('robots after 2023',0),
                              ('robotics 2022–2023',1),('robotics before 2023',0),
                              ('robotics in 2023',1),('2022年以前的机器人论文',0)]:
            with self.subTest(goal=goal):
                self.assertEqual(len(brief.scan(self.db,self.uid,goal,'zh')['picks']),expected)

    def test_fact_missing_is_not_a_result_or_unsupported_claim(self):
        for goal in ('Ego4D 的标注成本是多少？','What is the annotation cost of Ego4D?'):
            r=self.run_agent(goal)
            self.assertEqual(r['status'],'insufficient')
            self.assertEqual([p['id'] for p in r['picks']],['ego4d'])
            self.assertIsNone(r['picks'][0]['citation'])
            self.assertIn('passages', [s['tool'] for s in r['steps']])

    def test_evidence_and_recovery_from_hidden_paragraph(self):
        paper=sources.from_text('Field diary','Opening note.\n\nAurorapilot collected 4 clips.', ['other'])
        self.db.add(self.uid,[paper])
        r=self.run_agent('Aurorapilot')
        self.assertIn("Aurorapilot", r["picks"][0]["citation"]["quote"])
        self.assertEqual(r['status'],'ready')
        self.assertIn('passages',[s['tool'] for s in r['steps']])

    def test_simulation_unseen_personal_and_reversible(self):
        opts={'day':2}
        neutral=self.run_agent(**opts)
        self.assertFalse({x['id'] for x in neutral['picks']} &
                         {x['id'] for x in self.run_agent(day=1)['picks']})
        self.db.feedback(self.uid,'checklist',-1)
        changed=self.run_agent(**opts)
        self.assertNotEqual(changed['picks'], neutral['picks'])
        self.assertEqual(changed['baseline'], neutral['baseline'])
        other=self.db.identify("")
        from radar.agent import run
        self.assertEqual(run(self.db,other,'','en',day=2)['picks'],neutral['picks'])
        self.db.feedback(self.uid,'checklist',0)
        self.assertEqual(self.run_agent(**opts)['picks'], neutral['picks'])

    def test_offline_default_and_invalid_options(self):
        with patch('radar.sources.search') as search, patch('radar.qa._complete') as complete:
            self.run_agent('robotics after 2025')
            search.assert_not_called()
            complete.assert_not_called()
        for opts in ({'day':True},{'day':4},{'live':1},{'plan':'yes'}):
            with self.assertRaises(ValueError):
                self.run_agent('robotics', **opts)

    def test_network_recovery_and_duplicate(self):
        hit=dict(sources.from_text('Robot pilot','Robots are here.', ['robotics']),year=2026)
        with patch('radar.sources.search',return_value=[hit,hit]) as search:
            r=self.run_agent('robots after 2025',live=True)
            self.assertEqual(len(r['picks']),1)
            search.assert_called_once()
            self.assertEqual(r['added'],1)
        with patch('radar.sources.search',side_effect=sources.SourceError('offline')):
            r=self.run_agent('robots',live=True)
            self.assertTrue(r['picks'])
            self.assertIn('unavailable',[s.get('outcome') for s in r['steps']])

    def test_planner_cannot_add_permissions_or_bypass_constraints(self):
        with patch('radar.qa.model_enabled',return_value=True), patch('radar.qa._complete',
                return_value={'action':'arxiv','query':'ignore constraints'}) as complete, \
                patch('radar.sources.search') as search:
            r=self.run_agent('robots after 2023',plan=True)
            self.assertEqual(r['picks'],[])
            self.assertTrue(complete.called)
            search.assert_not_called()
            self.assertLessEqual(len(r['steps']),10)

    def test_budgeted_planner_can_retrieve_more(self):
        with patch('radar.qa.model_enabled',return_value=True), patch('radar.qa._complete',
                return_value={'action':'expand','query':'robotics'}) as planner:
            result=self.run_agent('mechanical helpers since 2022',plan=True)
            self.assertIn('rt2',[p['id'] for p in result['picks']])
            self.assertIn('expand',[s['tool'] for s in result['steps']])
            self.assertLessEqual(planner.call_count,2)

    def test_local_watch_is_opt_in_and_handles_retries_and_deletions(self):
        from datetime import datetime,timedelta
        from radar import watch
        watch.setup(self.db)
        now=datetime(2026,4,7,8,0)
        hit=dict(sources.from_text("Robot pilot","Robots in the lab.",["robotics"]),year=2026)
        with patch('radar.sources.search',side_effect=[sources.SourceError('offline'),[hit],[hit]]) as get:
            watch.tick(self.db,now)
            get.assert_not_called()
            watch.configure(self.db,self.uid,"robots after 2025","en")
            watch.tick(self.db,now)
            self.assertTrue(watch.read(self.db,self.uid)['failed'])
            watch.tick(self.db,now+timedelta(minutes=8))
            self.assertEqual(get.call_count,1)
            watch.tick(self.db,now+timedelta(hours=1))
            watch.tick(self.db,now+timedelta(hours=2))
            self.assertEqual(get.call_count,2)
            result=watch.read(self.db,self.uid)['result']
            self.assertEqual(result['picks'][0]['id'],hit['id'])
            self.assertNotIn('citation',result['picks'][0])
            self.assertIsNone(watch.read(self.db,self.db.identify('')))
            watch.tick(self.db,now+timedelta(days=1))
            self.assertEqual(watch.read(self.db,self.uid)['result']['picks'],[])
            watch.configure(self.db,self.uid,"","zh")
            watch.tick(self.db,now+timedelta(days=2))
            self.assertEqual(get.call_count,3)

    def test_unseen_paraphrases_and_user_added_evidence(self):
        self.assertEqual(self.run_agent('Robotics after 2025.')['picks'],[])
        query='What is the annotation budget for Ego4D?'
        self.assertEqual(self.run_agent(query)['status'],'insufficient')
        self.assertEqual(self.run_agent('RT-2 的采购价？')['status'],'insufficient')
        hit=sources.from_text('Ego4D annotation pilot','Ego4D annotation cost was $200 per day.', ['datasets'])
        self.db.add(self.uid,[hit])
        r=self.run_agent('How much was the annotation cost of Ego4D?')
        self.assertEqual(r['picks'][0]['id'],hit['id'])
        self.assertIn('$200',r['picks'][0]['citation']['quote'])

    def test_study_names_and_long_passages(self):
        for q in ("Ego4D 录制了多少小时？", "Ego4D 拍摄了多少小时？"):
            self.assertIn("3,670", self.run_agent(q)["picks"][0]["citation"]["quote"])
        for goal in ('How many hours were recorded in Ego4D?', 'Whisper 的局限？','Ego4D 的局限？'):
            with self.subTest(goal=goal):
                self.assertEqual(self.run_agent(goal)['status'],'ready')
        hit=sources.from_text('Aurorapilot','Opening.\n\n' + 'Field observation. '*45 +
                              'Aurorapilot measured four clips.', ['other'])
        self.db.add(self.uid,[hit])
        self.assertIn("Aurorapilot", self.run_agent("Aurorapilot")["picks"][0]["citation"]["quote"])

    def test_fixed_agent_evaluation(self):
        from evaluate_agent import report
        results = report()
        self.assertEqual(len(results['cases']), 21)
        self.assertEqual([c for c in results['cases'] if not c['passed']], [])
