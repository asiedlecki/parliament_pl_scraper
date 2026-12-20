import unittest
from datetime import datetime

import requests

from src.dataproc import batch_dump_parliament_votings, build_records
import src.scraper as sc

API_BASE = 'https://api.sejm.gov.pl/sejm'


# --- offline fixtures (shapes copied from real api.sejm.gov.pl responses) ---

def _voting(sitting, number, date, kind='ELECTRONIC', votes=None):
    voting = {'term': 9, 'sitting': sitting, 'sittingDay': 1, 'votingNumber': number,
              'date': date, 'title': 'Pkt 1. porz. dzien. Test', 'topic': 'topic {0}'.format(number),
              'description': 'description', 'kind': kind, 'yes': 1, 'no': 1, 'abstain': 0}
    if votes is not None:
        voting['votes'] = votes
    return voting


MP_VOTES = [
    {'MP': 1, 'club': 'PiS', 'firstName': 'Andrzej', 'secondName': 'Mieczysław',
     'lastName': 'Adamczyk', 'vote': 'YES'},
    {'MP': 2, 'club': 'SLD', 'firstName': 'Rafał', 'secondName': 'Jan',
     'lastName': 'Adamczyk', 'vote': 'NO'},
]

FIXTURES = {
    'votings': [
        {'date': '2019-11-12', 'proceeding': 1, 'votingsNum': 3},
        {'date': '2019-11-13', 'proceeding': 1, 'votingsNum': 1},
        {'date': '2019-11-19', 'proceeding': 2, 'votingsNum': 50},
    ],
    'votings/1': [
        _voting(1, 1, '2019-11-12T15:26:06'),
        _voting(1, 2, '2019-11-12T16:00:00', kind='ON_LIST'),
        _voting(1, 3, '2019-11-12T17:00:00', kind='TRADITIONAL'),
        _voting(1, 4, '2019-11-13T10:00:00'),
    ],
    'votings/2': [_voting(2, 1, '2019-11-19T10:00:00')],
    'votings/1/1': _voting(1, 1, '2019-11-12T15:26:06', votes=MP_VOTES),
    'votings/1/4': _voting(1, 4, '2019-11-13T10:00:00', votes=MP_VOTES),
    'votings/2/1': _voting(2, 1, '2019-11-19T10:00:00', votes=MP_VOTES),
}


class FakeResponse:
    def __init__(self, url, payload):
        self.url = url
        self.payload = payload

    def raise_for_status(self):
        if self.payload is None:
            response = requests.Response()
            response.status_code = 404
            response.url = self.url
            raise requests.HTTPError('404 for {0}'.format(self.url), response=response)

    def json(self):
        return self.payload


class FakeSession:
    """Serves FIXTURES for term 9 and records every requested path."""

    def __init__(self):
        self.requested = []

    def get(self, url, timeout=None):
        path = url[len('{0}/term9/'.format(API_BASE)):]
        self.requested.append(path)
        return FakeResponse(url, FIXTURES.get(path))


def fake_client():
    return sc.SejmApiClient(term=9, session=FakeSession())


class TestSejmApiClient(unittest.TestCase):

    def test_get_voting_days(self):
        days = fake_client().get_voting_days()
        self.assertEqual(days['2019-11-12'], {'sitting': 1, 'votings': 3})
        self.assertEqual(set(days), {'2019-11-12', '2019-11-13', '2019-11-19'})

    def test_get_votings_filtered_by_date(self):
        client = fake_client()
        self.assertEqual(len(client.get_votings(1)), 4)
        self.assertEqual([v['votingNumber'] for v in client.get_votings(1, date='2019-11-13')], [4])

    def test_get_voting_has_votes(self):
        voting = fake_client().get_voting(1, 1)
        self.assertEqual(len(voting['votes']), 2)

    def test_http_error_is_raised(self):
        with self.assertRaises(requests.HTTPError):
            fake_client().get_voting(99, 1)


