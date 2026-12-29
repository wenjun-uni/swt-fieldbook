"""Only invented fixtures. No attachment, employer or personally identifying data required."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import analyze_offer
import market


class Review(unittest.TestCase):
    def read(self,text,ctx=None):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'offer.txt'
            file.write_text(text,encoding='utf-8')
            return analyze_offer.create(file,ctx)

    def test_boundary(self):
        a=self.read('Job title: Greenhouse Assistant\nAverage hours/week: >32\nHourly wage: $14.50\nRent: $98/week\nSecurity deposit: $200\nUniform Cost: $96')
        r=a['report']
        self.assertIsNone(a['fields']['hours'])
        self.assertNotIn('hours',r['data'])
        self.assertIsNone(r['finance']['base']['net'])
        self.assertEqual('>32 h',r['review']['hoursText'])
        self.assertEqual(366,r['review']['examples'][0]['afterRent'])
        self.assertIn('$396.00',' '.join(r['sections'][8]['lines']))
        self.assertNotIn('gear',r['data'])
        self.assertEqual('$4,392.00',r['sections'][8]['rows'][0][-1])

    def test_separate_schedule(self):
        a=self.read('Job Title: Tennis attendant\nHourly wage: $16\nAverage hours/week: >30\n7 hours per day, 5 days per week\nTips can be $2-$4 per hour')
        review=a['report']['review']
        self.assertEqual(480,review['examples'][0]['gross'])
        self.assertEqual(560,review['scheduleExample']['gross'])
        self.assertIn('tipRange',[t['key'] for t in a['terms']])
        self.assertNotIn('hours',a['report']['data'])

    def test_unknown_room_no_rate(self):
        a=self.read('Job Title: Booth helper\nHourly wage: $20 including tips\nAverage hours/week: <40\nRent: $500/month per room')
        self.assertFalse(a['report']['review']['examples'])
        self.assertNotIn('rent',a['report']['data'])
        self.assertIsNone(a['report']['finance']['base']['net'])

    def test_full_program_not_weekly_minimum(self):
        a=self.read('Applicants must be at least 19 years old.\nYou will average at least 30 hours per week for the season.\nOvertime is often available.\fOvertime available: No\nOvertime Rate: $22.5')
        self.assertEqual((19,30,None,None,22.5),tuple(a['fields'][k] for k in ('minimumAge','seasonAverageMinimum','guaranteed','overtimeAvailable','overtimeRate')))
        self.assertEqual([1,2],next(i for i in a['issues'] if i['code']=='conflict_overtimeAvailable')['pages'])
        self.assertIn('19 岁',a['report']['sections'][0]['lines'][0])

    def test_sponsor_first(self):
        for duty in ('Operate a forklift','Clean meat slicers','Use a circular saw','Drive a company van','Operate and maintain chain saws'):
            with self.subTest(duty=duty):
                r=self.read('Job Title: Helper\nDuties: '+duty)['report']
                self.assertIn('Sponsor',r['sections'][0]['lines'][0])
                self.assertEqual('项目 Sponsor',r['sections'][13]['rows'][0][0])
                self.assertIn('第 1 页',r['review']['checks'][0])

    def test_negatives_and_tourism(self):
        for duty in ('Do not operate a forklift','Never use a chain saw','No operating circular saws',
                     'Drive a personal car to work','Local activities: Guests can drive a boat'):
            with self.subTest(duty=duty):
                a=self.read('Position: Snack bar clerk\n'+duty)
                self.assertNotIn('task_review',[i['code'] for i in a['issues']])

    def test_review_and_override(self):
        a=self.read('Job title: Clerk\nAverage hours/week: >35\nHourly wage: $18',{'fields':{'hours':None},'pages':{'hours':[1]},'assumptions':{'hours':25}})
        self.assertEqual('演算假设',a['report']['review']['origins']['hours'])
        self.assertFalse(a['report']['review']['hoursText'])
        self.assertEqual(450,a['report']['review']['examples'][0]['gross'])
        self.assertEqual('>',a['terms'][0]['op'])

    def test_employer_scope(self):
        f='Location: Wisconsin Dells, WI\nEmployer: Example Lake Park\nPosition: Ticket clerk'
        r=self.read(f)['report']
        text=' '.join(r['sections'][7]['lines'])
        self.assertNotIn('IRH',text)
        self.assertIn('Columbia County',text)
        self.assertNotIn('food',r['data'])
        for name,expect in [('Olympus Restaurant',False),('Mt Olympus Resort',True)]:
            prices=market.query('WI','Wisconsin Dells',name)['地方价格例子']
            self.assertEqual(expect,any('IRH' in x['item'] for x in prices))

    def test_preserve_movement_ambiguity(self):
        a=self.read('Duties: Moving company vans.\fEmployees who move out of housing early may be required to resign.\nEmployees may forfeit their deposit.')
        self.assertTrue({'task_review','housing_job'}<={x['code'] for x in a['issues']})
        self.assertIsNone(a['fields']['deposit'])
        self.assertIn('refundRisk',[t['key'] for t in a['terms']])
        self.assertIn('不能直接等同于驾驶',''.join(a['report']['sections'][3]['lines']))

    def test_non_driving_tasks(self):
        a=self.read('Job title: Detailer\nDuties: Clean cars. Maintain golf carts. Move carts of laundry.')
        self.assertNotIn('task_review',[i['code'] for i in a['issues']])

    def test_place_variants(self):
        def rows(city):
            return market.query('OH',city)['可能的县，多个时请手选']
        self.assertTrue(rows('Put-in-Bay'))
        self.assertEqual(rows('Put-in-Bay'),rows('Put In Bay'))

    def test_rotation_requires_assignment_evidence(self):
        def codes(t):
            return [x['code'] for x in self.read(t)['issues']]
        self.assertIn('multiple_sites',codes('Crew may rotate between the two locations.'))
        self.assertNotIn('multiple_sites',codes('We have two properties. Employees do not rotate between the two locations.'))
        self.assertNotIn('task_review',codes('Take the park shuttle to the lake on your days off.'))
