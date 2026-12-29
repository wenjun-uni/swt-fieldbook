"""Synthetic action extraction cases. No access to applicant files or network."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import roles


def read(text, title='Team Member'):
    return roles.evaluate({'role':title},text)


def codes(result):
    return {t['code']:t['status'] for t in result['activities']}


class RoleCases(unittest.TestCase):
    def test_multiple_jobs_on_one_assignment(self):
        result=read('Employee perks: Visitors can take photos.\fDuties: Take pictures of guests. '
                    'Rotate between cashier, photo preparation and sales. '
                    'Lift up to 30 pounds and stand for 7–9 hours. Uniform cost is deducted from payroll.',
                    'Imaging Sales Associate')
        self.assertEqual(set(codes(result)),{'shoot','print','cashier','sales'})
        self.assertTrue(all(t['pages']==[2] for t in result['activities']))
        text=''.join(result['signals'][4])
        self.assertIn('7–9',text)
        self.assertIn('30 磅',text)
        self.assertNotIn('扣租',str(result))
        self.assertIn('sales targets',result['question'][1])

    def test_no_title_uses_actions(self):
        for activity,category in [('Feed horses','动物'),('Award prizes','游戏'),('Lead museum tours','导览'),
                                  ('Tie up boats','码头'),('Scoop ice cream','食品'),('Scan tickets','售验票'),
                                  ('Mow lawns','场地'),('Direct traffic','停车'),('Carry luggage','行李'),
                                  ('Rent out bicycles','租借'),('Perform in shows','表演')]:
            with self.subTest(activity=activity):
                result=read(activity,'')
                self.assertEqual(result['basis'],'duties')
                self.assertIn(category,result['name'])

    def test_non_duties(self):
        result=read('Company Description:\nLead tours. Sell souvenirs.\nDuties: Scan tickets.\n'
                    'On days off, you can rent kayaks.\nLocal attractions:\nTake photos and feed horses.')
        self.assertEqual(codes(result),{'ticket':'listed'})

    def test_reverse_form(self):
        result=read('MA\nState:\nTake photos. Sell tickets.\nCompany Description:\n'
                    'Lead walking tours.\nJob Description:')
        self.assertEqual(codes(result),{'guide':'listed'})

    def test_negation_condition_and_missing(self):
        result=read('You will not handle cash. May be asked to fold towels. No sales required. No lifting 50 lbs.')
        self.assertEqual(codes(result),{'cashier':'excluded','sales':'excluded','linen':'conditional'})
        self.assertEqual(result['basis'],'unknown')
        self.assertNotIn('50 磅',str(result))
        self.assertEqual(read('', 'Photographer')['activities'],[])

    def test_conflict_and_private_details(self):
        result=read('Contact applicant@example.invalid. No cash handling.\fProcess payments.')
        self.assertEqual(codes(result),{'cashier':'conflict'})
        self.assertEqual(result['activities'][0]['pages'],[1,2])
        self.assertNotIn('example.invalid',str(result))

    def test_mixed_hotel_work(self):
        result=read('Answer incoming phone calls. Clean guest\nrooms. Fold towels. Lift fifty pounds.'
                    '\fLifting & transporting up to 25/30/50/100 pounds.', 'Front Desk Agent')
        self.assertEqual(set(codes(result)),{'phone','rooms','linen'})
        self.assertIn('前台',result['question'][0])
        self.assertIn('多个重量',str(result))

    def test_rent_not_uniform(self):
        self.assertNotIn('扣租',str(read('Housing provided. Uniform fees deducted directly from your paycheck.')))
        self.assertIn('扣租',str(read('Rent will be deducted from payroll.')))

    def test_unknown_product_role_and_all_fields_after_values(self):
        result=read('VT\nState:\nVisitors can take pictures and enjoy tours.\nHost Company Description:\n'
                    'Seasonal Helper\nPosition Title:\n\fMain Responsibilities:\n'
                    'Greet and welcome guests\nAssist with customer selections of local teas and tea tastings\n'
                    'Complete sales with the use of a cash register.\nAssist with inventory\n'
                    'Maintain cleanliness of work stations\nPosition Description:\n\f'
                    'Must be able to stand for long periods of time; Work outdoors; Use cleaning and sanitation\n'
                    'products; Lifting and transporting up to 20/30/50 pounds\nPhysical Demands:\n'
                    'Strong math skills and ability to work with American currency.\n'
                    'Resolve customer complaints\nRequired Duties:', '')
        self.assertEqual(result['basis'],'duties')
        self.assertEqual(set(codes(result)),{'welcome','advice','demo','cashier','stock','clean','complaints'})
        self.assertFalse('酒类' in str(result))
        for word in ['长时间站立','户外工作','清洁剂','20/30/50 磅','找零']:
            self.assertIn(word,str(result['signals'][4]))

    def test_alcohol_demonstration_separate_from_authorization(self):
        result=read('Main Responsibilities:\nAssist with wine tastings. Do not pour wine.')
        self.assertEqual(codes(result),{'demo':'listed','alcohol':'excluded'})
        self.assertIn('check IDs', result['question'][1])
        self.assertIn('核验年龄', result['question'][0])
        result=read('Company Description:\nAssist with wine tastings.\nMain Responsibilities:\n'
                    'Demonstrate products and may handle cash. Do not work outdoors. No cleaning chemicals.')
        self.assertEqual(codes(result),{'demo':'listed','cashier':'conditional'})
        for word in ['酒类','核验年龄','户外工作','清洁剂']:
            self.assertNotIn(word,str(result))

    def test_direct_action_not_sales_target(self):
        result=read('Take pictures of guests. No sales quotas. No cash handling experience needed.')
        self.assertEqual(codes(result),{'shoot':'listed'})
        result=read('Cash handling: No. Sell souvenirs. No sales targets.')
        self.assertEqual(codes(result),{'sales':'listed','cashier':'excluded'})

    def test_explicitly_unspecified_actions(self):
        result=read('Company description:\nVisitors can buy products. Visitors can take photos.\n'
                    'Job Description:\nOther duties as assigned.')
        self.assertEqual(result['basis'],'unknown')
        self.assertFalse(result['activities'])

    def test_gerunds_still_keep_negation_and_modal_qualifiers(self):
        for task,code in [('Making ice cream','foodcraft'),('Preparing coffee','cafe'),('Giving tours','guide'),
                          ('Issuing tickets','ticket'),('Caring for animals','animal'),('Fitting helmets','rental'),
                          ('Checking out equipment','rental'),('Mopping floors','clean'),('Setting up events','event')]:
            with self.subTest(task=task):
                self.assertEqual(codes(read(task)),{code:'listed'})
                self.assertEqual(codes(read('Not responsible for '+task)),{code:'excluded'})
                self.assertEqual(codes(read('May assist with '+task)),{code:'conditional'})

    def test_negated_criteria_are_not_requirements(self):
        result=read('No pre-employment drug screen. CPR not required. No work outdoors. '
                    'You are not required to stand for long periods. No cleaning chemicals.')
        self.assertFalse(result['signals'].get(4))
        result=read('Drug test required: Yes. Must complete first aid training. Work outdoors.')
        self.assertTrue(all(term in str(result['signals'][4]) for term in ['药检','急救','户外']))

    def test_cross_department_list_in_schedule(self):
        result=read('Prepare meeting rooms for conferences.\nPosition Description:\n'
                    'During banquets employees are expected to help\n'
                    'wherever needed - setup, teardown, serving, clearing plates, dishwashing and housekeeping.\n'
                    'Typical Schedule:', 'Groundskeeper')
        self.assertEqual(codes(result),{'event':'listed','service':'conditional','dish':'conditional','rooms':'conditional'})
        self.assertIn('with and without events',result['question'][1])
        self.assertIn('场地维护',result['name'])
        self.assertNotIn('event',codes(read('Host Company Description:\nWe host weddings and special events.')))

    def test_maintenance_scope(self):
        result=read('Inspect machinery. Daily maintenance of pools. Service company vans. '
                    'May be asked to unload supplies or move chairs. Maintain gardens.')
        self.assertEqual(codes(result),{'grounds':'listed','facility':'listed','equipment':'listed',
                                        'moving':'conditional','vehicle':'listed'})
        result=read('Do not repair machines. Do not load boxes. Never repair fences. No vehicle maintenance.')
        self.assertEqual(codes(result),{'facility':'excluded','equipment':'excluded',
                                        'moving':'excluded','vehicle':'excluded'})

    def test_event_negatives_and_no_duty_in_perks(self):
        result=read('No banquet setup, clearing plates, dishwashing or housekeeping. '
                    'On days off you can attend weddings or concerts.')
        self.assertEqual(codes(result),{'event':'excluded','service':'excluded','dish':'excluded','rooms':'excluded'})
        self.assertNotIn('with and without events',result['question'][1])
        self.assertFalse(codes(read('Housekeeping is available to guests. Restaurant serving hours vary.')))


class DutyPriorities(unittest.TestCase):
    def test_ride_actions_outrank_entry_and_complaints(self):
        result=read('Collect tickets. Handle complaints.\f'
                    'Assist visitors onto the rides. Give ride safety instructions. '
                    'Check lap bars. Respond to equipment failures.', 'Admissions Clerk')
        self.assertIn('设施安全', result['name'])
        levels={t['code']:t['priority'] for t in result['activities']}
        self.assertEqual(levels,dict(ticket='support',complaints='support',ride='primary',incident='safety'))
        self.assertEqual(result['activities'][0]['pages'],[2])
        self.assertIn('约束装置',str(result['signals']))
        self.assertIn('evacuates',result['question'][1])
        self.assertNotIn('必须驾驶',str(result))

    def test_title_alone_is_not_an_assignment(self):
        result=read('Visitors can drive go-karts.', 'Track Attendant')
        self.assertFalse(result['activities'])
        self.assertEqual(result['basis'],'title')
        self.assertIn('无法确认',result['work'])

    def test_conditional_and_excluded_actions(self):
        for condition,state in [('If needed, monitor rides','conditional'),('Never monitor rides','excluded'),
                                ('Monitor rides.\fDo not monitor rides','conflict')]:
            result=read('Scan tickets. '+condition)
            self.assertIn('售验票',result['name'])
            self.assertEqual(result['activities'][0]['priority'],'primary')
            self.assertEqual(result['activities'][1]['priority'],state)

    def test_other_people_are_not_applicant(self):
        result=read('Supervisors inspect rides. Guests must check seat belts. '
                    'Visitors may operate go-karts. Collect tickets while managers monitor rides.')
        self.assertEqual(codes(result),{'ticket':'listed'})

    def test_multiple_domains(self):
        for activity,code in [('Watch swimmers','rescue'),('Tie up boats','dock'),
                              ('Inspect machinery','equipment'),('Lead museum tours','guide'),
                              ('Feed horses','animal'),('Assist guests renting bicycles','rental')]:
            for order in ('Scan tickets. '+activity,activity+'. Scan tickets.'):
                with self.subTest(order=order):
                    result=read(order)
                    self.assertEqual(result['activities'][0]['code'],code)
                    self.assertEqual(result['activities'][0]['priority'],'primary')

    def test_declared_main_duties(self):
        result=read('Primary duties:\nFold towels.\nOther duties:\nLead museum tours.', 'Ticket Clerk')
        task=result['activities'][0]
        self.assertEqual((task['code'],task['priority'],task['core_pages']),('linen','primary',[1]))
        self.assertIn('直接标注',task['reason'])

    def test_water_safety_above_mixed_support_question(self):
        result=read('Scan tickets. Supervise swimmers. Prepare meeting rooms for conferences. '
                    'Help with dishwashing as needed.', 'Guest Services')
        self.assertIn('救生',result['name'])
        self.assertIn('swim',result['question'][1])


class CrossRoleLiveDuties(unittest.TestCase):
    def test_retail_interaction_requires_willingness(self):
        result=read('You will be responsible for selling toys. Keep the shop stocked and clean.\f'
                    'You do not need a good singing voice. Must be willing to occasionally sing and dance.',
                    'Salesperson')
        modes=next(t for t in result['activities'] if t['code']=='performance')
        self.assertEqual(modes['status'],'conditional')
        self.assertEqual(modes['occasional_pages'],[2])
        self.assertEqual(modes['willingness_pages'],[2])
        self.assertEqual(set(modes['modes']),{'唱歌或跟唱','舞蹈'})
        self.assertEqual(set(codes(result)),{'performance','sales','clean','stock'})
        self.assertIn('现场互动',result['name'])
        self.assertIn('solo',result['question'][1])
        self.assertFalse('cashier' in codes(result))

    def test_ability_waiver_distinct_from_willingness(self):
        for text in ("You don't need to be good at singing or dancing but you must try.",
                     "You do not have to be a good singer, but must sing along with your team.",
                     "You don't need to be good at dancing, but are required to try."):
            with self.subTest(text=text):
                self.assertEqual(codes(read(text)),{'performance':'listed'})
        for text in ('A good singing voice is a plus.','No dancing experience required.',
                     'You do not need to be good at singing or dancing.'):
            self.assertNotIn('performance',codes(read(text)))
        self.assertEqual(codes(read('You are not required to sing or dance.')),{'performance':'excluded'})

    def test_audience_demo_and_hosting(self):
        result=read('Host a live show. Encourage audience participation. Give live demonstrations. '
                    'Take part in interactive skits.','Server')
        modes=next(t for t in result['activities'] if t['code']=='performance')
        self.assertEqual(set(modes['modes']),{'现场主持','带动观众','现场示范','参与演出'})
        self.assertIn('rehearsals',result['question'][1])

    def test_no_performance_from_guests_or_marketing(self):
        result=read('Company Description:\nSing and dance at our store.\n'
                    'Duties:\nGuests may sing and dance. Visitors enjoy singing. '
                    'Our performers host live shows. Clean counters. '
                    'On days off, you can sing along.')
        self.assertEqual(codes(result),{'clean':'listed'})

    def test_safety_question_preserved(self):
        result=read('Monitor swimmers. May join team performances.')
        self.assertEqual(codes(result),{'rescue':'listed','performance':'conditional'})
        self.assertIn('swim',result['question'][1])


class DutyLists(unittest.TestCase):
    def test_floor_service_and_non_exhaustive_list(self):
        result=read('You will be working in the arcade, assisting customers, cashiering, '
                    'performing cleaning duties. This includes, but is not limited to: '
                    'cleaning equipment, removing trash and debris.', 'Arcade Attendant')
        self.assertEqual(codes(result),dict(arcade='listed',assist='listed',cashier='listed',clean='listed'))
        self.assertIn('游戏厅',result['name'])
        self.assertIn('refunds',result['question'][1])

    def test_non_exhaustive_list_does_not_cancel_real_negation(self):
        result=read('Duties include but are not limited to: folding towels, taking out the trash. '
                    'Do not perform cleaning tasks. No cashiering experience needed.')
        self.assertEqual(codes(result),{'linen':'listed','clean':'conflict'})
        self.assertEqual(codes(read('Duties include but not limited to: cashiering. Never handle cash.')),
                         {'cashier':'conflict'})

    def test_phone_to_go_and_register_take_priority_over_greeting(self):
        result=read('Answering the phones. Cashiers are responsible for taking to-go orders over the phone, '
                    'ringing up sales on a cash register, greeting customers. '
                    'Assisting staff in delivery food to tables. Clearing dirty dishes from tables.', 'Cashier')
        tasks={t['code']:t for t in result['activities']}
        self.assertEqual({k for k,t in tasks.items() if t['priority']=='primary'}, {'orders','cashier'})
        self.assertEqual(tasks['orders']['label'],'电话外带接单')
        self.assertIn('phone',result['question'][1])
        for key in ('welcome','service','runner'):
            self.assertEqual(tasks[key]['priority'],'support')

    def test_pickup_retail_and_ticket_scanning(self):
        result=read('Greet customers. Verify pickup order numbers. Scan merchandise. '
                    'Process credit card payments.', 'Guest Services')
        self.assertEqual({t['code'] for t in result['activities'] if t['priority']=='primary'},
                         {'ordercheck','scan','cashier'})
        self.assertEqual(codes(read('Scan tickets. Greet visitors.')),{'ticket':'listed','welcome':'listed'})
        self.assertEqual(codes(read('Scan products.')),{'scan':'listed'})

    def test_order_conflicts_and_conditions(self):
        result=read('Take online orders. Do not\fprocess card payments. Never take online orders. '
                    'May verify orders. Greet guests.')
        self.assertEqual(codes(result),dict(orders='conflict',cashier='excluded',ordercheck='conditional',welcome='listed'))
        self.assertEqual([t['code'] for t in result['activities'] if t['priority']=='primary'],['welcome'])

    def test_transactions_respect_safety_and_guest_subject(self):
        self.assertNotIn('orders',codes(read('Guests place online orders.')))
        result=read('Check seat belts. Take phone orders. Ring up items.', 'Cashier')
        self.assertEqual(result['activities'][0]['code'],'ride')

    def test_order_channels_and_scanning_are_distinct(self):
        self.assertNotIn('收银',read('Scan merchandise.')['name'])
        result=read('Responsible for taking orders over the phone and ringing customers up.')
        self.assertEqual(codes(result),{'orders':'listed','cashier':'listed'})
        self.assertEqual(codes(read('No phone orders.'))['orders'],'excluded')
        self.assertNotIn('front',codes(read('Check guest orders for accuracy.')))

    def test_porter_and_pool_support_is_not_lifeguarding(self):
        result=read('Required Duties:\fMeet and greet all hotel guests. Assist guests with their luggage. '
                    'Provide guests with towels and chairs. Pick up chairs and towels. '
                    'Offer information regarding hotel services. Assist the front desk staff by delivering supplies.',
                    'Bellhop / Pool Attendant')
        self.assertEqual({t['code'] for t in result['activities'] if t['priority']=='primary'}, {'poolside','luggage'})
        self.assertIn('泳池',result['name'])
        self.assertTrue({'rescue','front','sales','linen'}.isdisjoint(codes(result)))
        self.assertIn('救生认证',result['question'][0])

    def test_food_rotation_without_assumed_alcohol_or_promotion(self):
        result=read('Clear dirty table settings. \fPreparing and serving hot and cold beverages, '
                    'taking customer payments. Report unsafe conditions. You may be promoted to Server.',
                    'Server Assistant / Barback / Barista')
        levels={t['code']:t['priority'] for t in result['activities']}
        self.assertEqual(levels,dict(service='primary',cafe='primary',cashier='support',incident='safety'))
        self.assertIn('吧台支援',str(result['signals']))
        self.assertIn('晋升',str(result['signals']))

    def test_only_approved_stations_promoted_to_primary(self):
        result=read('Make coffee. Assist bartenders. Do not clear tables. May process payments.',
                    'Barista / Barback / Server Assistant')
        self.assertEqual({t['code']:t['priority'] for t in result['activities']},
                         dict(cafe='primary',barback='primary',service='excluded',cashier='conditional'))
        result=read('Carry luggage. May hand out pool towels. Never supervise swimmers.', 'Porter / Pool Attendant')
        self.assertEqual({t['code']:t['priority'] for t in result['activities']},
                         dict(luggage='primary',poolside='conditional',rescue='excluded'))
        result=read('Carry luggage. Hand out pool towels. Monitor swimmers.', 'Porter / Pool Attendant')
        self.assertEqual(result['activities'][0]['code'],'rescue')