class TestBuildRecords(unittest.TestCase):

    def test_record_fields_and_values(self):
        records = build_records(FIXTURES['votings/1/1'], '2019-11-12')
        self.assertEqual(len(records), 2)
        self.assertEqual(set(records[0]), {
            'term', 'sitting', 'sittingDay', 'votingNumber', 'day', 'date', 'title', 'topic',
            'description', 'kind', 'MP', 'firstName', 'secondName', 'lastName', 'club', 'vote',
            'inserted_dt'})
        self.assertEqual(records[0]['day'], '2019-11-12')
        self.assertEqual(records[0]['date'], '2019-11-12T15:26:06')
        self.assertEqual(records[0]['lastName'], 'Adamczyk')
        self.assertEqual(records[1]['vote'], 'NO')
        self.assertEqual(records[1]['club'], 'SLD')

    def test_voting_without_votes(self):
        self.assertEqual(build_records(_voting(8, 1, '2020-03-26T17:11:00', kind='TRADITIONAL'),
                                       '2020-03-26'), [])


class TestBatchDumpOffline(unittest.TestCase):

    def dump(self, **kwargs):
        client = fake_client()
        return batch_dump_parliament_votings(term=9, api_client=client, **kwargs), client.session.requested

    def test_only_electronic_votings_are_dumped(self):
        records, requested = self.dump(dates=['2019-11-12'])
        self.assertEqual({r['votingNumber'] for r in records}, {1})
        self.assertNotIn('votings/1/2', requested)  # ON_LIST
        self.assertNotIn('votings/1/3', requested)  # TRADITIONAL

    def test_all_dates_when_none_given(self):
        records, _ = self.dump()
        self.assertEqual({r['day'] for r in records}, {'2019-11-12', '2019-11-13', '2019-11-19'})
        self.assertEqual(len(records), 6)

    def test_dates_to_ignore(self):
        records, _ = self.dump(dates_to_ignore=['2019-11-12', '2019-11-19'])
        self.assertEqual({r['day'] for r in records}, {'2019-11-13'})

    def test_votings_threshold(self):
        records, requested = self.dump(votings_threshold=10)
        self.assertEqual({r['day'] for r in records}, {'2019-11-12', '2019-11-13'})
        self.assertNotIn('votings/2', requested)


def api_reachable() -> bool:
    try:
        requests.get('{0}/term9/votings'.format(API_BASE), timeout=10).raise_for_status()
        return True
    except requests.RequestException:
        return False


@unittest.skipUnless(api_reachable(), 'api.sejm.gov.pl is not reachable')
class TestVotingsBatchDumpLive(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.output = batch_dump_parliament_votings(term=9, dates=['2019-11-12'])

    def gather_field_values(self, field_name):
        return set(record[field_name] for record in self.output)

    def test_data_types(self):
        self.assertIsInstance(self.output, list)
        self.assertIsInstance(self.output[-1], dict)

    def test_votings_and_mps(self):
        self.assertEqual(self.gather_field_values('votingNumber'), set(range(1, 8)))
        self.assertEqual(len(self.output), 7 * 460)

    def test_key_data(self):
        self.assertTrue(self.gather_field_values('vote') <= {'YES', 'NO', 'ABSTAIN', 'ABSENT'})
        self.assertEqual(self.gather_field_values('day'), {'2019-11-12'})
        self.assertEqual(self.gather_field_values('sitting'), {1})
        self.assertEqual(self.gather_field_values('kind'), {'ELECTRONIC'})
        self.assertTrue(all(record['lastName'] and record['firstName'] for record in self.output))
        for dt in self.gather_field_values('date'):
            self.assertEqual(datetime.strptime(dt, '%Y-%m-%dT%H:%M:%S').strftime('%Y-%m-%d'), '2019-11-12')

    def test_skips_traditional_votings(self):
        output = batch_dump_parliament_votings(term=9, dates=['2020-03-26'])
        self.assertEqual(output, [])


if __name__ == '__main__':
    unittest.main(warnings='ignore')
