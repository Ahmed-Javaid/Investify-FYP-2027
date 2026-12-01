"""Download Alpaca/Benzinga headlines and SIP daily bars for the companies named in a
committed company-audit rule file, keeping every raw page with its hash.

Raw pages go to a new folder under a Git-ignored snapshot root (normally the main
checkout's code/data/raw/snapshots); the receipt goes directly under evidence/. The
Alpaca key pair is read from the given .env file and is never written or printed.
A stopped download resumes from its saved pages with --resume.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlencode

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe_market_reacquisition import ROOT, alpaca_credentials, probe  # noqa: E402

NEWS_URL = 'https://data.alpaca.markets/v1beta1/news'
BARS_URL = 'https://data.alpaca.markets/v2/stocks/bars'
SCHEMA = 'investify-company-market-download-v1'
BACKOFF_SECONDS = (5, 10, 20, 40, 60, 90)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')


def write_new(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def committed_rule_file(path):
    """Return the parsed rule file with its committed identity; refuse local edits."""
    relative = path.resolve().relative_to(ROOT).as_posix()
    blob = subprocess.check_output(['git', '-C', str(ROOT), 'show', f'HEAD:{relative}'])
    if blob.replace(b'\r\n', b'\n') != path.read_bytes().replace(b'\r\n', b'\n'):
        raise ValueError(f'{relative} differs from its committed version')
    commit, committed_at = subprocess.check_output(
        ['git', '-C', str(ROOT), 'log', '-1', '--format=%H %cI', '--', relative], text=True).split()
    return yaml.safe_load(blob), {'path': relative, 'sha256': sha256(blob.replace(b'\r\n', b'\n')),
                                  'commit': commit, 'committed_at': committed_at}


def saved_pages(folder):
    pages = sorted(folder.glob('page-*.json'))
    for index, path in enumerate(pages, 1):
        if path.name != f'page-{index:06d}.json':
            raise ValueError(f'Noncontiguous saved pages in {folder}')
    return [json.loads(path.read_text(encoding='utf-8')) for path in pages]


def fetch_with_backoff(url, headers, sleeper, maximum_bytes=4 * 1024 * 1024):
    last = None
    for wait in (0,) + BACKOFF_SECONDS:
        if wait:
            sleeper(wait)
        response = probe({'source': 'Alpaca', 'url': url, 'headers': headers, 'maximum_bytes': maximum_bytes})
        if response['status'] == 'response_received' and response.get('http_status') == 200:
            return response
        last = response
        retryable = response['status'] == 'connection_failed' or response.get('http_status') in (429, 500, 502, 503, 504)
        if not retryable:
            break
    diagnostic = {key: last[key] for key in ('status', 'http_status', 'provider_diagnostic') if key in last}
    raise RuntimeError(f'Provider request failed: {json.dumps(diagnostic)[:400]}')


def paginate(folder, base_url, params, list_key, headers, sleeper, maximum_pages):
    """Fetch every page of one request, resuming after the last saved page."""
    folder.mkdir(parents=True, exist_ok=True)
    pages = saved_pages(folder)
    token, complete = None, False
    if pages:
        token = pages[-1]['next_page_token']
        complete = token is None
    while not complete:
        if len(pages) >= maximum_pages:
            raise RuntimeError(f'More than {maximum_pages} pages in {folder}')
        request = dict(params)
        if token is not None:
            request['page_token'] = token
        response = fetch_with_backoff(base_url + '?' + urlencode(request), headers, sleeper)
        raw = response['raw_bytes']
        if any(secret and secret.encode('utf-8') in raw for secret in headers.values()):
            raise ValueError('Credential redaction check failed; the response was not kept')
        payload = json.loads(raw)
        items = payload.get(list_key)
        if list_key == 'bars':
            items = sum((value for value in (items or {}).values()), [])
        if not isinstance(items, list):
            raise ValueError(f'Provider response has no {list_key} list')
        token = payload.get('next_page_token') or None
        record = {'request_params': request, 'received_utc': now(), 'response_sha256': sha256(raw),
                  'item_count': len(items), 'next_page_token': token, 'payload_text': raw.decode('utf-8')}
        write_new(folder / f'page-{len(pages) + 1:06d}.json', json_bytes(record))
        pages.append(record)
        complete = token is None
        if len(pages) % 25 == 0 or complete:
            print(f'  {folder.relative_to(folder.parents[2])}: pages={len(pages)} '
                  f'items={sum(page["item_count"] for page in pages)} complete={complete}', flush=True)
        if not complete:
            sleeper(0.4)
    return {'folder': str(folder), 'pages': len(pages), 'items': sum(page['item_count'] for page in pages),
            'page_sha256': [sha256(path.read_bytes()) for path in sorted(folder.glob('page-*.json'))]}


def download(rule, rule_identity, snapshot, receipt, headers, *, include_reference, sleeper=time.sleep,
             maximum_pages=3000):
    window = rule['window']
    companies = list(rule['candidates'])
    if include_reference:
        companies.insert(0, {'ticker': rule['reference_company']['ticker'], 'prices_only': True})
    report = {'schema': SCHEMA, 'started_utc': now(), 'rule_file': rule_identity,
              'snapshot_directory': str(snapshot), 'credential_values_recorded': False,
              'companies': {}, 'status': 'started',
              'scope': 'Raw provider pages with their hashes. No audit, scoring or model result.'}
    for company in companies:
        ticker = company['ticker']
        start = company.get('window_start', window['start'])
        entry = {'window_start': start, 'window_end': window['end']}
        print(f'{ticker}:', flush=True)
        if not company.get('prices_only'):
            symbols = ','.join(company.get('news_symbols', [ticker]))
            params = {'symbols': symbols, 'start': f'{start}T00:00:00Z', 'end': f"{window['end']}T23:59:59.999999Z",
                      'limit': 50, 'sort': 'asc', 'include_content': 'false'}
            entry['news'] = paginate(snapshot / ticker / 'news', NEWS_URL, params, 'news', headers, sleeper,
                                     maximum_pages)
        entry['prices'] = {}
        for adjustment in rule['sources']['prices']['request']['adjustments']:
            params = {'symbols': ticker, 'timeframe': '1Day', 'start': f'{start}T00:00:00Z',
                      'end': f"{window['end']}T23:59:59Z", 'limit': 10000, 'feed': 'sip',
                      'adjustment': adjustment}
            entry['prices'][adjustment] = paginate(snapshot / ticker / 'prices' / adjustment, BARS_URL, params,
                                                   'bars', headers, sleeper, maximum_pages)
        report['companies'][ticker] = entry
    report.update(status='downloaded', completed_utc=now())
    raw = json_bytes(report)
    if any(secret and secret.encode('utf-8') in raw for secret in headers.values()):
        raise ValueError('Receipt redaction check failed')
    write_new(receipt, raw)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rule-file', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path, required=True, help='new folder for the raw pages')
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--include-reference-prices', action='store_true',
                        help='also download the reference company (NVDA) prices in all adjustments')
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
    snapshot.mkdir(parents=True, exist_ok=args.resume)
    values, _ = alpaca_credentials({}, args.env_file.read_text(encoding='utf-8-sig'))
    if not all(values.values()):
        raise ValueError('Both Alpaca credentials are required in the .env file')
    headers = {'APCA-API-KEY-ID': values['ALPACA_API_KEY'], 'APCA-API-SECRET-KEY': values['ALPACA_API_SECRET'],
               'Accept': 'application/json'}
    report = download(rule, identity, snapshot, receipt, headers, include_reference=args.include_reference_prices)
    print(json.dumps({ticker: {'news_items': entry.get('news', {}).get('items'),
                               'bars': {k: v['items'] for k, v in entry['prices'].items()}}
                      for ticker, entry in report['companies'].items()}, indent=2))
    print('Receipt:', receipt)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
