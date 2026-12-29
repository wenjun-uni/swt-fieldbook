"""All examples and public responses here are synthetic. No network access needed."""
import json
from pathlib import Path
import sys
from threading import Event
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'swt-fieldbook'/'scripts'))
import investigate as lookup

FIELDS = dict(employer='Demo Lodge (Juneau, AK)', city='Juneau', state='AK',
              role='Cook- WT-Sum27', year=2027, rate=14, hours=32, tips=True)
ROOT = 'https://orange.bg/en/jobs/'
COOK = ROOT+'cook-demo-lodge-alaska-2/'
CASH = ROOT+'cashier-demo-lodge-alaska/'
PDF = 'https://orange-bg.fra1.cdn.digitaloceanspaces.com/pdfs/DEMO.pdf'


def listing(*urls):
    return '<urlset>'+''.join(f'<url><loc>{u}</loc></url>' for u in urls)+'</urlset>'


def page(company='Demo Lodge',city='Juneau',state='Alaska',title='Cook',year='2027',
         rate='$15.50 / hour',hours='37 hours per week',pdf=PDF):
    return f"""<h1>{title}</h1>
    <p class="offer-head__employer">at <a href="/en/employers/demo/">{company}</a></p>
    <dt>City</dt><dd>{city}</dd><dt>State</dt><dd><a href="demo">{state}</a></dd>
    <dt>Start date</dt><dd>July 4, {year}</dd><dt>Pay</dt><dd>{rate}</dd>
    <dt>Expected hours</dt><dd>{hours}</dd><a href="{pdf}">PDF</a>"""


def report():
    return dict(sections=[dict(lines=[],links=[]) for _ in range(15)])


class Investigation(unittest.TestCase):
    def test_offline_no_web_and_four_previous_seasons(self):
        with patch.object(lookup, '_fetch') as get:
            r=lookup.plan(FIELDS,{'可能相关线路':[1,2]}, {'groups':[{'rows':[{'year':2025}]}]}, {})
        get.assert_not_called()
        self.assertEqual(r['local']['unmatchedYears'],[2026,2024,2023])
        self.assertEqual(r['local']['transit'],2)
        topics={x['key']:x for x in r['topics']}
        self.assertEqual(len(topics['history']['queries']),4)
        self.assertIn('"Demo Lodge" Juneau Alaska "Cook" 2026',topics['history']['queries'][0])
        self.assertIn('tip credit',topics['wage']['queries'][1])
        self.assertTrue(all(not x['sourceCount'] for x in r['topics']))
        self.assertIsNone(r['archive']['checked'])

    def test_no_personal_facts_or_external_input_urls(self):
        with patch.object(lookup, '_fetch') as get:
            f=dict(FIELDS,employer='Student Alex',city='Name@example.com',role='ID 99112')
            r=lookup.plan(f,{}, {}, {'profile':{'goal':'sensitive'}},True)
        get.assert_not_called()
        text=json.dumps(r)
        for secret in ('sensitive','Alex','example.com','99112'):
            self.assertNotIn(secret,text)
        for url in ('https://somewhere.invalid/',COOK+'?x=1',COOK+'#x',ROOT+'../a/',COOK+'/file'):
            with self.assertRaises(ValueError):
                lookup._fetch(url,1)

    def test_prioritise_same_role_ignore_other_states_and_report_discrepancies(self):
        mock={lookup.DIRECTORY:listing(CASH,COOK,COOK,COOK.replace('alaska','ohio'),COOK+'?track=1'),
              COOK:page(), CASH:page(title='Cashier',year='2026')}
        with patch.object(lookup,'_fetch',side_effect=lambda url,deadline: mock[url]) as get:
            r=lookup.plan(FIELDS,{}, {}, {},True)
        self.assertEqual([call.args[0] for call in get.call_args_list],[lookup.DIRECTORY,COOK,CASH])
        main,peer=r['archive']['candidates']
        self.assertTrue(main['sameRole'])
        self.assertFalse(peer['sameRole'])
        self.assertEqual([main['rate'],main['hours'],main['pdfLead']],[15.5,37,PDF])
        self.assertEqual(len(main['differences']),2)
        self.assertFalse(peer['differences'])
        self.assertEqual(FIELDS['rate'],14)
        out=report()
        lookup.integrate(out,r)
        self.assertEqual(len(out['sections'][2]['links']),2)
        self.assertIn('与附件 14 不同',''.join(out['sections'][2]['lines']))

    def test_reject_other_city_changed_name_ambiguous_dates_and_untrusted_pdf(self):
        for content in [page(city='Anchorage'),page(company='Another Inn'),page(state='Ohio'),
                        page(year='2027 or 2026'),page(title='User@private.example')]:
            self.assertIsNone(lookup._parse(COOK,content,lookup._identity(FIELDS),FIELDS))
        content=page(year='2025',hours='>40 hours per week',rate='$14/hour + tips',pdf='https://other.invalid')
        row=lookup._parse(COOK,content,lookup._identity(FIELDS),FIELDS)
        self.assertFalse(row['differences'])
        self.assertEqual((row['hours'],row['rate'],row['pdfLead']),(None,None,None))

    def test_limits_failed_lookups_and_timeout(self):
        many=listing(*(ROOT+f'cook-demo-lodge-alaska-{i}/' for i in range(7)))
        with patch.object(lookup,'_fetch',side_effect=[many,TimeoutError(),page(),OSError()]) as get:
            r=lookup.plan(FIELDS,{}, {}, {},True)['archive']
        self.assertEqual((get.call_count,r['matched'],r['attempted'],len(r['candidates'])),(4,7,3,1))
        with patch.object(lookup,'_fetch',return_value='new format'):
            self.assertIn('格式',lookup.plan(FIELDS,{}, {}, {},True)['archive']['status'])
        done=Event()
        def stalled(*args):
            done.wait(1)
            return many
        with patch.object(lookup,'WAIT',0.02), patch.object(lookup,'_fetch',side_effect=stalled):
            r=lookup.plan(FIELDS,{}, {}, {},True)['archive']
            done.set()
        self.assertIn('超时',r['status'])
        self.assertFalse(r['candidates'])

    def test_tagged_sources_and_unanswered_parts(self):
        url='https://example.org/one'
        sources=[dict(topic='history',season=2025,url=url+anchor) for anchor in ('#first','#second')]
        ctx=dict(sources=sources+[dict(url=url)],notes=[dict(topic='history',gap=True)])
        r=lookup.plan(FIELDS,{}, {},ctx)
        self.assertEqual(r['historyYears'],[2025])
        self.assertEqual(r['untagged'],1)
        old=next(t for t in r['topics'] if t['key']=='history')
        self.assertEqual((old['sourceCount'],old['gaps']),(1,1))
        out=report()
        lookup.integrate(out,r)
        self.assertIn('往季同岗 1',''.join(out['sections'][14]['lines']))
        with self.assertRaises(ValueError):
            lookup.plan(FIELDS,{}, {},dict(notes=[dict(topic='wrong')]))
