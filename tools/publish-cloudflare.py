"""Deploy the published GitHub feed as Cloudflare Workers static assets."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
WORKER = 'eungmo-feed'
SUBDOMAIN = 'eungmo-note'
ORIGIN = f'https://{WORKER}.{SUBDOMAIN}.workers.dev'
VAULT = Path(r'C:\CORE\shared\stockwiv\통신허브\공용코드\키넣기도구')
WRANGLER = 'wrangler@4.169.0'


def cloudflare_env():
    account = os.environ.get('CLOUDFLARE_ACCOUNT_ID')
    token = os.environ.get('CLOUDFLARE_API_TOKEN') or os.environ.get('CLOUDFLARE_FEED_DEPLOY_TOKEN')
    if os.name == 'nt' and not (account and token):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(VAULT))
        import keyvault
        account, token = keyvault.read('토스인앱-운영-클라우드플레어-배포')
    if not (account and token):
        raise RuntimeError('Cloudflare deployment credentials are missing from the publisher process.')
    return dict(os.environ, CLOUDFLARE_ACCOUNT_ID=account, CLOUDFLARE_API_TOKEN=token,
                WRANGLER_SEND_METRICS='false', CI='true')


def git(*args):
    env = os.environ.copy()
    # The scheduled runner also handles the app repository, which uses a different key.
    ssh = subprocess.check_output(['git', 'config', '--local', '--get', 'core.sshCommand'],
                                  cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip() if os.name == 'nt' else ''
    if ssh:
        env['GIT_SSH_COMMAND'] = ssh
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, text=True).strip()


def published_revision():
    git('fetch', '--quiet', 'origin', 'refs/heads/main:refs/remotes/origin/main')
    return git('rev-parse', 'refs/remotes/origin/main')


def deployed_revision():
    try:
        request = Request(f'{ORIGIN}/feed-revision.txt', headers={
            'Cache-Control': 'no-cache', 'User-Agent': 'eungmo-feed-publisher/1.0',
        })
        with urlopen(request, timeout=10) as response:
            return response.read(128).decode('ascii').strip()
    except (URLError, TimeoutError, UnicodeError):
        return None


def confirm_account(env):
    account = env['CLOUDFLARE_ACCOUNT_ID']
    request = Request(f'https://api.cloudflare.com/client/v4/accounts/{account}/workers/subdomain',
                      headers={'Authorization': f"Bearer {env['CLOUDFLARE_API_TOKEN']}"})
    with urlopen(request, timeout=15) as response:
        if json.load(response).get('result', {}).get('subdomain') != SUBDOMAIN:
            raise RuntimeError('Cloudflare account does not own the expected workers.dev subdomain.')


def deploy(revision, env, npx):
    with tempfile.TemporaryDirectory(prefix='eungmo-feed-') as temporary:
        work = Path(temporary)
        archive = work / 'feed.zip'
        # GitHub Pages serves LF bytes. Keep the publishing machine's checkout setting out of the archive.
        git('-c', 'core.autocrlf=false', 'archive', '--format=zip', '-o', str(archive), revision)
        with ZipFile(archive) as bundle:
            bundle.extractall(work / 'assets')
        (work / 'assets' / 'feed-revision.txt').write_bytes((revision + '\n').encode('ascii'))
        config = {
            'name': WORKER,
            'main': './assets/worker/agent-feed.mjs',
            'compatibility_date': '2026-11-29',
            'workers_dev': True,
            'preview_urls': False,
            'assets': {'directory': './assets', 'binding': 'ASSETS', 'run_worker_first': ['/agent.json'],
                       'html_handling': 'none', 'not_found_handling': 'none'},
        }
        (work / 'wrangler.json').write_text(json.dumps(config), encoding='utf-8')
        result = subprocess.run([npx, '--yes', '--package', WRANGLER, '--', 'wrangler', 'deploy',
                                 '--config', 'wrangler.json'], cwd=work, env=env, text=True,
                                encoding='utf-8', errors='replace', capture_output=True, timeout=240)
        if result.returncode:
            for line in (result.stdout + result.stderr).splitlines():
                print(line.replace(env['CLOUDFLARE_API_TOKEN'], '[REDACTED]'), file=sys.stderr)
            raise RuntimeError(f'Wrangler exited with status {result.returncode}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--push', action='store_true', help='Push the current reviewed commit to main first.')
    args = parser.parse_args()
    if not args.push:
        revision = published_revision()
        if deployed_revision() == revision:
            print(f'Cloudflare already serves {revision}.', flush=True)
            return
    env = cloudflare_env()
    npx = shutil.which('npx.cmd' if os.name == 'nt' else 'npx')
    if not npx:
        raise RuntimeError('Node.js and npx are required for Cloudflare deployment.')
    confirm_account(env)
    if args.push:
        git('push', 'origin', 'HEAD:refs/heads/main')
    for _ in range(3):
        revision = published_revision()
        if deployed_revision() != revision:
            deploy(revision, env, npx)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if deployed_revision() == revision:
                break
            time.sleep(3)
        else:
            raise RuntimeError(f'Cloudflare has not confirmed the published revision {revision}.')
        if published_revision() == revision:
            print(f'Cloudflare serves {revision} at {ORIGIN}.', flush=True)
            return
    raise RuntimeError('GitHub main changed during multiple deployments. Rerun to synchronize it.')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, KeyError, ImportError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
