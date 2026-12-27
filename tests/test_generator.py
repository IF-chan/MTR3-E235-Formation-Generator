"""Run from the repository root: python -B -m unittest discover -s tests."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_generator(language, *args, stdin='', check=True):
    return subprocess.run(
        [sys.executable, '-B', '-X', 'utf8', str(ROOT / f'build_pack_{language}.py'), *args],
        input=stdin, encoding='utf-8', capture_output=True, check=check,
    )


def leaves(group):
    for child in group['children']:
        if isinstance(child, str):
            yield child
        else:
            yield from leaves(child)


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'test.zip'

    def inspect_pack(self, bogie, sound=True):
        with zipfile.ZipFile(self.path) as z:
            self.assertIsNone(z.testzip())
            report = json.loads(z.read('formation.json'))
            self.assertEqual(report['source_version'], '1.9')
            self.assertEqual(report['bogie'], bogie)
            self.assertIn(f'Bogie: {bogie}', z.read('FORMATION.txt').decode())
            trains = json.loads(z.read('assets/mtr/mtr_custom_resources.json'))['custom_trains']
            train = trains[report['train_id']]
            self.assertEqual('bve_sound_base_id' in train, sound)
            self.assertEqual('assets/mtr/sounds.json' in z.namelist(), sound)
            if sound:
                self.assertIn(b'DoorCloseSoundLength = 0.7', z.read('assets/mtr/sounds/e235_sic/sound.cfg'))
            else:
                self.assertFalse(any('/sounds/' in n for n in z.namelist()))
            model = json.loads(z.read(train['model'].replace('mtr:', 'assets/mtr/')))
            props = json.loads(z.read(train['model_properties'].replace('mtr:', 'assets/mtr/')))
            self.assertIn(train['texture_id'].replace('mtr:', 'assets/mtr/') + '.png', z.namelist())
        groups = {g['name']: g for g in model['outliner']}
        self.assertEqual(len(groups), len(model['outliner']))
        ids = [e['uuid'] for e in model['elements']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertCountEqual(ids, [u for g in groups.values() for u in leaves(g)])
        self.assertEqual(len(groups['bogie_standard']['children']), 14 if bogie == 'old' else 148)
        parts = props['parts']
        self.assertEqual({p['name'] for p in parts}, set(groups))
        self.assertTrue(all(p['stage'] != 'TEXT_ONLY' for p in parts))
        for car in report['car_details']:
            local = [p for p in parts if p['whitelisted_cars'] == str(car['car'])]
            bogies = [p['positions'] for p in local if p['name'] == 'bogie_standard']
            self.assertEqual(bogies, [[[0, -108.8], [0, 108.8]]])
            pantos = [p['positions'][0][1] for p in local if p['name'] == 'pantograph']
            self.assertCountEqual(pantos, {'none': [], 'front': [-144], 'rear': [144], 'both': [-144, 144]}[car['pantograph']])
            cab = car['token'].startswith('TC')
            self.assertEqual(sum(len(p['positions']) for p in local if 'display' in p), 20 if cab else 18)
        return report, train, props

    def test_presets(self):
        presets = json.loads((ROOT / 'presets.json').read_bytes())['presets']
        for preset, spec in presets.items():
            with self.subTest(preset=preset):
                run_generator('en', '--preset', preset, '--output', str(self.path))
                new, _, props = self.inspect_pack('new')
                run_generator('cn', '--preset', preset, '--bogie', 'old', '--output', str(self.path))
                old, _, old_props = self.inspect_pack('old')
                self.assertEqual(new['formation'], spec['formation'])
                self.assertEqual(old['train_id'], new['train_id'] + '_oldbogie')
                self.assertEqual(props, old_props)

    def test_custom_reverse_and_overrides(self):
        run_generator('cn', '--livery', 'chuo', '--formation', "TCF,PF,M',T,TCB-N", '--reverse',
                      '--no-sound', '--bogie', 'old', '--name', 'Custom', '--color', '#abcdef',
                      '--id', 'Test ID', '--output', str(self.path))
        report, train, _ = self.inspect_pack('old', sound=False)
        self.assertEqual(report['formation'], 'TCFN,T,MP2,MP1R,TCB')
        self.assertEqual(report['train_id'], 'test_id')
        self.assertEqual((train['name'], train['color']), ('Custom', 'ABCDEF'))

    def test_interactive(self):
        for lang, answers, bogie in [('cn', ['1', 'invalid', '2'], 'old'),
                                     ('en', ['0', '3', 'TCF,MP2,M,TCB', ''], 'new')]:
            stdin = '\n'.join(answers + ['', '', '', str(self.path), ''])
            run_generator(lang, stdin=stdin)
            self.inspect_pack(bogie)

    def test_invalid_choice(self):
        result = run_generator('en', '--preset', 'yamanote_11', '--bogie', 'bad',
                               '--output', str(self.path), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.path.exists())
