# Parliament PL Scraper
Parliament PL scraper is a Python app for collecting results of votings of Polish parliament (Sejm).

Data comes from the official Sejm open-data API: https://api.sejm.gov.pl (e.g. `https://api.sejm.gov.pl/sejm/term9/votings`).
The HTML pages on www.sejm.gov.pl are protected against automated clients (bot check / CAPTCHA), so they are no longer scraped.

## Record format
`batch_dump_parliament_votings` returns one record (dict) per member of parliament (MP) per voting, with the API's field names:

| field | meaning |
|---|---|
| `term`, `sitting`, `sittingDay`, `votingNumber` | which voting (term of office, sitting, day of the sitting, number within the sitting) |
| `day` | voting day, `YYYY-MM-DD` (the only field not taken directly from the API) |
| `date` | date and time of the voting, e.g. `2019-11-12T15:26:06` |
| `title`, `topic`, `description` | what was voted on |
| `kind` | kind of voting, always `ELECTRONIC` (see below) |
| `MP` | MP's id in the API |
| `firstName`, `secondName`, `lastName` | MP's names |
| `club` | MP's club at the time of the voting, e.g. `PiS`, `KO` |
| `vote` | `YES`, `NO`, `ABSTAIN` or `ABSENT` |
| `inserted_dt` | when the record was created |

## Skipped votings
Only `ELECTRONIC` votings are collected; other kinds are skipped and a `skipped <sitting>/<number> kind=...` line is printed:
- `ON_LIST` - voting on a list, e.g. electing members of a body from several candidates. Each MP votes yes/no
  separately for every candidate, so there is no single vote per MP to store. These votings are rare.
- `TRADITIONAL` - non-electronic (e.g. paper) votings; the API has no per-MP votes for them, only totals
  (e.g. all votings on 2020-03-26).

# Usage examples
(when ran in main repo directory)

## 1. Set up environment

- clone repository
    ```bash
    $ git clone https://github.com/asiedlecki/parliament_pl_scraper.git
    ```
    ```bash
    $ cd parliament_pl_scraper
    ```
- install dependencies with [Poetry](https://python-poetry.org/) (requires Python 3.14+);
  `--with notebook` also installs Jupyter
    ```bash
    $ poetry install --with notebook
    ```
- run docker containers with MongoDB and Mongo Express in terminal.
  ```bash
  $ docker-compose -f scraper_prod.yaml up -d
  ```

## 2. Run Jupyter notebook within environment

```bash
$ poetry run jupyter notebook
```

## 3. Run scraper
#### Open ready-to-use notebook:
- exec.ipynb
#### Or create your own notebook with the code below.
```python
# tell Python about that additional module import path
import os
import sys
module_path = os.path.abspath(os.path.join('..'))
if module_path not in sys.path:
    sys.path.append(module_path)
    
# add configuration
sys.path.append(module_path)

import src.dataproc as dp

# run scraping (for single day)
scraped_data = dp.batch_dump_parliament_votings(term=9, dates=['2019-11-12'])

# run batch scraping (for all dates in 'dates')
scraped_data = dp.batch_dump_parliament_votings(term=9, dates=['2019-11-12', '2019-11-13'])

# run batch scraping (for all dates of given term)
scraped_data = dp.batch_dump_parliament_votings(term=9)
```

## 4. Insert scraped data into MongoDB
#### Initiate MongoDB client in Jupyter Notebook and insert data.
```python
# set up Mongo client
client = dp.MyMongoClient()
client.set_votes_collection()
client.coll.insert_many(documents=scraped_data, ordered=False)
```
#### Check what has been inserted.
```python
# number of records (documents)
client.coll.estimated_document_count()

# what days are inserted
client.coll.distinct('day')
```

## 5. Close environment
- close docker containers
  ```bash
  $ docker-compose -f scraper_prod.yaml down 
  ```
# Running unit tests
Tests use [pytest](https://docs.pytest.org/). It is in Poetry's `dev` group, which a plain `poetry install`
installs (`poetry install --with notebook` installs it too, plus Jupyter).

```bash
$ poetry install
```
Run all tests (from the main repo directory):
```bash
$ poetry run pytest
```
Show every test by name:
```bash
$ poetry run pytest -v
```
Run one test class, or one test:
```bash
$ poetry run pytest test/test_votings.py::TestBuildRecords
$ poetry run pytest test/test_votings.py::TestBuildRecords::test_record_fields_and_values
```
Tests that call the live API (`TestVotingsBatchDumpLive`) are skipped when api.sejm.gov.pl cannot be reached;
`poetry run pytest -rs` shows the skip reason.