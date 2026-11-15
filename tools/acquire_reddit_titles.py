"""Download Reddit post titles for the C3 study from the Arctic Shift archive, exactly as a
committed C3 rule file fixes them (subreddits, window, search terms, fallback).

Only the fields the study uses are kept (id, subreddit, created_utc, title and the
archive's retrieval time) together with the SHA-256 of every full response; author and
body fields are dropped. Requests are sequential with a minimum gap between them.

Each subreddit is probed with a one-day title search. Where the archive answers it, every
company's search terms are searched over yearly chunks (100 posts per request: the archive
refuses limit=auto with a title search). For stocks, investing and StockMarket, the rule file
allows a full listing filtered locally where title search keeps failing: the first title
search that still fails after its retries switches that subreddit to listing, and the
failure is recorded. Listings page through calendar months. Elsewhere a range the archive
cannot answer is halved down to one day; a day that still fails is recorded as a gap.
--resume continues a stopped run.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://arctic-shift.photon-reddit.com/api/posts/search'
USER_AGENT = 'investify-fyp-research/1.0 (academic, non-commercial)'
KEEP = ('id', 'subreddit', 'created_utc', 'title', 'retrieved_on', 'retrieved_utc')
FULL_PAGE = 100            # a response with fewer posts than this ends the range
DAY = 86400
SCHEMA = 'investify-reddit-title-download-v2'
LISTING_ALLOWED = {'stocks', 'investing', 'StockMarket'}
# PLTR has no price rows before its first session (2020-09-30), so its search starts a month earlier.
COMPANY_SEARCH_START = {'PLTR': '2020-09-01'}
PROBE_DAY = ('2019-01-02', 'AAPL')
TIMEOUT_WAITS = (10, 30, 60)


def now():
    return datetime.now(timezone.utc).isoformat()


def epoch(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')


def write_new(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def committed_rule_file(path):
    relative = path.resolve().relative_to(ROOT).as_posix()
    blob = subprocess.check_output(['git', '-C', str(ROOT), 'show', f'HEAD:{relative}'])
    if blob.replace(b'\r\n', b'\n') != path.read_bytes().replace(b'\r\n', b'\n'):
        raise ValueError(f'{relative} differs from its committed version')
    commit, committed_at = subprocess.check_output(
        ['git', '-C', str(ROOT), 'log', '-1', '--format=%H %cI', '--', relative], text=True).split()
    return yaml.safe_load(blob), {'path': relative, 'commit': commit, 'committed_at': committed_at,
                                  'sha256': hashlib.sha256(blob.replace(b'\r\n', b'\n')).hexdigest()}


class RequestRejected(RuntimeError):
    """The archive refused the request itself (not a timeout or rate limit): a client bug."""


class Archive:
    """Sequential client: a minimum gap between requests, patient retries for the archive's
    own query timeouts, longer backoff for rate limits, server errors and lost connections."""

    def __init__(self, gap_seconds, sleeper=time.sleep):
        self.gap, self.sleep, self.last, self.requests = gap_seconds, sleeper, 0.0, 0

    def _once(self, params):
        pause = self.gap - (time.monotonic() - self.last)
        if pause > 0:
            self.sleep(pause)
        self.last = time.monotonic()
        self.requests += 1
        request = Request(BASE + '?' + urlencode(params), headers={'User-Agent': USER_AGENT,
                                                                   'Accept': 'application/json'})
        try:
            with urlopen(request, timeout=180) as response:
                return 200, response.read(), None, None
        except HTTPError as error:
            body = error.read(600).decode('utf-8', 'replace')
            reset = error.headers.get('X-RateLimit-Reset') if error.headers else None
            return error.code, None, body[:200], reset
        except (URLError, TimeoutError, OSError) as error:
            return 'connection', None, type(error).__name__, None

    def get(self, params):
        """(status, raw bytes) on success; (status, None, note) after exhausting retries on
        timeouts, rate limits or server errors. Any other refusal raises RequestRejected."""
        timeouts, backoff = iter(TIMEOUT_WAITS), iter((10, 30, 60, 120))
        while True:
            status, raw, note, reset = self._once(params)
            if raw is not None:
                return status, raw, None
            if status == 422 and 'Timeout' in (note or ''):
                wait = next(timeouts, None)
                if wait is None:
                    return status, None, note
                self.sleep(wait)
            elif status == 429:
                self.sleep(min(float(reset or 30), 300))
            elif status in ('connection', 500, 502, 503, 504):
                wait = next(backoff, None)
                if wait is None:
                    return status, None, note
                self.sleep(wait)
            else:
                raise RequestRejected(f'{status}: {note} for {params}')


def page_count(folder):
    return len(list(folder.glob('page-*.json')))


def fetch_range(archive, folder, params_base, start, end, record):
    """Page forward through [start, end) for one query; True if complete, False if it failed."""
    cursor, seen_last = start, None
    while True:
        params = dict(params_base, after=cursor, before=end, sort='asc')
        status, raw, note = archive.get(params)
        if raw is None:
            record['failures'].append({'after': cursor, 'before': end, 'status': status, 'note': note})
            return False
        posts = json.loads(raw).get('data') or []
        index = page_count(folder) + 1
        write_new(folder / f'page-{index:07d}.json', json_bytes({
            'request_params': params, 'received_utc': now(), 'response_sha256': hashlib.sha256(raw).hexdigest(),
            'post_count': len(posts), 'posts': [{key: post.get(key) for key in KEEP} for post in posts]}))
        record['pages'] = index
        record['posts'] += len(posts)
        if len(posts) < FULL_PAGE:
            return True
        last = max(int(post['created_utc']) for post in posts)
        # Step back one second so posts sharing the boundary second are not lost (ids are
        # de-duplicated later); a page that cannot move forward steps one second on.
        cursor = last - 1 if last != seen_last else last + 1
        seen_last = last
        if cursor >= end:
            return True


class SwitchToListing(Exception):
    """Title search failed in a subreddit the rule file allows to be listed in full."""


def chunked(archive, folder, params_base, start, end, record, stop_on_failure=False):
    """Fetch [start, end), halving a range the archive cannot answer, down to one day.
    Returns the days that still failed. With stop_on_failure, the first failure ends title
    search for the subreddit instead (the rule file then lists it in full)."""
    if fetch_range(archive, folder, params_base, start, end, record):
        record['completed_ranges'].append([start, end])
        return []
    if stop_on_failure:
        raise SwitchToListing(record['failures'][-1])
    if end - start <= DAY:
        return [[start, end]]
    middle = start + (end - start) // 2
    if end - start > 2 * DAY:
        middle -= (middle - start) % DAY
    return (chunked(archive, folder, params_base, start, middle, record)
            + chunked(archive, folder, params_base, middle, end, record))


def chunks(start, end, unit):
    """Calendar-aligned [start, end) pieces of one year ('year') or one month ('month')."""
    edges, moment = [start], datetime.fromtimestamp(start, timezone.utc)
    while True:
        if unit == 'year':
            moment = moment.replace(year=moment.year + 1, month=1, day=1)
        else:
            moment = moment.replace(year=moment.year + (moment.month == 12), month=moment.month % 12 + 1, day=1)
        edge = int(moment.replace(hour=0, minute=0, second=0).timestamp())
        if edge >= end:
            break
        edges.append(edge)
    edges.append(end)
    return [list(pair) for pair in zip(edges[:-1], edges[1:])]


def new_record():
    return {'pages': 0, 'posts': 0, 'failures': [], 'completed_ranges': [], 'gaps': [], 'done': False}


def run_record(archive, folder, params_base, pieces, record, save, stop_on_failure=False):
    """Fetch each piece with halving; skip pieces already finished on an earlier run."""
    folder.mkdir(parents=True, exist_ok=True)
    record['pages'] = page_count(folder)
    finished = {tuple(piece) for piece in record['completed_ranges']}
    done_until = max([end for _, end in record['completed_ranges']] + [pieces[0][0]]) if pieces else 0
    for piece in pieces:
        if tuple(piece) in finished or piece[1] <= done_until:
            continue
        try:
            record['gaps'] += chunked(archive, folder, params_base, max(piece[0], done_until), piece[1], record,
                                      stop_on_failure)
        finally:
            save()
    record['done'] = True
    save()


def run(rule, identity, snapshot, receipt, archive, *, resume, earlier_attempts):
    social = rule['social_data']
    window_start, window_end = epoch(social['window']['start']), epoch(social['window']['end']) + DAY
    state_path = snapshot / 'state.json'
    state = (json.loads(state_path.read_text(encoding='utf-8')) if resume and state_path.exists()
             else {'modes': {}, 'streams': {}, 'listing': {}})

    def save():
        state_path.write_bytes(json_bytes(state))

    for subreddit in social['subreddits']:
        if subreddit not in state['modes']:
            day, term = PROBE_DAY
            status, raw, note = archive.get({'subreddit': subreddit, 'title': term, 'after': epoch(day),
                                             'before': epoch(day) + DAY, 'limit': FULL_PAGE, 'sort': 'asc'})
            title_search = raw is not None or subreddit not in LISTING_ALLOWED
            state['modes'][subreddit] = {'title_search': title_search, 'probe_status': status, 'probe_note': note}
            save()
        if state['modes'][subreddit]['title_search']:
            try:
                for company, terms in social['search_terms'].items():
                    start = max(window_start, epoch(COMPANY_SEARCH_START.get(company, social['window']['start'])))
                    for term in terms:
                        key = f'{subreddit}/{company}/{term}'
                        record = state['streams'].setdefault(key, new_record())
                        if record['done']:
                            continue
                        run_record(archive, snapshot / subreddit / company / term,
                                   {'subreddit': subreddit, 'title': term, 'limit': FULL_PAGE},
                                   chunks(start, window_end, 'year'), record, save,
                                   stop_on_failure=subreddit in LISTING_ALLOWED)
                        print(f'{now()[:19]} {key}: posts={record["posts"]} pages={record["pages"]} '
                              f'gaps={len(record["gaps"])} requests={archive.requests}', flush=True)
            except SwitchToListing as failure:
                state['modes'][subreddit].update(title_search=False, switched_to_listing_utc=now(),
                                                 title_search_failure=failure.args[0])
                save()
                print(f'{now()[:19]} {subreddit}: title search failed {failure.args[0]}; listing in full', flush=True)
        if not state['modes'][subreddit]['title_search']:
            record = state['listing'].setdefault(subreddit, new_record())
            if not record['done']:
                run_record(archive, snapshot / subreddit / '_listing', {'subreddit': subreddit, 'limit': 'auto'},
                           chunks(window_start, window_end, 'month'), record, save)
            print(f'{now()[:19]} {subreddit} listing: posts={record["posts"]} pages={record["pages"]} '
                  f'gaps={len(record["gaps"])} requests={archive.requests}', flush=True)
    report = {'schema': SCHEMA, 'completed_utc': now(), 'rule_file': identity, 'snapshot_directory': str(snapshot),
              'source': BASE, 'kept_fields': list(KEEP), 'search_start_overrides': COMPANY_SEARCH_START,
              'earlier_attempts': earlier_attempts,
              'listing_note': 'Listings page forward through calendar months with limit=auto and return every '
                              'post in the range, the same posts a day-by-day listing returns.',
              'status': 'downloaded', 'requests_this_invocation': archive.requests, 'modes': state['modes'],
              'streams': state['streams'], 'listing': state['listing'],
              'gap_days': sum(len(r['gaps']) for r in list(state['streams'].values()) + list(state['listing'].values())),
              'posts_received_before_deduplication': sum(r['posts'] for r in state['streams'].values())
              + sum(r['posts'] for r in state['listing'].values())}
    write_new(receipt, (json.dumps(report, indent=1) + '\n').encode('utf-8'))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rule-file', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--gap-seconds', type=float, default=1.5)
    parser.add_argument('--earlier-attempt', action='append', default=[],
                        help='a stopped earlier attempt to record in the receipt, as "folder: reason"')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    rule, identity = committed_rule_file(args.rule_file)
    snapshot, receipt = args.snapshot.resolve(), args.receipt.resolve()
    if snapshot.parent.name != 'snapshots' or snapshot.parents[1].name != 'raw':
        raise ValueError('Raw pages belong in a new folder under code/data/raw/snapshots')
    if receipt.parent != (ROOT / 'evidence').resolve() or receipt.exists():
        raise ValueError('Use a new receipt directly under evidence/')
    if snapshot.exists() and not args.resume:
        raise ValueError('Snapshot folder exists; pass --resume to continue it')
    if args.gap_seconds < 1:
        raise ValueError('Keep at least one second between requests')
    snapshot.mkdir(parents=True, exist_ok=args.resume)
    report = run(rule, identity, snapshot, receipt, Archive(args.gap_seconds), resume=args.resume,
                 earlier_attempts=args.earlier_attempt)
    print(json.dumps({'status': report['status'], 'posts': report['posts_received_before_deduplication'],
                      'gap_days': report['gap_days'], 'requests': report['requests_this_invocation']}, indent=2))
    print('Receipt:', receipt)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
