#!/usr/bin/env bash
# Copyright (C) 2026 AntonioVCruz <54753874+AntonioVCruz@users.noreply.github.com>
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo_dir=$(cd -- "$script_dir/../../.." && pwd)
if [[ ${1:-install} == check-gates ]]; then
	# Load only validator definitions; never execute workflow steps or access credentials.
	"${PYTHON:-python3}" - "${2:-$repo_dir/.github/workflows/e2e-tests.yml}" <<'PY_GATES'
import ast
import copy
import json
import pathlib
import re
import sys
import textwrap
import unittest
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

workflow = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
namespace = {"json": json, "re": re, "uuid": uuid, "ET": ET, "urllib": urllib}
blocks = re.findall(r"^          python3 - <<'PY'\n(.*?)^          PY$", workflow, re.M | re.S)
for name in ("configuration_ready", "report_errors", "trusted_app_ref", "task_id", "terminal_status", "status_response"):
    definitions = []
    for block in blocks:
        tree = ast.parse(textwrap.dedent(block))
        definitions.extend(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    if len(definitions) != 1:
        raise SystemExit("Expected exactly one workflow validator: " + name)
    module = ast.Module(body=definitions, type_ignores=[])
    exec(compile(module, str(sys.argv[1]), "exec"), namespace)

# Synthetic identities in the native-CLI 3.0.0 JUnit structure; no live account or run.
REPORT_FIXTURE = r"""<?xml version="1.0" encoding="UTF-8"?>
<testsuites name="tR Report" tests="2" time="126">
  <testsuite name="Dolibarr" failures="0" tests="2" time="126" id="0">
    <testcase name="Test Case UUID=11111111-1111-4111-8111-111111111111" status="success" time="100" classname="com.testrigor">
      <properties>
        <properties name="testCaseUuid" value="11111111-1111-4111-8111-111111111111"/>
      </properties>
    </testcase>
    <testcase name="Test Case UUID=22222222-2222-4222-8222-222222222222" status="success" time="26" classname="com.testrigor">
      <properties>
        <properties name="testCaseUuid" value="22222222-2222-4222-8222-222222222222"/>
      </properties>
    </testcase>
    <properties>
      <properties name="testSuiteId" value="FixtureSuite123"/>
      <properties name="taskId" value="FixtureTask123"/>
      <properties name="branchName" value="fixture/browser-e2e"/>
      <properties name="commit" value="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"/>
      <properties name="siteUrl" value="http://127.0.0.1.sslip.io:18084/"/>
    </properties>
  </testsuite>
</testsuites>
"""


def passing_report():
    return ET.fromstring(REPORT_FIXTURE)


names = ["order", "customer"]
identities = [p.get("value") for p in passing_report().iter() if p.get("name") == "testCaseUuid"]
mapping = dict(zip(names, identities))
scope = {p.get("name"): p.get("value") for p in passing_report().find("testsuite/properties")
         if p.get("name") in ("taskId", "testSuiteId", "branchName", "commit")}


class WorkflowGates(unittest.TestCase):
    def test_configuration(self):
        valid = ["offline-fixture", "Suite1234", json.dumps(mapping), names]
        self.assertTrue(namespace["configuration_ready"](*valid))
        invalid = [
            (0, ""), (0, " \t"), (0, None), (1, ""), (1, "bad/suite"),
            (1, "a" * 65), (2, ""), (2, "{"), (2, "null"), (2, "[]"),
            (2, json.dumps({"customer": identities[0]})),
            (2, json.dumps(dict(mapping, extra=identities[0]))),
            (2, json.dumps(dict(mapping, customer=identities[0]))),
            (2, json.dumps(dict(mapping, order="bad-uuid"))),
            (2, json.dumps(dict(mapping, order=42))),
            (2, json.dumps(dict(mapping, order=[]))),
            (2, json.dumps(dict(mapping, customer=identities[1].replace("-", "")))),
        ]
        for index, value in invalid:
            with self.subTest(index=index, value=value):
                args = valid.copy()
                args[index] = value
                self.assertFalse(namespace["configuration_ready"](*args))

    def check_report(self, root=None, **overrides):
        args = dict(xml=ET.tostring(root if root is not None else passing_report(), encoding="unicode"),
                    expected=identities, suite=scope["testSuiteId"], branch=scope["branchName"],
                    commit=scope["commit"], task=scope["taskId"], previous="older-task", code=0)
        args.update(overrides)
        return namespace["report_errors"](**args)

    def test_valid_report(self):
        self.assertEqual(self.check_report(), [])

    def test_execution_inputs(self):
        for change in ({"code": 1}, {"code": None}, {"task": None},
                       {"previous": scope["taskId"]}, {"xml": ""}, {"xml": "<broken"}):
            with self.subTest(change=change):
                self.assertTrue(self.check_report(**change))

    def test_report_failures(self):
        mutations = []

        def variant(label, change):
            root = passing_report()
            change(root)
            mutations.append((label, root))

        for attribute in ("failures", "errors", "skipped", "tests"):
            for location in (".", "testsuite"):
                for value in ("1", "invalid"):
                    variant((attribute, location, value),
                            lambda r, a=attribute, p=location, v=value: r.find(p).set(a, v))
        for status in ("failure", "skipped", "error", "unknown"):
            variant(status, lambda r, s=status: r.find(".//testcase").set("status", s))
        for tag in ("failure", "error", "skipped"):
            variant(tag, lambda r, t=tag: ET.SubElement(r.find(".//testcase"), t))
        variant("missing case", lambda r: r.find("testsuite").remove(r.find(".//testcase")))
        variant("extra case", lambda r: r.find("testsuite").append(copy.deepcopy(r.find(".//testcase"))))
        variant("duplicate identity", lambda r: r.findall(".//testcase/properties/properties")[1].set("value", identities[0]))
        variant("wrong identity", lambda r: r.find(".//testcase/properties/properties").set("value", "wrong"))
        variant("missing identity", lambda r: r.find(".//testcase/properties").clear())
        variant("ambiguous identity", lambda r: r.find(".//testcase/properties").append(
            copy.deepcopy(r.find(".//testcase/properties/properties"))))
        for key in scope:
            for value in ("wrong", None):
                def change(root, name=key, replacement=value):
                    props = root.find("testsuite/properties")
                    prop = next(p for p in props if p.get("name") == name)
                    if replacement is None:
                        props.remove(prop)
                    else:
                        prop.set("value", replacement)
                variant((key, value), change)
        for location, attribute in ((".", "tests"), ("testsuite", "tests"),
                                    ("testsuite", "failures")):
            variant(("missing attribute", location, attribute),
                    lambda r, p=location, a=attribute: r.find(p).attrib.pop(a))
        variant("missing status", lambda r: r.find(".//testcase").attrib.pop("status"))
        variant("missing suite", lambda r: r.clear())
        variant("wrong root", lambda r: setattr(r, "tag", "report"))
        variant("duplicate run metadata", lambda r: r.find("testsuite/properties").append(
            copy.deepcopy(r.find("testsuite/properties")[0])))
        for label, root in mutations:
            with self.subTest(mutation=label):
                self.assertTrue(self.check_report(root))


    def test_application_policy(self):
        validate = namespace["trusted_app_ref"]
        self.assertEqual(validate("", ""), "")
        self.assertEqual(validate("develop", ""), "refs/heads/develop")
        for value in ("24.0", "24.0.4"):
            self.assertEqual(validate(value, ""), "refs/tags/" + value)
        approved = "a" * 40
        self.assertEqual(validate(approved, approved), approved)
        self.assertEqual(validate(approved, "b" * 40 + " " + approved), approved)
        for value in ("refs/pull/1/head", "refs/heads/develop", "develop\n", " develop",
                      "24.0.4\n", "v24.0.4", "a" * 40, "../develop", "a\noutput=true"):
            with self.subTest(ref=value), self.assertRaises(ValueError):
                validate(value, "")

    def test_status_and_task_identity(self):
        # REST response structure with synthetic suite and task identities.
        fixture_status = {"http": 200, "body": {"status": "Finished", "detailsUrl":
            "https://app.testrigor.com/suites/FixtureSuite123/runs/PreviousTask123"}}
        observed = namespace["status_response"](fixture_status["http"], fixture_status["body"])
        self.assertEqual(observed["status"], 200)
        self.assertEqual(observed["status_text"], "Finished")
        self.assertTrue(namespace["terminal_status"](observed))
        self.assertEqual(namespace["task_id"](observed, scope["testSuiteId"]), "PreviousTask123")
        missing = namespace["status_response"](404, {})
        self.assertFalse(namespace["terminal_status"](missing))
        self.assertTrue(namespace["terminal_status"](missing, allow_missing=True))
        self.assertFalse(namespace["terminal_status"]({"status": 404, "detailsUrl": "unexpected"}, allow_missing=True))
        for code, body in (("200", {}), (True, {}), (200, [])):
            with self.assertRaises(ValueError):
                namespace["status_response"](code, body)
        url = "https://app.testrigor.com/test-suites/" + scope["testSuiteId"] + "/runs/" + scope["taskId"]
        response = {"status": 200, "detailsUrl": url}
        self.assertTrue(namespace["terminal_status"](response))
        self.assertEqual(namespace["task_id"](response, scope["testSuiteId"]), scope["taskId"])
        for value in (229, 230):
            self.assertTrue(namespace["terminal_status"]({"status": value}))
        for value in (None, [], {}, {"status": "200"}, {"status": True}, {"status": 227},
                      {"status": 228}, {"status": 500}):
            self.assertFalse(namespace["terminal_status"](value))
        invalid_urls = ("", url + "/extra", url + "?query=1", url + "#fragment",
                        url.replace("https:", "http:"), url.replace("app.testrigor.com", "evil.example"),
                        url.replace(scope["testSuiteId"], "other-suite"),
                        url.replace("app.testrigor.com", "app.testrigor.com@evil.example"),
                        url.replace("app.testrigor.com", "app.testrigor.com:443"))
        for value in invalid_urls:
            self.assertIsNone(namespace["task_id"]({"detailsUrl": value}, scope["testSuiteId"]))
        for value in (None, [], {}, {"detailsUrl": 42}):
            self.assertIsNone(namespace["task_id"](value, scope["testSuiteId"]))


unittest.main(argv=[sys.argv[0]], verbosity=2)
PY_GATES
	exit 0
fi
if [[ ${1:-install} == install ]]; then
	if [[ ${DOCKER_BUILDKIT:-1} != 1 ]]; then
		echo 'BuildKit is required to exclude local configuration and custom modules; unset DOCKER_BUILDKIT or set it to 1' >&2
		exit 1
	fi
	export DOCKER_BUILDKIT=1
fi
project_name=${DOLI_E2E_PROJECT:-dolibarr-e2e-local}
if [[ ! $project_name =~ ^dolibarr-e2e-[a-z0-9][a-z0-9-]*$ ]]; then
	echo 'DOLI_E2E_PROJECT must start with dolibarr-e2e- and contain lowercase letters, digits or hyphens' >&2
	exit 1
fi
case "${1:-install}" in
	install | status | logs | restart | reset) ;;
	*) echo 'Usage: install-dolibarr.sh [install|status|logs|restart|reset|check-gates]' >&2; exit 1 ;;
