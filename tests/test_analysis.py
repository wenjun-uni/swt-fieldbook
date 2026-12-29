"""Integration with public references. No network, real applicants or saved user inputs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer as review
import market

TEXT="""Work and Travel USA
Employer: Example Heights
Position: Lifeguard
Location: Sandusky, OH
Hourly Wage: $15
Eligible for Tips: No
Estimated weekly wages including tips: $448
Estimated average number of hours per week: 32
Estimated minimum number of hours per week: 25
Estimated maximum number of hours per week: 50
Pay provided bi-weekly
\fMust swim 200 yards. Standing for entire shift.
Length of job training: One week
Hours per week during training period: 25
\fDifferent wage during training period: No
Swim 200 meters. Out of pocket expense of roughly $75.
Housing Deposit: No
Housing Cost Deducted from Paychecks: Yes
Cost per Week: $84
"""
PLAN=dict(weeks=12,food=80,transport=0,other=25,upfront=2500,arrival=100,gear=75,departure=100,
          travel=0,pct=10,firstPayDay=21,payPeriod=2,low=25,high=40,target=1000)


class Report(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.p=Path(d.name)/'synthetic.txt'
        self.p.write_text(TEXT,encoding='utf-8')

    def test_just_an_attachment(self):
        obj=review.create(self.p)
        r=obj['report']
        self.assertEqual(15,len(r['sections']))
        self.assertEqual([],r['sections'][2]['rows'])
        self.assertEqual({'weekly_mismatch','swim_distance'},{v['code'] for v in obj['issues']})
        self.assertIsNone(r['finance']['base']['net'])
        self.assertEqual('$3,765.00',r['sections'][8]['rows'][1][-1])
        self.assertEqual(3,len(r['sections'][13]['rows']))
        self.assertIn('$75',''.join(r['sections'][3]['lines']))
        self.assertEqual('$3,285.00',r['sections'][12]['rows'][1][1])
        self.assertNotIn('text',obj)

    def test_full(self):
        r=review.create(self.p,{'assumptions':PLAN,'profile':{'late':False,'loss':100,'car':False}})['report']
        self.assertEqual(46.5,r['finance']['base']['net'])
        self.assertEqual(2990,r['finance']['base']['reserve'])
        self.assertEqual(31.69,r['finance']['thresholds']['breakEven'])
        self.assertIn('−$270.30',r['sections'][0]['lines'][0])
        self.assertIn('晚班',''.join(r['sections'][0]['lines']))
        self.assertIn('超过上限',''.join(r['sections'][0]['lines']))
        self.assertEqual('−$439.50',next(row[1] for row in r['sections'][12]['rows'] if '缩短' in row[0]))

    def test_history(self):
        r=review.create(self.p,{'fields':{'employer':'Cedar Point a Six Flags Park'},'pages':{'employer':[1]}})['report']
        self.assertEqual(['$472.50','$525.00','$448.00','$448.00'],[row[4].split(' · ')[0] for row in r['sections'][2]['rows']])
        self.assertIn('逐页提取文字相同',''.join(r['sections'][2]['lines']))

    def test_partial_or_image(self):
        self.p.write_text('')
        r=review.create(self.p)
        self.assertEqual(r['status'],'unreadable')
        self.assertFalse(r['report']['sections'][2]['rows'])
        self.assertIn('人工复核',''.join(r['report']['sections'][0]['lines']))
        r=review.create(self.p,{'fields':{'role':'Front Desk Agent','rate':16,'rent':140,'hours':32}})['report']
        self.assertEqual('$372.00',r['sections'][8]['rows'][1][2])
        self.assertIn('前台',r['sections'][13]['rows'][1][1])

    def test_dont_pass_on_personal_or_untrusted_text(self):
        self.p.write_text('Employer: fake@example.net\nPosition: Clerk\nRandom secret 456123789\n')
        r=review.create(self.p,{'notes':[{'section':1,'ref':'测试','fact':'</script><script>alert(123)</script>'}]})
        html=review.render(r['report'])
        self.assertNotIn('fake@example.net',html)
        self.assertNotIn('456123789',html)
        self.assertNotIn('<script>alert',html)
        self.assertNotIn('__REPORT_DATA__',html)

    def test_context_checks(self):
        source=dict(title='测试',section=8,fact='示意',url='javascript:void(0)',date='2026-01-12')
        for ctx in [{'foreign':1},{'assumptions':{'pct':105}},{'sources':[source]},
                    {'budget':{'cash':0},'assumptions':{'cash':1}},{'fields':{'hours':None},'pages':{'hours':[10]}}]:
            with self.assertRaises(ValueError):
                review.create(self.p,ctx)
        r=review.create(self.p,{'sources':[dict(source,url='https://example.org/')],'fields':{'rate':None}})
        self.assertEqual(r['report']['sections'][7]['links'][-1]['url'],'https://example.org/')
        self.assertIsNone(r['report']['finance']['base']['weeklyGross'])

    def test_other_training_wage_and_dates(self):
        r=review.create(self.p,{'fields':{'trainingRate':10},'budget':PLAN,
            'windows':{'break':['2028-05-01','2028-05-25'],'program':['2028-06-01','2028-07-01']}})
        self.assertIsNone(r['report']['finance']['base']['net'])
        self.assertIn('没有交集',''.join(r['report']['sections'][0]['lines']))

    def test_paid_fares_keep_county_options(self):
        m=market.query('AK','Juneau',days=5,rides=2)
        self.assertEqual('02110',m['可能的县，多个时请手选'][0][0])

    def test_command_never_overwrites(self):
        dst=self.p.parent/'case'
        cmd=[sys.executable,'-B',str(Path(review.__file__)),str(self.p),'--out',str(dst)]
        obj=json.loads(subprocess.check_output(cmd))
        self.assertEqual(15,len(obj['report']['sections']))
        self.assertTrue((dst/'report.html').exists())
        retry=subprocess.run(cmd,capture_output=True)
        self.assertNotEqual(retry.returncode,0)
        self.assertIn('已存在',retry.stderr.decode('utf-8'))

    def test_catalogue_does_not_refer_to_nonexistent_pages(self):
        import re
        fingerprints=market.read('historical_checks')['pdfs']
        for record in market.read('employers'):
            if not record.get('sha256'):
                continue
            total=fingerprints[record['sha256']]['count']
            for page in re.findall(r'(?:p\.|–)([0-9]+)',record['pages']):
                self.assertLessEqual(int(page),total,record['id'])

    def test_unit_not_dorm_bed(self):
        self.p.write_text(TEXT.replace('Cost per Week: $84','Rent: $399/week per room'))
        result=review.create(self.p)
        self.assertIsNone(result['fields']['rent'])
        self.assertIn('per_room',[i['code'] for i in result['issues']])
        self.assertIsNone(result['report']['finance']['base']['net'])

    def test_town_description_is_not_outdoor_work(self):
        self.p.write_text('Job Title: Front Desk Agent\nLocal activities: Enjoy the outdoors and warm weather.\n')
        r=review.create(self.p)['report']
        self.assertNotIn('户外工作',''.join(r['sections'][3]['lines']))
        self.assertNotIn('天气、客流',''.join(r['sections'][4]['lines']))

    def test_custom_questions(self):
        questions=[['住宿部门','周租是按人还是整房？','Is the rent per person or for the room?'],
                   ['雇主','何时收到第一笔工资？','When do I receive the first payment?'],
                   ['主管','多久复训一次？','How often is refresher training required?']]
        r=review.create(self.p,{'questions':questions})['report']
        self.assertEqual(questions,r['sections'][13]['rows'])
        with self.assertRaises(ValueError):
            review.create(self.p,{'questions':questions[:2]})

    def test_exact_file_link_even_when_title_differs(self):
        import hashlib
        from unittest.mock import patch
        import offer_reader
        row=next(row.copy() for row in market.read('employers') if row['role']=='Lifeguard' and row['employer'].startswith('Cedar Point') and row['year']==2026)
        pdf=self.p.with_suffix('.pdf')
        pdf.write_bytes(b'synthetic PDF fixture')
        row['sha256']=hashlib.sha256(pdf.read_bytes()).hexdigest()
        old=offer_reader._data
        with patch('offer_reader._pages',return_value=(['Position: Lifeguard (Summer batch)\nHourly Wage: $18'],[])), \
             patch('offer_reader._data',side_effect=lambda k:[row] if k=='employers' else old(k)):
            obj=review.create(pdf)
            self.assertEqual(4,len(obj['report']['sections'][2]['rows']))
            self.assertEqual(18,obj['fields']['rate'])
            self.assertIsNone(obj['fields']['rent'])
            pdf.write_bytes(b'synthetic PDF fixture changed')
            self.assertFalse(review.create(pdf)['report']['sections'][2]['rows'])
