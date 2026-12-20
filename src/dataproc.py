import math
from typing import Optional, Union
import json
from datetime import datetime

from pymongo import MongoClient

from src import scraper as sc

# Only electronic votings carry a single YES/NO/ABSTAIN/ABSENT vote per MP.
# ON_LIST votings hold a separate vote per candidate and TRADITIONAL ones have no per-MP data.
SUPPORTED_VOTING_KINDS = {'ELECTRONIC'}

VOTING_FIELDS = ('term', 'sitting', 'sittingDay', 'votingNumber', 'date',
                 'title', 'topic', 'description', 'kind')
MP_FIELDS = ('MP', 'firstName', 'secondName', 'lastName', 'club', 'vote')


def build_records(voting: dict, day: str) -> list:
    """Turn one voting (with its 'votes' list) into one record per MP."""
    inserted_dt = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    voting_part = {field: voting.get(field) for field in VOTING_FIELDS}
    records = []
    for mp_vote in voting.get('votes', []):
        record = {'day': day}
        record.update(voting_part)
        record.update({field: mp_vote.get(field) for field in MP_FIELDS})
        record['inserted_dt'] = inserted_dt
        records.append(record)
    return records


def batch_dump_parliament_votings(term: int = 9, dates: Union[list, set] = [],
                                  votings_threshold: Union[int, float] = math.inf,
                                  dates_to_ignore: Union[list, set] = None,
                                  insert_to_db: bool = False,
                                  api_client: Optional[sc.SejmApiClient] = None) -> list:
    assert isinstance(dates_to_ignore, (list, set)) or dates_to_ignore is None, \
        f"days_to_ignore should be of type (list, set), yet is of type {type(dates_to_ignore)}"

    api = api_client if api_client is not None else sc.SejmApiClient(term=term)
    voting_days = api.get_voting_days()

    dates_to_scrape = {day: values for day, values in voting_days.items()
                       if (len(dates) == 0 or day in dates)
                       and not (dates_to_ignore and day in dates_to_ignore)
                       and values['votings'] < votings_threshold}

    records_list = []
    client = None
    for day, day_values in sorted(dates_to_scrape.items()):
        day_records = []
        print(datetime.now(), '---', day, '--- start')
        for voting in api.get_votings(day_values['sitting'], date=day):
            if voting['kind'] not in SUPPORTED_VOTING_KINDS:
                print(datetime.now(), '---', day, '--- skipped {0}/{1} kind={2}'.format(
                    voting['sitting'], voting['votingNumber'], voting['kind']))
                continue
            details = api.get_voting(voting['sitting'], voting['votingNumber'])
            day_records.extend(build_records(details, day))

        if insert_to_db and day_records:
            if client is None:
                client = MyMongoClient()
                client.set_votes_collection()
            client.coll.insert_many(documents=day_records, ordered=False)
            print(datetime.now(), '---', day, '--- scraped & inserted')
        else:
            print(datetime.now(), '---', day, '--- scraped')
        records_list.extend(day_records)

    return records_list


class Configuration():
    def __init__(self):
        with open('configuration/configuration_prod.json') as f:
            self.config = json.load(f)


class MyMongoClient(MongoClient):
    def __init__(self, *args, **kwargs):
        super(MyMongoClient, self).__init__(*args, **kwargs)

    def set_votes_collection(self):
        config = Configuration().config['mongodb']['parliament_votes']
        self.db = self[config['database']]
        self.coll = self.db[config['collection']]
