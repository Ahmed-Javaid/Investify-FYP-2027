"""Check a deployed Investify research service from outside, without any credentials.

It records what a stranger sees: the HTTPS certificate, the open /health route, that every
protected route answers a script with 401 and a sign-in challenge (also with a wrong password
or key), that a browser opening the page is sent to the scriptless /login page, that the
security headers are present, that plain HTTP does not serve content, and the response times.
Signed-in behaviour is covered by the service tests and checked by a team member in a browser;
no password or key passes through this tool. The receipt goes directly under evidence/.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import ssl
import statistics
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
PROTECTED = ('/', '/api/catalog', '/api/profile-contract', '/api/explainer-status',
             '/api/record?corpus=alpaca&session=2023-12-21', '/docs', '/openapi.json')
HEADERS = ('cache-control', 'x-content-type-options', 'x-frame-options', 'referrer-policy',
           'content-security-policy', 'strict-transport-security')
USER_AGENT = 'investify-deployment-check/1.0'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, *, headers=None, timeout=60):
    """(status, headers dict, body bytes, seconds) without following redirects."""
    opener = build_opener(NoRedirect)
    request = Request(url, headers=dict({'User-Agent': USER_AGENT}, **(headers or {})))
    started = time.perf_counter()
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(65536)
            return response.status, {k.lower(): v for k, v in response.headers.items()}, body, time.perf_counter() - started
    except HTTPError as error:
        body = error.read(65536)
        return error.code, {k.lower(): v for k, v in (error.headers or {}).items()}, body, time.perf_counter() - started


def certificate(host):
    context = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=30) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            cert = tls.getpeercert()
            return {'verified_by_system_trust_store': True, 'tls_version': tls.version(),
                    'issuer': dict(item[0] for item in cert['issuer']).get('organizationName'),
                    'subject_alt_names': [name for kind, name in cert.get('subjectAltName', ()) if kind == 'DNS'][:5],
                    'not_after': cert.get('notAfter')}


def compare_sources(reported, commit):
    """Match the live /health file fingerprints against the files of one commit."""
    rows = {}
    for name, live in sorted((reported or {}).items()):
        posix = name.replace('\\', '/')
        blob = subprocess.run(['git', '-C', str(ROOT), 'show', f'{commit}:code/{posix}'],
                              capture_output=True, check=False).stdout
        rows[posix] = hashlib.sha256(blob).hexdigest() == live if blob else False
    return {'commit': subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', commit], text=True).strip(),
            'files': len(rows), 'matched': sum(rows.values()),
            'mismatched': sorted(name for name, same in rows.items() if not same)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url', help='the service base URL, for example https://investify-f26003.onrender.com')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--health-samples', type=int, default=30)
    parser.add_argument('--commit', help='a commit whose files the live /health fingerprints should match')
    args = parser.parse_args()
    base = args.url.rstrip('/')
    parts = urlsplit(base)
    if parts.scheme != 'https' or not parts.hostname:
        raise ValueError('Give the https:// address of the deployment')
    output = args.output.resolve()
    if output.parent != (ROOT / 'evidence').resolve() or output.exists():
        raise ValueError('Write a new receipt directly under evidence/')

    report = {'schema': 'investify-deployment-check-v1', 'checked_utc': datetime.now(timezone.utc).isoformat(),
              'url': base, 'credentials_used': False, 'checks': {}}
    checks = report['checks']
    checks['certificate'] = certificate(parts.hostname)

    # The first request may wake a sleeping free instance; it is timed separately.
    status, headers, body, seconds = fetch(base + '/health', timeout=180)
    health = json.loads(body.decode('utf-8')) if status == 200 else None
    checks['health_first_request'] = {'status': status, 'seconds': round(seconds, 3), 'ready': (health or {}).get('ready'),
                                      'body_sha256': hashlib.sha256(body).hexdigest()}
    times = []
    for _ in range(args.health_samples):
        status, _, _, seconds = fetch(base + '/health')
        times.append(seconds)
    checks['health_latency_seconds'] = {'samples': len(times), 'p50': round(statistics.median(times), 4),
                                        'p95': round(sorted(times)[max(0, int(len(times) * 0.95) - 1)], 4),
                                        'max': round(max(times), 4), 'last_status': status}
    checks['health_body'] = health
    if args.commit:
        checks['served_sources'] = compare_sources((health or {}).get('source_sha256'), args.commit)

    refused = []
    for path in PROTECTED:
        status, headers, _, _ = fetch(base + path)
        refused.append({'path': path, 'status': status, 'challenge': headers.get('www-authenticate')})
    wrong = 'Basic ' + base64.b64encode(b'not-a-user:not-the-password').decode('ascii')
    status, headers, _, _ = fetch(base + '/api/catalog', headers={'Authorization': wrong})
    refused.append({'path': '/api/catalog (wrong password)', 'status': status, 'challenge': headers.get('www-authenticate')})
    status, headers, _, _ = fetch(base + '/api/catalog', headers={'X-API-Key': 'not-a-real-key'})
    refused.append({'path': '/api/catalog (wrong API key)', 'status': status, 'challenge': headers.get('www-authenticate')})
    checks['protected_routes'] = refused
    checks['all_protected_routes_refused'] = all(row['status'] == 401 for row in refused)

    status, headers, _, _ = fetch(base + '/api/catalog')
    checks['security_headers'] = {name: headers.get(name) for name in HEADERS}

    # A browser opening the page is sent to the sign-in page, which must be served and scriptless.
    html = {'Accept': 'text/html,application/xhtml+xml'}
    status, headers, _, _ = fetch(base + '/', headers=html)
    checks['browser_redirect'] = {'status': status, 'location': headers.get('location')}
    status, headers, body, _ = fetch(base + '/login', headers=html)
    page = body.decode('utf-8', 'replace')
    checks['sign_in_page'] = {'status': status, 'has_form': '<form method="post" action="/login">' in page,
                              'has_script': '<script' in page,
                              'content_security_policy': headers.get('content-security-policy'),
                              'strict_transport_security': headers.get('strict-transport-security')}

    try:
        status, headers, _, _ = fetch('http://' + parts.netloc + '/health', timeout=30)
        checks['plain_http'] = {'status': status, 'location': headers.get('location')}
    except (URLError, OSError) as error:
        checks['plain_http'] = {'status': None, 'error': type(error).__name__}

    served = checks.get('served_sources')
    sign_in = checks['sign_in_page']
    report['passed'] = bool(checks['health_first_request']['status'] == 200 and checks['health_first_request']['ready']
                            and checks['all_protected_routes_refused']
                            and checks['browser_redirect'] == {'status': 303, 'location': '/login'}
                            and sign_in['status'] == 200 and sign_in['has_form'] and not sign_in['has_script']
                            and (served is None or (served['files'] and not served['mismatched'])))
    output.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'health': checks['health_first_request'],
                      'refused': [(row['path'], row['status']) for row in refused],
                      'certificate': checks['certificate']['issuer'], 'served_sources': served,
                      'security_headers': checks['security_headers'], 'plain_http': checks['plain_http'],
                      'browser_redirect': checks['browser_redirect'], 'sign_in_page': checks['sign_in_page']},
                     indent=1))
    print('Receipt:', output)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
