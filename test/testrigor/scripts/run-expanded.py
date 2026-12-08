"""Run saved Dolibarr cases serially, with verified disposable baseline recreation."""

import argparse
import hashlib
import json
import os
import pathlib
import re
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Suite:
    """Read-only MCP access; this runner never mutates saved definitions/settings."""

    allowed = {
        'get_test_case', 'list_test_cases', 'list_rules', 'list_runs',
        'list_run_test_cases', 'get_execution_details',
    }

    def __init__(self, token, suite):
        self.suite = suite
        self.index = 0
        self.headers = {'personal-access-token': token, 'Content-Type': 'application/json',
                        'Accept': 'application/json, text/event-stream'}
        initial = self.request('initialize', {
            'protocolVersion': '2025-03-26', 'capabilities': {},
            'clientInfo': {'name': 'dolibarr-expanded-browser', 'version': '1.0'},
        })
        self.headers['mcp-protocol-version'] = initial['protocolVersion']
        self.request('notifications/initialized', None, notification=True)

    def request(self, method, params, notification=False):
        self.index += 1
        payload = {'jsonrpc': '2.0', 'method': method}
        if params is not None:
            payload['params'] = params
        if not notification:
            payload['id'] = self.index
        request = urllib.request.Request('https://api2.testrigor.com/api/v1/mcp',
                                         json.dumps(payload).encode(), self.headers)
        for attempt in range(6):
            try:
                with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
                    if response.headers.get('mcp-session-id'):
                        self.headers['mcp-session-id'] = response.headers['mcp-session-id']
                    body = response.read().decode()
                break
            except urllib.error.HTTPError as error:
                if error.code not in (429, 502, 503, 504) or attempt == 5:
                    raise
                # All permitted operations are read-only, including tools/call.
                delay = error.headers.get('Retry-After', '')
                time.sleep(min(30, int(delay)) if delay.isdigit() else min(30, 5 * (attempt + 1)))
        if notification:
            return None
        messages = [json.loads(body)] if body.lstrip().startswith('{') else [
            json.loads(line[5:].strip()) for line in body.splitlines() if line.startswith('data:')]
        message = next(m for m in messages if m.get('id') == self.index)
        if message.get('error'):
            raise RuntimeError('MCP request failed; credentials withheld')
        return message['result']

    def call(self, name, **arguments):
        if name not in self.allowed:
            raise ValueError('Read-only runner operation rejected')
        result = self.request('tools/call', {
            'name': name, 'arguments': dict(arguments, testSuiteId=self.suite)})
        if result.get('isError'):
            raise RuntimeError('Read-only suite operation failed: ' + name)
        return json.loads(next(c['text'] for c in result['content'] if c['type'] == 'text'))

    def rows(self, name, key, **arguments):
        rows = []
        for page in range(100):
            result = self.call(name, page=page, pageSize=100, **arguments)
            rows.extend(result[key])
            if page + 1 >= result.get('total_pages', 1):
                return rows
        raise RuntimeError('Pagination bound exceeded')

    def idle(self):
        runs = self.rows('list_runs', 'runs')
        if any(r.get('status') not in ('Finished', 'Canceled', 'Cancelled', 'Failed') for r in runs):
            raise RuntimeError('Suite has an active or unknown run; preserve deployment')
        return runs


def norm(text):
    return text.replace('\r\n', '\n').rstrip('\n')


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def verify_report(xml, case_id, suite, task, code, single_branch=None, target=None):
    """Fail closed on stale, skipped, anonymous, wrong-scope or failed JUnit."""
    try:
        tree = ET.fromstring(xml)
        nodes = list(tree.iter('testcase'))
        if code != 0 or tree.tag != 'testsuites' or len(nodes) != 1 or tree.get('tests') != '1':
            return False
        suites = tree.findall('testsuite')
        if len(suites) != 1 or suites[0].get('tests') != '1' or suites[0].get('failures') != '0':
            return False
        if any(list(tree.iter(tag)) for tag in ('failure', 'error', 'skipped')):
            return False
        if any(int(n.get(k, '0')) != 0 for n in (tree, *suites)
               for k in ('failures', 'errors', 'skipped')):
            return False
        properties = {key: [n.get('value') for n in tree.iter() if n.get('name') == key]
                      for key in ('testCaseUuid', 'testSuiteId', 'taskId', 'branchName', 'commit', 'siteUrl')}
        return (nodes[0].get('status') == 'success'
                and properties['testCaseUuid'] == [case_id]
                and properties['testSuiteId'] == [suite]
                and properties['taskId'] == [task]
                and (target is None or properties['siteUrl'] == [target])
                and (properties['branchName'] == [single_branch] if single_branch else
                     properties['branchName'] in ([], ['']))
                and (properties['commit'] == [single_branch] if single_branch else
                     properties['commit'] in ([], [''])))
    except (ET.ParseError, ValueError, TypeError):
        return False


