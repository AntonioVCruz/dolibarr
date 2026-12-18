"""Offline rejection tests for the saved-suite browser report gate."""

import importlib.util
import pathlib
import sys
import unittest
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('expanded', pathlib.Path(__file__).with_name('run-expanded.py'))
expanded = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expanded)

XML = '''<testsuites tests="1"><testsuite tests="1" failures="0">
<testcase status="success"><properties><properties name="testCaseUuid" value="case"/></properties></testcase>
<properties><properties name="testSuiteId" value="suite"/><properties name="taskId" value="task"/></properties>
</testsuite></testsuites>'''


class ReportGate(unittest.TestCase):
    def check(self, xml=XML, case='case', suite='suite', task='task', code=0):
        return expanded.verify_report(xml, case, suite, task, code)

    def test_success(self):
        self.assertTrue(self.check())

    def test_rejected_reports(self):
        for xml in ('', '<broken', XML.replace('tests="1"', 'tests="0"'),
                    XML.replace('status="success"', 'status="skipped"'),
                    XML.replace('failures="0"', 'failures="1"'),
                    XML.replace('</testcase>', '<failure/></testcase>'),
                    XML.replace('</testcase>', '<error/></testcase>'),
                    XML.replace('</testcase>', '<skipped/></testcase>'),
                    XML.replace('name="testCaseUuid"', 'name="unbound"'),
                    XML.replace('name="taskId"', 'name="unbound"'),
                    XML.replace('</testsuite>', '<properties><properties name="branchName" value="draft"/></properties></testsuite>'),
                    XML.replace('</testsuite>', '<properties><properties name="commit" value="stale"/></properties></testsuite>')):
            with self.subTest(xml=xml):
                self.assertFalse(self.check(xml=xml))

    def test_wrong_scope_and_exit(self):
        for overrides in ({'case': 'other'}, {'suite': 'other'}, {'task': 'stale'}, {'code': 1}):
            with self.subTest(overrides=overrides):
                self.assertFalse(self.check(**overrides))

    def test_duplicate_identity(self):
        root = ET.fromstring(XML)
        props = root.find('testsuite/testcase/properties')
        ET.SubElement(props, 'properties', name='testCaseUuid', value='case')
        self.assertFalse(self.check(xml=ET.tostring(root)))

    def test_native_single_case_branch(self):
        root = ET.fromstring(XML)
        props = root.find('testsuite/properties')
        for key in ('branchName', 'commit'):
            ET.SubElement(props, 'properties', name=key, value='single-test-execution-case')
        xml = ET.tostring(root)
        self.assertTrue(expanded.verify_report(xml, 'case', 'suite', 'task', 0, 'single-test-execution-case'))
        self.assertFalse(expanded.verify_report(xml, 'case', 'suite', 'task', 0, 'other'))

    def test_target_binding(self):
        root = ET.fromstring(XML)
        ET.SubElement(root.find('testsuite/properties'), 'properties', name='siteUrl', value='http://local/')
        xml = ET.tostring(root)
        self.assertTrue(expanded.verify_report(xml, 'case', 'suite', 'task', 0, target='http://local/'))
        self.assertFalse(expanded.verify_report(xml, 'case', 'suite', 'task', 0, target='http://other/'))

    def test_generated_rule_labels(self):
        cases = [{'description': 'case', 'customSteps': 'outer', 'labels': ['authored']}]
        rules = [{'name': 'outer', 'steps': 'inner'}, {'name': 'inner', 'steps': 'click "Save"'}]

        class Client:
            labels = ['authored']

            def rows(self, name, key):
                if key == 'rules':
                    return rules
                return [{'description': 'case', 'uuid': 'uuid', 'labels': self.labels}]

            def call(self, name, **kwargs):
                return {'custom_steps': 'outer'}

        client = Client()
        before = expanded.saved_scope(client, cases, rules, {'case': 'uuid'})
        client.labels = ['authored', 'inner', 'outer']
        self.assertEqual(before, expanded.saved_scope(client, cases, rules, {'case': 'uuid'}))
        client.labels.append('unrelated')
        with self.assertRaises(RuntimeError):
            expanded.saved_scope(client, cases, rules, {'case': 'uuid'})

    def test_missing_authored_label(self):
        class Client:
            def rows(self, name, key):
                return [] if key == 'rules' else [{'description': 'case', 'uuid': 'uuid', 'labels': []}]

            def call(self, name, **kwargs):
                return {'custom_steps': 'click "Save"'}

        case = {'description': 'case', 'customSteps': 'click "Save"', 'labels': ['authored']}
        with self.assertRaises(RuntimeError):
            expanded.saved_scope(Client(), [case], [], {'case': 'uuid'})


if __name__ == '__main__':
    unittest.main()
