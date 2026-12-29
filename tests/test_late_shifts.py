"""Synthetic offer clauses. No participant addresses or files are needed."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import logistics
import roles


def read(body):
    return logistics.inspect(body,{})


class LateShift(unittest.TestCase):
    def test_independent_shift_edges_and_return_times(self):
        r=read('Some shifts start as early as 10:00am. Late shifts may end as late as 1:45am.\f'
               'Housing is about 1.5 miles from the workplace, a five minute bike ride or 22 minute walk.\n'
               'Company Provides Transportation: No')
        self.assertIn('10:00',str(r['lines'][5]))
        self.assertNotIn('10:00–01:45',str(r))
        for term in ['1.5 英里','2.41 公里','01:50','02:07','不能据此判断夜间路线安全','第 1、2 页']:
            self.assertIn(term,str(r['lines'][7]))
        self.assertEqual([(i['code'],i['pages']) for i in r['issues']],[('late_commute',[1,2])])
        self.assertIn('cleanup',r['question'][1])

    def test_night_vs_day_and_midnight_rollover(self):
        r=read('Evening shifts end at 11:55 p.m. The dorm is a 20-minute walk from work.')
        self.assertIn('次日 00:15',str(r))
        r=read('Shifts may end at 2:10 pm. Apartments are close by.')
        self.assertIn('14:10',str(r))
        self.assertFalse(r['issues'])
        r=read('Shifts finish at midnight. No public transportation.')
        self.assertIn('00:00',str(r))
        self.assertEqual(r['issues'][0]['code'],'late_commute')
        self.assertIn('公共交通',str(r))

    def test_nonwork_and_negative_statements(self):
        for clause in ('Groups may arrive at 1am. Office hours 8am to 11pm.',
                       'No shifts end at 1am.', 'The shuttle shifts begin at 1am.',
                       'The store closes at 2am.', 'Shifts will not end at midnight.',
                       'Some shifts may end at 27:91.'):
            self.assertNotIn(5,read(clause)['lines'],clause)
        for clause in ('The beach is a 10 minute walk from the company housing.',
                       'Housing is more than a 10 minute walk from work.',
                       'The dorm is a 5-10 minute walk from work.',
                       'Housing is not a 10 minute walk from the job site.'):
            r=read('Some shifts finish at midnight. '+clause)
            self.assertNotIn('00:10',str(r),clause)

    def test_do_not_choose_between_routes_or_times(self):
        for clause in ('Shifts may end as late as 2 am. Some shifts finish at 1 am. Housing is a 5 minute walk from work.',
                       'Shifts finish at 2am.\fDorm is a 5 minute walk from work.\fHousing is a 9 minute walk from work.'):
            r=read(clause)
            self.assertIn('多组',str(r))
            self.assertNotIn('02:05',str(r))

    def test_room_breakdown_and_housing_only_preference(self):
        text=('Gender Restrictions: Female only\nHousing: Three bedrooms in the house, '
              'with 2 people sharing a bedroom in two of the rooms and 4 people sharing the master bedroom. '
              'A total of 8 participants will share the housing. There is a full kitchen, washer and dryer.')
        r=read(text)
        for label in ['8 人合住','2 + 2 + 4','女性入住','完整厨房','洗衣机和烘干机']:
            self.assertIn(label,str(r['lines'][6]))
        r=read(text.replace('8 participants','7 participants'))
        self.assertNotIn('2 + 2 + 4',str(r))
        self.assertIn('待核',str(r))
        self.assertNotIn('女性',str(read('Housing: Near the workplace.\nGender Preference: Female')))
        self.assertNotIn('女性',str(read('Gender Restrictions: Female Only')))
        self.assertNotIn('完整厨房',str(read('Housing has no full kitchen and no washer and dryer.')))

    def test_mixed_ticket_counter_and_cleanup(self):
        r=roles.evaluate({'role':'Visitor Assistant'},
            'Ringing up sales on a cash register. Taking and checking tickets. Cleaning the lobby and auditorium.')
        self.assertEqual({x['code'] for x in r['activities'] if x['priority']=='primary'},{'ticket','clean','cashier'})
        self.assertIn('清洁',r['name'])
        r=roles.evaluate({'role':'Ticket checker'},'No cleaning the lobby. Scan tickets. Handle cash.')
        self.assertNotIn('清洁',r['name'])
