"""Client for the Polish Sejm open-data API (https://api.sejm.gov.pl).

The HTML pages on www.sejm.gov.pl are protected against automated clients,
so voting data is read from the official JSON API instead.
"""
from typing import Optional

import requests


class SejmApiClient:
    """Thin wrapper around the votings endpoints of the Sejm API for one term."""

    def __init__(self, term: int = 9, base_url: str = 'https://api.sejm.gov.pl/sejm',
                 session: Optional[requests.Session] = None, timeout: float = 30):
        self.term = term
        self.base_url = base_url.rstrip('/')
        self.session = session if session is not None else requests.Session()
        self.timeout = timeout

    def _get(self, path: str):
        url = '{0}/term{1}/{2}'.format(self.base_url, self.term, path)
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def get_voting_days(self) -> dict:
        """Return {'YYYY-MM-DD': {'sitting': int, 'votings': int}} for every voting day of the term."""
        return {day['date']: {'sitting': day['proceeding'], 'votings': day['votingsNum']}
                for day in self._get('votings')}

    def get_votings(self, sitting: int, date: Optional[str] = None) -> list:
        """Return the votings of a sitting, limited to one day ('YYYY-MM-DD') when date is given."""
        votings = self._get('votings/{0}'.format(sitting))
        if date is not None:
            votings = [v for v in votings if v['date'][:10] == date]
        return votings

    def get_voting(self, sitting: int, voting_number: int) -> dict:
        """Return one voting with the per-MP votes in its 'votes' list."""
        return self._get('votings/{0}/{1}'.format(sitting, voting_number))