def case_rule_names(steps, rules):
    """Names which testRigor may add as labels after executing nested rules."""
    definitions = {r['name']: r['steps'] for r in rules}
    found = set()

    def visit(body):
        for line in body.splitlines():
            name = line.strip()
            if name in definitions and name not in found:
                found.add(name)
                visit(definitions[name])

    visit(steps)
    return found


def saved_scope(client, cases, rules, identities):
    actual = client.rows('list_test_cases', 'test_cases')
    saved_rules = client.rows('list_rules', 'rules')
    if {c['description'] for c in actual} != {c['description'] for c in cases}:
        raise RuntimeError('Saved case scope differs from source')
    if {r['name'] for r in saved_rules} != {r['name'] for r in rules}:
        raise RuntimeError('Saved rule scope differs from source')
    record = {'cases': [], 'rules': []}
    for case in cases:
        saved = next(c for c in actual if c['description'] == case['description'])
        detail = client.call('get_test_case', testCaseUuid=saved['uuid'])
        authored_labels = set(case['labels'])
        allowed_labels = authored_labels | case_rule_names(case['customSteps'], rules)
        actual_labels = set(saved.get('labels', []))
        if (saved['uuid'] != identities[case['description']] or saved.get('disabled')
                or norm(detail['custom_steps']) != norm(case['customSteps'])
                or not authored_labels <= actual_labels <= allowed_labels
                or any(detail.get(k) for k in ('dataset_id', 'dataset_name'))):
            raise RuntimeError('Saved case body, identity or bindings differ: ' + case['description'])
        record['cases'].append({'name': case['description'], 'uuid': saved['uuid'],
                                'steps_sha256': digest(norm(detail['custom_steps'])),
                                'authored_labels': sorted(authored_labels),
                                'allowed_rule_labels': sorted(allowed_labels - authored_labels)})
    for rule in rules:
        saved = next(r for r in saved_rules if r['name'] == rule['name'])
        if (norm(saved['steps']) != norm(rule['steps'])
                or set(saved.get('labels', [])) != set(rule.get('labels', []))
                or saved.get('auto_apply_rule') or saved.get('auto_apply_at_first_steps')):
            raise RuntimeError('Saved rule differs: ' + rule['name'])
        record['rules'].append({'name': rule['name'], 'steps_sha256': digest(norm(rule['steps']))})
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', required=True, type=pathlib.Path)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    args = parser.parse_args()
    repo = pathlib.Path(__file__).resolve().parents[3]
    output = args.output.resolve()
    if output.is_relative_to(repo):
        raise ValueError('Keep evidence and private runtime outside the checkout')
    output.mkdir(parents=True, exist_ok=False)
    project = os.environ['DOLI_E2E_PROJECT']
    if (not re.fullmatch(r'dolibarr-e2e-expanded-[a-z0-9-]+', project)
            or os.environ.get('DOLI_E2E_CONFIRM_RESET') != project):
        raise ValueError('An explicitly confirmed, dedicated expanded project is required')
    port = int(os.environ['DOLI_E2E_PORT'])
    target = 'http://127.0.0.1.sslip.io:' + str(port) + '/'
    if {v[4][0] for v in socket.getaddrinfo('127.0.0.1.sslip.io', port,
                                          type=socket.SOCK_STREAM)} != {'127.0.0.1'}:
        raise ValueError('Target alias is not loopback-only')
    env_path = pathlib.Path(os.environ['DOLI_E2E_ENV_FILE']).resolve()
    if env_path.is_relative_to(repo):
        raise ValueError('Private env must be outside checkout')
    values = dict(line.split('=', 1) for line in env_path.read_text().splitlines() if '=' in line)
    token = os.environ['TESTRIGOR_API_KEY'].strip()
    if not token:
        raise ValueError('Missing private token')
    secrets = [token, *values.values()]

    def redact(text):
        for secret in sorted(secrets, key=len, reverse=True):
            if secret:
                text = text.replace(secret, '[REDACTED]')
        return text

    def command(argv, input=None):
        result = subprocess.run(argv, cwd=repo, input=input, capture_output=True, text=True,
                                encoding='utf-8', errors='replace')
        if result.returncode:
            raise RuntimeError(redact('Command failed: ' + str(argv[:3]) + '\n' + result.stderr[-2000:]))
        return result.stdout.strip()

    def save(path, data):
        path.write_text(redact(json.dumps(data, indent=2) + '\n'), encoding='utf-8')

    parse_js = """const {createRequire}=require('node:module');
    const load=createRequire(process.argv[1]);const p=load('./dist/util/parser.js');
    Promise.all([p.parseTestCases('test/testrigor/{test-cases,extended/test-cases,guides}/*.yaml'),
    p.parseRules('test/testrigor/{rules,extended/rules}/*.txt')])
    .then(x=>console.log(JSON.stringify(x))).catch(e=>{console.error(e.message);process.exit(1)});"""
    cases, rules = json.loads(command(['node', '-e', parse_js, str(args.cli.resolve().parents[1] / 'package.json')]))
    identities = json.loads(os.environ['TESTRIGOR_EXPANDED_CASE_UUIDS'])
    if (len(cases) != 8 or len(rules) != 8 or len(identities) != 8
            or set(identities) != {c['description'] for c in cases}
            or len(set(identities.values())) != 8
            or any(str(uuid.UUID(v)) != v for v in identities.values())):
        raise ValueError('Expected exact eight-case/eight-rule identities')
    suite = os.environ['TESTRIGOR_SUITE_ID']
    if not re.fullmatch(r'[A-Za-z0-9]{8,64}', suite):
        raise ValueError('Invalid suite identity')
    client = Suite(token, suite)
    client.idle()
    before = saved_scope(client, cases, rules, identities)
    save(output / 'saved-before.json', before)
    web = project + '-web-1'
    container = json.loads(command(['docker', 'inspect', web]))[0]
    image = container['Image']

    def owned():
        state = json.loads(command(['docker', 'inspect', web]))[0]
        if (state['Config']['Labels']['com.docker.compose.project'] != project
                or state['Image'] != image
                or state['NetworkSettings']['Ports']['80/tcp'] != [
                    {'HostIp': '127.0.0.1', 'HostPort': str(port)}]):
            raise RuntimeError('Deployment ownership, image or port changed')
        volumes = command(['docker', 'volume', 'ls', '--filter',
                           'label=com.docker.compose.project=' + project, '--format', '{{.Name}}']).splitlines()
        if not volumes or any(not v.startswith(project + '_') for v in volumes):
            raise RuntimeError('Unknown volume ownership')

    # Pin the already installed image across every reset; never rebuild mid-batch.
    overlay = output / 'deployment.json'
    save(overlay, {'services': {'web': {'image': image}}})
    child = os.environ.copy()
    child['DOLI_E2E_SOURCE_REVISION'] = command(['git', 'rev-parse', 'HEAD'])
    for key in ('TR_BRANCH', 'TR_COMMIT', 'NODE_OPTIONS'):
        child.pop(key, None)
    compose = ['docker', 'compose', '--project-name', project, '--env-file', str(env_path),
               '-f', str(repo / 'test/testrigor/compose.yaml'), '-f', str(overlay)]

    def compose_run(*argv):
        result = subprocess.run([*compose, *argv], env=child, capture_output=True, text=True,
                                encoding='utf-8', errors='replace')
        if result.returncode:
            raise RuntimeError(redact('Owned deployment command failed: ' + result.stderr[-2000:]))

    def fixture(mode):
        owned()
        return json.loads(command(['docker', 'exec', '-e', 'DOLI_E2E_FIXTURE_URL=' + target.rstrip('/'),
                                   web, 'php', '/opt/e2e/expanded-fixtures.php', mode]))

    def baseline():
        state = fixture('status')
        if (state.get('stock') != 100 or state.get('bank_balance') != 0
                or any(v != 0 for k, v in state.items() if k not in ('stock', 'bank_balance'))):
            raise RuntimeError('Baseline is not clean; no browser started')
        return state

    manifest = {'suite': suite, 'target': target, 'saved_only': True, 'supplied_branch': None,
                'execution_branch_strategy': 'CLI native single-test-execution-<UUID>',
                'harness_sha': command(['git', 'rev-parse', 'HEAD']),
                'htdocs_tree': command(['git', 'rev-parse', 'HEAD:htdocs']),
                'image': image, 'cli_version': command(['node', str(args.cli), '--version']),
                'node_version': command(['node', '--version']),
                'files': {str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in (repo / 'test/testrigor').rglob('*') if p.is_file()},
                'cases': [], 'complete': False}
    save(output / 'manifest.json', manifest)
    baseline()
    for case in sorted(cases, key=lambda c: c['description']):
        previous = {r['task_id'] for r in client.idle()}
        prefix = case['description'].split(' ', 1)[0]
        folder = output / prefix
        folder.mkdir()
        save(folder / 'baseline-before.json', baseline())
        case_id = identities[case['description']]
        print('START ' + prefix, flush=True)
        variables = {'e2eUsername': 'e2e_admin', 'e2ePassword': values['DOLI_E2E_ADMIN_PASSWORD'],
                     'e2eProductId': '1', 'e2eProductRef': 'DOLI-E2E-JOURNEY-PRODUCT',
                     'e2eProductOption': 'DOLI-E2E-JOURNEY-PRODUCT',
                     'e2eWarehouseOption': 'DOLI-E2E-WH', 'e2eBankAccountOption': 'E2E-BANK'}
        with tempfile.TemporaryDirectory(prefix='dolibarr-expanded-private-', dir=output.parent) as private:
            private = pathlib.Path(private)
            runtime = private / 'variables.json'
            runtime.write_text(json.dumps(variables), encoding='utf-8')
            runtime.chmod(0o600)
            report = private / 'junit.xml'
            argv = ['node', str(args.cli), 'test-suite', 'run', suite, '--localhost', '--url', target,
                    '--test-case-uuid', case_id, '--variables-path', str(runtime),
                    '--junit-report-save-path', str(report)]
            with (folder / 'cli.log').open('w', encoding='utf-8') as log:
                proc = subprocess.Popen(argv, env=child, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding='utf-8', errors='replace', cwd=repo)
                for line in proc.stdout:
                    log.write(redact(line))
                    log.flush()
                code = proc.wait()
            xml = redact(report.read_text(encoding='utf-8')) if report.exists() else ''
            (folder / 'junit.xml').write_text(xml, encoding='utf-8')
        fresh = [r for r in client.idle() if r['task_id'] not in previous]
        if len(fresh) != 1:
            raise RuntimeError('Ambiguous or absent terminal run; preserve deployment')
        run = fresh[0]
        task = run['task_id']
        remote = client.rows('list_run_test_cases', 'test_cases', taskId=task)
        single_branch = 'single-test-execution-' + case_id
        identity_ok = (len(remote) == 1 and remote[0]['test_case_uuid'] == case_id
                       and remote[0]['name'] == case['description']
                       and len(remote[0].get('executions', [])) == 1
                       and run.get('branch_name') == single_branch)
        flow_errors = []
        if identity_ok:
            flow = remote[0]['executions'][0]
            detail = client.call('get_execution_details', taskId=task, testCaseUuid=case_id,
                                 flowUuid=flow['flow_uuid'], includeScreenshots=False)
            flow_errors = [{'step': s.get('step'), 'status': s.get('status')}
                           for s in detail.get('steps', [])
                           if s.get('errors') or any(s.get(k) in ('Failed', 'Error', 'Warning')
                                                    for k in ('status', 'original_status'))]
        passed = (identity_ok and verify_report(xml, case_id, suite, task, code, single_branch, target)
                  and run.get('success') is True and remote[0]['status'] == 'Passed'
                  and remote[0]['executions'][0]['status'] == 'Passed' and not flow_errors)
        result = {'name': case['description'], 'uuid': case_id, 'task_id': task,
                  'url': 'https://app.testrigor.com/test-suites/' + suite + '/runs/' + task,
                  'cli_exit': code, 'identity_ok': identity_ok, 'cli_single_case_branch': single_branch,
                  'flow_errors': flow_errors,
                  'passed': passed, 'inventory_after': fixture('status')}
        save(folder / 'result.json', result)
        print(json.dumps(result), flush=True)
        client.idle()
        owned()
        compose_run('down', '--volumes')
        compose_run('up', '-d', '--no-build', '--wait', '--wait-timeout', '180')
        command(['docker', 'exec', web, 'bash', '/opt/e2e/provision.sh', 'install'])
        prepared = fixture('setup')
        if prepared['product_id'] != 1:
            raise RuntimeError('Fixture identity differs')
        command(['docker', 'exec', web, 'chown', '-R', 'www-data:www-data', '/var/www/documents'])
        save(folder / 'cleanup.json', baseline())
        result['cleanup_verified'] = True
        manifest['cases'].append(result)
        save(output / 'manifest.json', manifest)
        if not passed:
            raise RuntimeError('Case failed; stopped after verified cleanup: ' + prefix)
    after = saved_scope(client, cases, rules, identities)
    save(output / 'saved-after.json', after)
    if before != after:
        raise RuntimeError('Saved definitions changed during execution')
    manifest.update(complete=True, saved_content_unchanged=True, final_baseline=baseline())
    save(output / 'manifest.json', manifest)
    print('COMPLETE eight saved cases passed; all cleanups verified', flush=True)


if __name__ == '__main__':
    main()