esac
: "${DOLI_E2E_ENV_FILE:?Set an absolute private env-file path outside the checkout}"
case "$DOLI_E2E_ENV_FILE" in
	/* | [A-Za-z]:/*) ;;
	*) echo 'DOLI_E2E_ENV_FILE must be absolute' >&2; exit 1 ;;
esac
if command -v cygpath >/dev/null 2>&1; then
	DOLI_E2E_ENV_FILE=$(cygpath -u "$DOLI_E2E_ENV_FILE")
fi
DOLI_E2E_ENV_FILE=$(realpath -m -- "$DOLI_E2E_ENV_FILE")
env_path_compare="$DOLI_E2E_ENV_FILE"
repo_path_compare="$repo_dir"
if command -v cygpath >/dev/null 2>&1; then
	env_path_compare=${env_path_compare,,}
	repo_path_compare=${repo_path_compare,,}
fi
case "$env_path_compare" in
	"$repo_path_compare" | "$repo_path_compare"/*) echo 'Keep the env file outside the checkout' >&2; exit 1 ;;
esac
if [[ ! -f "$DOLI_E2E_ENV_FILE" ]]; then
	if [[ ${1:-install} != install ]]; then
		echo 'Run install first to create the private environment file' >&2
		exit 1
	fi
	# Never replace credentials when reinstalling or restarting an existing instance.
	umask 077
	(set -o noclobber; printf 'DOLI_E2E_DB_PASSWORD=%s\nDOLI_E2E_DB_ROOT_PASSWORD=%s\nDOLI_E2E_ADMIN_PASSWORD=%s\n' \
		"$(openssl rand -hex 24)" "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" > "$DOLI_E2E_ENV_FILE")
fi
export DOLI_E2E_SOURCE_REVISION
DOLI_E2E_SOURCE_REVISION=$(git -C "$repo_dir" rev-parse HEAD)
compose_file="$script_dir/../compose.yaml"
if command -v cygpath >/dev/null 2>&1; then
	DOLI_E2E_ENV_FILE=$(cygpath -m "$DOLI_E2E_ENV_FILE")
	compose_file=$(cygpath -m "$compose_file")
	# Container paths must reach Docker unchanged when invoked through Git Bash.
	export MSYS_NO_PATHCONV=1
fi
compose=(docker compose --project-name "$project_name" --env-file "$DOLI_E2E_ENV_FILE" -f "$compose_file")
case "${1:-install}" in
	install)
		"${compose[@]}" up --detach --build --wait --wait-timeout 180
		"${compose[@]}" exec -T web bash /opt/e2e/provision.sh
		login_html=$(curl --fail --silent --show-error --retry 5 --retry-connrefused --retry-delay 1 "http://127.0.0.1:${DOLI_E2E_PORT:-18082}/")
		grep -q 'name="username"' <<< "$login_html"
		echo "Dolibarr login ready at http://127.0.0.1.sslip.io:${DOLI_E2E_PORT:-18082}/; source $DOLI_E2E_SOURCE_REVISION"
		;;
	status) "${compose[@]}" ps ;;
	logs) "${compose[@]}" logs --tail 80 ;;
	restart)
		"${compose[@]}" restart
		"${compose[@]}" up --detach --wait --wait-timeout 180
		"${compose[@]}" exec -T web bash /opt/e2e/provision.sh configure
		;;
	reset)
		if [[ ${DOLI_E2E_CONFIRM_RESET:-} != "$project_name" ]]; then
			echo "Reset deletes only this Compose project database, configuration and documents. Set DOLI_E2E_CONFIRM_RESET=$project_name to confirm." >&2
			exit 1
		fi
		"${compose[@]}" down --volumes
		;;
	*) echo 'Usage: install-dolibarr.sh [install|status|logs|restart|reset|check-gates]' >&2; exit 1 ;;
esac
