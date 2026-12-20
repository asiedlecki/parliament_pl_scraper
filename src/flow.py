import src.scraper as sc
import src.dataproc as dp
from typing import NoReturn


class DailyPageChecker:
    def __init__(self, term):
        self.term = term
        self.api = sc.SejmApiClient(term=self.term)
        self.days_from_page = self.get_days_from_page()
        self.days_from_db = self.get_days_from_db()
        self.missing_days = self.days_from_page - self.days_from_db

    def get_days_from_page(self):
        return set(self.api.get_voting_days().keys())

    def get_days_from_db(self):
        client = dp.MyMongoClient()
        client.set_votes_collection()
        return set(client.coll.distinct('day'))

    def scrap_missing_dates(self) -> NoReturn:
        self.scraped_data = dp.batch_dump_parliament_votings(term=self.term, dates=self.missing_days,
                                                             api_client=self.api)

    def insert_missing_dates_to_db(self) -> NoReturn:
        client = dp.MyMongoClient()
        client.set_votes_collection()
        return client.coll.insert_many(documents=self.scraped_data, ordered=False)
