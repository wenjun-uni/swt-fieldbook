"""Budgeted handoff: low-volume console, full report, no network or fake claims."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'
sys.path.insert(0,str(SCRIPTS))
import analyze_offer
import economy
import logistics

DEMO="""Employer: Coastal Foods
Position: Grocery store clerk
Location: East Falmouth, MA
Work dates  June 7, 2027 through August 29, 2027 (12 weeks)
Average Hours/Week: 32
Pay Rate: USD 17
Tipped Position: No
During the initial two weeks of training you should expect 15–20 hours per week.
Housing is typically between $125-175 per week per person.
Most housing requires a deposit of one or two weeks’ rent due upon arrival.
Estimated weekly cost: USD 150
"""

class Economy(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.src=self.root/'example.txt'
        self.src.write_text(DEMO,encoding='utf8')
    def run_cli(self,*args):
        return subprocess.run([sys.executable,'-B',str(SCRIPTS/'analyze_offer.py'),str(self.src),
                               '--economy',*args],capture_output=True,text=True,encoding='utf8')
    def test_cli(self):
        out=self.root/'result'
        self.assertNotEqual(self.run_cli().returncode,0)
        self.assertNotEqual(self.run_cli('--online','--out',out).returncode,0)
        self.assertFalse(out.exists())
        first=self.run_cli('--out',out)
        self.assertEqual(first.returncode,0,first.stderr)
        r=json.loads(first.stdout)
        self.assertFalse(r['network'])
        self.assertEqual(r['sections'],15)
        self.assertLessEqual(len(first.stdout.strip()),economy.LIMIT)
        self.assertIn('12.0',(out/r['html']).read_text(encoding='utf8'))
        brief=(out/r['brief']).read_text(encoding='utf8')
        for wage in ('$17/小时','$544.00','$255.00–$340.00','$250.00–$525.00'):
            self.assertIn(wage,brief)
        self.assertNotIn('During the initial',brief)
        self.assertNotEqual(self.run_cli('--out',out).returncode,0)
        self.assertEqual(brief,(out/r['brief']).read_text(encoding='utf8'))
    def test_branches(self):
        x=analyze_offer.create(self.src,{'assumptions':{'weeks':12}})
        cash=x['report']['crossCheck']['earlyCash']
        self.assertEqual(cash['trainingAfterWeeklyRent'],[80,215])
        self.assertEqual(cash['trainingTotal'],[510,680])
        self.assertEqual(cash['postTrainingHoursToAverage'],[34.4,35.4])
        self.assertEqual(cash['ifRegularHoursAfterTraining'],[5950,6120])
        x['report']['crossCheck']['warnings']=['a'*12000]*8
        x['report']['crossCheck']['cases']*=200
        compact=economy.compact(x)
        self.assertIn('pay',compact['omitted'])
        self.assertEqual(compact['warningCount'],8)
        self.assertLessEqual(len(economy.encode(compact)),economy.LIMIT)
    def test_exercise(self):
        self.src.write_text('FICTIONAL TRAINING OFFER\n'+DEMO,encoding='utf8')
        with patch('history.compare',wraps=analyze_offer.history.compare) as archive, \
                patch('investigate.plan',wraps=analyze_offer.investigate.plan) as plan:
            x=analyze_offer.create(self.src,online=True)
            self.assertTrue(x['report']['run']['training'])
            for fn in (archive,plan):
                self.assertFalse(fn.call_args.kwargs['online'])
    def test_shuttle(self):
        end='Closing shifts end at 10:15 pm.\f'
        last='The last free staff shuttle leaves the gallery for staff housing at 9:40 pm.'
        x=logistics.inspect(end+last,{})
        self.assertEqual(x['shuttle'],dict(end='22:15',last='21:40',minutes=-35,pages=[1,2]))
        self.assertTrue(any(i['code']=='missed_shuttle' for i in x['issues']))
        for change in ('The last airport bus to staff housing departs at 8 pm.',
                       last.replace('for staff housing','from staff housing'),
                       last+' '+last.replace('9:40','9:20'), last.replace('9:40 pm','1:00 am')):
            self.assertIsNone(logistics.inspect(end+change,{})['shuttle'])
