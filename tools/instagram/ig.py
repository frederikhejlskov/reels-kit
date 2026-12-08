#!/usr/bin/env python3
"""Instagram publishing for one Reels folder."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = 'v27.0'
SERVICE = os.environ.get('IG_KEYCHAIN_SERVICE', 'reels-kit-instagram')
BASE = os.environ.get('IG_API_BASE', 'https://graph.facebook.com').rstrip('/')
METRICS = ('views', 'reach', 'ig_reels_avg_watch_time', 'reels_skip_rate',
           'saved', 'shares')

class Problem(Exception):
    pass

class PostTimeout(Problem):
    pass

class ApiError(Problem):
    def __init__(self, message, code=None, status=None):
        super().__init__(message)
        self.code, self.status = code, status

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Problem('Instagram error: unexpected redirect')

OPENER = urllib.request.build_opener(NoRedirect())

def digits(value):
    value = str(value)
    if not re.fullmatch(r'[0-9]+', value):
        raise Problem('Instagram error: invalid account or media id')
    return value

def profile_id():
    try:
        text = Path('profile.md').read_text(encoding='utf-8')
    except OSError:
        raise Problem('not connected: profile.md is missing')
    match = re.search(r'^\s*(?:-\s*)?instagram id:\s*(\d+)\s*$', text,
                      re.I | re.M)
    if not match:
        raise Problem('not connected: Instagram id is missing from profile.md')
    return digits(match.group(1))

def key_quote(value):
    if '\n' in value or '\r' in value or '\0' in value:
        raise Problem('Instagram error: invalid credential')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'

def save(account, data):
    password = json.dumps(data, separators=(',', ':'), ensure_ascii=True)
    command = 'add-generic-password -U -s {} -a {} -j {} -w {}\n'.format(
        key_quote(SERVICE), key_quote(account), key_quote(dt.date.today().isoformat()),
        key_quote(password))
    try:
        result = subprocess.run(['/usr/bin/security', '-i'], input=command, text=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        raise Problem('not connected: Keychain is unavailable')
    if result.returncode:
        raise Problem('not connected: could not save in Keychain')
    if load(account) != data:
        raise Problem('not connected: could not save in Keychain')

def load(account):
    try:
        p = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', SERVICE,
                            '-a', account, '-w'], capture_output=True, text=True,
                           timeout=30)
        if p.returncode:
            raise Problem('not connected: connect Instagram first')
        data = json.loads(p.stdout)
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (OSError, subprocess.TimeoutExpired):
        raise Problem('not connected: Keychain is unavailable')
    except (ValueError, TypeError):
        raise Problem('not connected: connect Instagram again')

def delete(account):
    try:
        result = subprocess.run(['/usr/bin/security', 'delete-generic-password',
                                 '-s', SERVICE, '-a', account],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        raise Problem('not connected: could not remove temporary Keychain item')
    if result.returncode:
        raise Problem('not connected: could not remove temporary Keychain item')

def request(path, token=None, params=None, data=None, upload=False,
            retry=True, secrets=()):
    # Overrides are restricted to the local fake server, never an arbitrary host.
    parsed = urllib.parse.urlsplit(BASE)
    if BASE != 'https://graph.facebook.com' and not (
        parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1')
        and not parsed.username and not parsed.password and not parsed.path):
        raise Problem('Instagram error: invalid API address')
    if upload:
        url = ('https://rupload.facebook.com' if BASE == 'https://graph.facebook.com'
               else BASE) + path
    else:
        url = BASE + '/' + VERSION + path
    if params:
        url += '?' + urllib.parse.urlencode(params)
    headers = {}
    if token:
        headers['Authorization'] = ('OAuth ' if upload else 'Bearer ') + token
    if upload:
        headers.update({'offset': '0', 'file_size': str(len(data)),
                        'Content-Type': 'application/octet-stream'})
    elif data is not None:
        data = urllib.parse.urlencode(data).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    for attempt in range(3 if retry else 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with OPENER.open(req, timeout=30) as response:
                return json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode('utf-8')).get('error', {})
                message = str(detail.get('message', 'request failed'))
                code = detail.get('code')
            except (ValueError, AttributeError):
                message, code = 'request failed', None
            for secret in (token, *secrets):
                if secret:
                    message = message.replace(secret, '[removed]')
            message = ' '.join(message.split())[:300]
            if retry and attempt < 2 and (e.code == 429 or e.code >= 500):
                try:
                    delay = min(30, max(0, float(e.headers.get('Retry-After', 2 ** attempt))))
                except ValueError:
                    delay = 2 ** attempt
                time.sleep(delay)
                continue
            if code in (102, 190):
                raise Problem('token expired: connect Instagram again')
            raise ApiError('Instagram error: ' + message, code, e.code)
        except (urllib.error.URLError, TimeoutError, OSError):
            if retry and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise Problem('Instagram error: connection failed')
        except (ValueError, UnicodeError):
            raise Problem('Instagram error: invalid response')

def exchange(data):
    result = request('/oauth/access_token', params={
        'grant_type': 'fb_exchange_token', 'client_id': data['app_id'],
        'client_secret': data['app_secret'], 'fb_exchange_token': data['user_token']},
        secrets=(data['app_secret'], data['user_token']))
    try:
        token, seconds = result['access_token'], int(result['expires_in'])
        if not isinstance(token, str) or not token or seconds <= 0:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise Problem('Instagram error: invalid token response')
    data['user_token'] = token
    data['expires_at'] = time.time() + seconds

def pages(token):
    pages_found = []
    after = None
    seen = set()
    for _ in range(100):
        params = {'fields': 'id,access_token,instagram_business_account', 'limit': 100}
        if after:
            params['after'] = after
        result = request('/me/accounts', token, params)
        for page in result.get('data', []):
            ig = page.get('instagram_business_account') or {}
            if ig.get('id') and page.get('access_token'):
                account = digits(ig['id'])
                pages_found.append((account, page['access_token']))
        paging = result.get('paging') or {}
        if not paging.get('next'):
            break
        after = (paging.get('cursors') or {}).get('after')
        if not isinstance(after, str) or not after or after in seen:
            break
        seen.add(after)
    return pages_found

def page_for(account, token):
    for page_id, page_token in pages(token):
        if page_id == account:
            return page_token
    raise Problem('not connected: no Facebook Page linked to this Instagram account')

def identity(account, token):
    result = request('/' + account, token, {'fields': 'id,username'})
    if str(result.get('id')) != account or not result.get('username'):
        raise Problem('not connected: Instagram account does not match this folder')
    return str(result['username'])

def credentials():
    # The stdin route exists only for isolated local tests.
    parsed = urllib.parse.urlsplit(BASE)
    if os.environ.get('IG_CONNECT_STDIN') == '1':
        if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost')
                or SERVICE != 'reels-kit-instagram-test'):
            raise Problem('not connected: test input is unavailable')
        try:
            return json.load(sys.stdin)
        except ValueError:
            raise Problem('not connected: invalid connection details')
    values = {}
    deadline = time.monotonic() + 480
    for key, label in (('user_token', 'Facebook user token'),
                       ('app_id', 'Meta app ID'), ('app_secret', 'Meta app secret')):
        script = ('text returned of (display dialog "Paste your ' + label +
                  '" default answer "" with hidden answer)')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Problem('not connected: time ran out; open all three values and try again')
        try:
            result = subprocess.run(['/usr/bin/osascript', '-e', script],
                                    capture_output=True, text=True, timeout=remaining)
        except subprocess.TimeoutExpired:
            raise Problem('not connected: time ran out; open all three values and try again')
        except OSError:
            raise Problem('not connected: could not open the connection window')
        if result.returncode:
            raise Problem('not connected: connection cancelled')
        values[key] = result.stdout.strip()
    return values

def connection_key():
    return 'connect-' + hashlib.sha256(os.fsencode(Path.cwd().resolve())).hexdigest()

def connect(account=None):
    staged = account is not None
    if account is None:
        try:
            data = credentials()
            data = {'user_token': data['user_token'].strip(),
                    'app_id': digits(data['app_id'].strip()),
                    'app_secret': data['app_secret'].strip()}
            if not all(isinstance(v, str) and v for v in data.values()):
                raise ValueError()
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Problem('not connected: invalid connection details')
        exchange(data)
        found = pages(data['user_token'])
        if not found:
            raise Problem('not connected: no Facebook Page linked to an Instagram account')
        accounts = {}
        for page_id, page_token in found:
            if page_id not in accounts:
                accounts[page_id] = {'username': identity(page_id, data['user_token']),
                                     'page_token': page_token}
        data['accounts'] = accounts
        if len(accounts) > 1:
            save(connection_key(), data)
            for page_id, entry in accounts.items():
                print('account ' + page_id + ' @' + entry['username'])
            print('Choose an account and run connect with its id.')
            return
        account = next(iter(accounts))
    else:
        account = digits(account)
        data = load(connection_key())
    accounts = data.pop('accounts', {})
    if account not in accounts:
        raise Problem('not connected: choose an account from the list')
    data['page_token'] = accounts[account]['page_token']
    data['page_for_publish'] = False
    save(account, data)
    print('ok ' + account + ' @' + accounts[account]['username'])
    if staged:
        try:
            delete(connection_key())
        except Problem:
            print('connected, but the temporary Keychain item could not be removed')

def check(account, data):
    try:
        remaining = float(data['expires_at']) - time.time()
        if remaining <= 0:
            raise Problem('token expired: connect Instagram again')
        if remaining < 10 * 86400:
            exchange(data)
            data['page_token'] = page_for(account, data['user_token'])
            save(account, data)
        username = identity(account, data['user_token'])
    except (KeyError, ValueError, TypeError):
        raise Problem('not connected: connect Instagram again')
    return username

def publishing(account, data, path, body, upload=False):
    token = data['page_token'] if data.get('page_for_publish') else data['user_token']
    try:
        return request(path, token, data=body, upload=upload, retry=False)
    except ApiError as e:
        if data.get('page_for_publish') or e.code not in (10, 200, 201, 202, 203, 294):
            raise
        # Persist the preference before the side effect. A Keychain failure must
        # never hide a successful publish.
        data['page_for_publish'] = True
        save(account, data)
        return request(path, data['page_token'], data=body, upload=upload, retry=False)

def pending_path(account):
    return Path('.instagram-pending-' + digits(account) + '.json')

def write_pending(path, record, create=False):
    try:
        with path.open('x' if create else 'w', encoding='utf-8') as f:
            json.dump(record, f)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        raise Problem('Instagram error: previous post needs reconciliation')
    except OSError:
        raise Problem('Instagram error: could not save posting state')

def read_pending(account):
    try:
        record = json.loads(pending_path(account).read_text(encoding='utf-8'))
        if record.get('account') != account:
            raise ValueError()
        return record
    except (OSError, ValueError, AttributeError):
        raise Problem('Instagram error: posting state needs manual review')

def reconcile(account, data):
    record = read_pending(account)
    if record.get('media_id'):
        print('posted ' + digits(record['media_id']))
        return
    if not record.get('container'):
        raise Problem('Instagram error: posting state needs manual review')
    container = digits(record['container'])
    token = data['page_token'] if data.get('page_for_publish') else data['user_token']
    status = request('/' + container, token, {'fields': 'status_code'}).get('status_code')
    if status == 'PUBLISHED':
        matches = []
        start, caption = record.get('started_at'), record.get('caption')
        if isinstance(start, (int, float)) and isinstance(caption, str):
            after, seen = None, set()
            for _ in range(100):
                params = {'fields': 'id,caption,timestamp', 'limit': 100}
                if after:
                    params['after'] = after
                result = request('/' + account + '/media', token, params)
                for item in result.get('data', []):
                    try:
                        stamp = dt.datetime.fromisoformat(item['timestamp'].replace('Z', '+00:00'))
                        if (stamp.tzinfo and start - 60 <= stamp.timestamp() <= start + 600
                                and item.get('caption', '').strip() == caption.strip()):
                            matches.append(digits(item['id']))
                    except (AttributeError, KeyError, TypeError, ValueError, Problem):
                        continue
                paging = result.get('paging') or {}
                if not paging.get('next'):
                    break
                after = (paging.get('cursors') or {}).get('after')
                if not isinstance(after, str) or not after or after in seen:
                    matches = []
                    break
                seen.add(after)
            else:
                matches = []
        if len(matches) == 1:
            print('posted ' + matches[0])
        else:
            print('published, but media id uncertain: check Instagram before clearing')
    elif status == 'FINISHED' and record.get('publish_sent') is not False:
        print('post uncertain: check Instagram before clearing this post')
    elif status in ('FINISHED', 'ERROR', 'EXPIRED', 'IN_PROGRESS'):
        print('not posted: clear the posting state before trying again')
    else:
        print('post uncertain: check Instagram before clearing this post')

def clear_pending(account):
    try:
        pending_path(account).unlink()
    except OSError:
        raise Problem('Instagram error: could not clear posting state')
    print('posting state cleared')

def post(account, data, filename, caption_file, trial):
    def timed_out(signum, frame):
        raise PostTimeout('Instagram error: posting time ran out')
    previous = signal.signal(signal.SIGALRM, timed_out)
    signal.setitimer(signal.ITIMER_REAL, 540)
    try:
        return _post(account, data, filename, caption_file, trial)
    except PostTimeout:
        if pending_path(account).exists():
            raise PostTimeout('Instagram error: posting time ran out; run reconcile before trying again')
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)

def _post(account, data, filename, caption_file, trial):
    check(account, data)
    try:
        root = Path('reels').resolve(strict=True)
        file = Path(filename).resolve(strict=True)
        if root not in file.parents or not file.is_file():
            raise ValueError()
        video = file.read_bytes()
        caption = Path(caption_file).read_text(encoding='utf-8')
    except (OSError, ValueError):
        raise Problem('file refused: choose a video inside reels/')
    fields = {'media_type': 'REELS', 'upload_type': 'resumable', 'caption': caption}
    if trial:
        fields['trial_params'] = json.dumps({'graduation_strategy': 'MANUAL'})
    path = pending_path(account)
    record = {'account': account, 'file': str(file), 'trial': trial,
              'caption': caption, 'started_at': time.time(), 'publish_sent': False}
    write_pending(path, record, create=True)
    try:
        result = publishing(account, data, '/' + account + '/media', fields)
        container = digits(result.get('id', ''))
    except PostTimeout:
        try:
            path.unlink()
        except OSError:
            raise Problem('Instagram error: could not clear posting state')
        raise PostTimeout('Instagram error: upload setup timed out; no reel was posted, try again')
    except Problem:
        try:
            path.unlink()
        except OSError:
            raise Problem('Instagram error: could not clear posting state')
        raise
    record['container'] = container
    write_pending(path, record)
    publishing(account, data, '/ig-api-upload/' + VERSION + '/' + container, video, True)
    wait = 5
    while True:
        state = request('/' + container, data['page_token'] if data.get('page_for_publish')
                        else data['user_token'], {'fields': 'status_code,status'})
        status = state.get('status_code')
        if status == 'FINISHED':
            break
        if status in ('ERROR', 'EXPIRED'):
            message = str(state.get('status', status))
            for secret in (data['user_token'], data['page_token'], data['app_secret']):
                message = message.replace(secret, '[removed]')
            raise Problem('Instagram error: ' + ' '.join(message.split())[:300])
        time.sleep(wait)
        wait = min(wait * 1.5, 30)
    record['publish_sent'] = True
    write_pending(path, record)
    result = publishing(account, data, '/' + account + '/media_publish',
                        {'creation_id': container})
    media_id = digits(result.get('id', ''))
    record['media_id'] = media_id
    try:
        write_pending(path, record)
    except Problem:
        # The post exists even if recording the result failed.
        pass
    print('posted ' + media_id)

def insights(data, media):
    for metric in METRICS:
        try:
            result = request('/' + media + '/insights', data['user_token'],
                             {'metric': metric})
            value = result['data'][0]['values'][0]['value']
            if not isinstance(value, (int, float)):
                raise ValueError()
        except (ApiError, KeyError, IndexError, ValueError, TypeError):
            value = 'unavailable'
        print(metric, value)

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    c = sub.add_parser('connect'); c.add_argument('id', nargs='?')
    sub.add_parser('check')
    sub.add_parser('reconcile')
    sub.add_parser('clear-pending')
    p = sub.add_parser('post'); p.add_argument('video'); p.add_argument('--caption-file', required=True); p.add_argument('--trial', action='store_true')
    i = sub.add_parser('insights'); i.add_argument('id')
    args = parser.parse_args()
    if args.command == 'connect':
        connect(args.id); return
    account = profile_id()
    if args.command == 'clear-pending':
        clear_pending(account); return
    data = load(account)
    if args.command == 'check':
        print('ok @' + check(account, data))
    elif args.command == 'reconcile':
        reconcile(account, data)
    elif args.command == 'clear-pending':
        clear_pending(account)
    elif args.command == 'post':
        post(account, data, args.video, args.caption_file, args.trial)
    else:
        check(account, data)
        insights(data, digits(args.id))

if __name__ == '__main__':
    try:
        main()
    except Problem as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
