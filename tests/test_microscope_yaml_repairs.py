"""Evidence-backed ledger repairs must survive canonical export without hiding gaps."""
from pathlib import Path
import json
import shutil
import subprocess

import pytest
import yaml

from scripts.lightpath.vm_payload import generate_virtual_microscope_payload

ROOT = Path(__file__).resolve().parents[1]


def ledger(name):
    return yaml.safe_load((ROOT / 'instruments' / name).read_text(encoding='utf-8'))


def position(name, stage, mechanism_id, index):
    payload = generate_virtual_microscope_payload(ledger(name))
    mechanisms = payload['projections']['virtual_microscope']['stages'][stage]
    mechanism = next(item for item in mechanisms if item['id'] == mechanism_id)
    return mechanism['positions'][index]


def test_objective_working_distance_repairs_match_exact_identified_models():
    irbe = {row['product_code']: row for row in ledger('Leica DM IRBE.yaml')['hardware']['objectives']}
    assert irbe['506010']['working_distance'] == '3.8 mm'
    assert irbe['506062']['working_distance'] == '2.6-1.8 mm'

    dmre = {row['product_code']: row for row in ledger('Leica DMRE.yaml')['hardware']['objectives']}
    assert dmre['506507']['working_distance'] == '11.0 mm'
    assert 'phase' in dmre['506507']['specialties']
    assert 'afc_compatible' not in dmre['506507']
    assert dmre['506506']['working_distance'] == '1.15 mm'
    assert dmre['506082']['working_distance'] == '0.07 mm'
    assert 'cover-glass specification' in dmre['506082']['notes']

    lambert = {str(row['product_code']): row for row in ledger('Lambert FLIM.yaml')['hardware']['objectives']}
    assert lambert['421351-9970']['working_distance'] == '7.9 mm at cover glass 0.75'
    assert 'correction_collar' in lambert['421351-9970']['specialties']
    assert lambert['421361-9970']['working_distance'] == '2.9 mm at cover glass 0.75'
    assert lambert['421361-9970']['model'] == 'LD Plan-Neofluar 40x/0.6 Corr Ph2 M27'
    assert 'correction_collar' in lambert['421361-9970']['specialties']
    assert lambert['420780-9900']['working_distance'] == '0.19 mm'

    dmrb = {row['product_code']: row for row in ledger('Leica DM RB.yaml')['hardware']['objectives']}
    assert dmrb['506513']['working_distance'] == '0.59 mm'
    assert dmrb['506007']['working_distance'] == '0.08 mm'
    assert dmrb['506038']['working_distance'] == '0.09 mm'

    tirf_record = ledger('Zeiss TIRF.yaml')['hardware']['objectives']
    preexisting_2_5x = next(row for row in tirf_record if row['id'] == '2.5x_air')
    assert preexisting_2_5x['is_installed'] is True
    assert 'open staff question' in preexisting_2_5x['notes']
    tirf = {str(row['product_code']): row for row in tirf_record}
    assert tirf['420340-9901']['working_distance'] == '5.2 mm'
    assert tirf['420650-9901']['working_distance'] == '0.55 mm'
    assert tirf['440865']['working_distance'] == '1.8 mm at cover glass 1.0'
    assert tirf['420780-9970']['working_distance'] == '0.10 mm'
    assert tirf['420792-9800']['working_distance'] == '0.11 mm'
    for code in ('420340-9901', '420650-9901', '440865', '420780-9970', '420792-9800'):
        assert 'afc_compatible' not in tirf[code]


def test_native_sensor_sizes_are_not_acquisition_output_sizes():
    nikon = ledger('Nikon Eclipse Ti2-E.yaml')['hardware']['detectors'][0]
    assert nikon['sensor_format_px'] == '2400 x 2400'
    assert 'photometrics.com' in nikon['url']
    dp71 = ledger('Olympus BX60.yaml')['hardware']['detectors'][0]
    assert dp71['sensor_format_px'] == '1.45 MP'
    assert 'physical array dimensions are not confirmed' in dp71['notes']
    assert '1360 x 1024' in dp71['notes']
    assert '4080 x 3072' in dp71['notes']
    assert 'pixel-shift' in dp71['notes'].lower()
    assert 'olympus.co.jp' in dp71['url']


@pytest.mark.parametrize('index, cutoff', [(1, 500), (2, 570)])
def test_aurora_longpass_values_reach_runtime_as_executable_ops(index, cutoff):
    pos = position('MSquared Aurora Airy Beam.yaml', 'emission', 'emission_wheel', index)
    assert pos['spectral_ops']['detection'] == [{'op': 'longpass', 'cut_on_nm': float(cutoff)}]
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node.js is required to execute the exported spectral operation')
    script = '''
const rt = require(process.argv[1]);
const component = JSON.parse(process.argv[2]);
const edge = Number(process.argv[3]);
const mask = rt.componentMask(component, [edge - 50, edge + 50], {mode: 'emission'});
if (!(mask[0] < 0.001 && mask[1] > 0.999)) throw new Error(JSON.stringify(mask));
'''
    result = subprocess.run([node, '-e', script,
                             str(ROOT / 'scripts/templates/virtual_microscope_runtime.js'),
                             json.dumps(pos), str(cutoff)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_nir_dichroic_is_unknown_not_empty_or_unqualified_passthrough():
    pos = position('3i CSU-W1 Spinning Disk.yaml', 'dichroic', 'csu_w1_dichroic_slider', 1)
    assert pos['component_type'] == 'dichroic'
    assert pos['model'] == 'T750SPXR-XT-UF1'
    assert pos['manufacturer'] == 'Chroma'
    for phase in ('illumination', 'detection'):
        assert any(op.get('unsupported_reason') for op in pos['spectral_ops'][phase])
    assert not pos.get('cut_on_nm')
    assert not pos.get('transmission_bands')
    assert not pos.get('bands')


def test_3i_visible_dichroic_identity_is_recorded_without_inverting_reflection_bands():
    pos = position('3i CSU-W1 Spinning Disk.yaml', 'dichroic', 'csu_w1_dichroic_slider', 0)
    assert pos['component_type'] == 'multiband_dichroic'
    assert pos['product_code'] == 'Di01-T405/488/568/647'
    assert pos['manufacturer'] == 'Semrock'
    # The broad 422-473 / 503-545 / 586-620 / 665-750 windows are reflection
    # bands for this laser-optimized optic. The current canonical direct-position
    # schema cannot represent their orientation separately, so they must not be
    # exported as generic transmission bands.
    assert not pos.get('bands')
    for phase in ('illumination', 'detection'):
        assert any(op.get('unsupported_reason') for op in pos['spectral_ops'][phase])


def test_3i_nir_beam_combiner_is_source_specific_inventory_not_a_shared_route_step():
    record = ledger('3i CSU-W1 Spinning Disk.yaml')
    elements = {row['id']: row for row in record['hardware']['optical_path_elements']}
    combiner = elements['csu_w1_nir_beam_combiner']
    assert combiner['element_type'] == 'fixed'
    assert combiner['positions']['Pos_1']['model'] == 'DM A660LP Beam Combiner'
    assert not any(
        step.get('optical_path_element_id') == 'csu_w1_nir_beam_combiner'
        for step in next(
            route for route in record['light_paths']
            if route['id'] == 'confocal_spinning_disk'
        )['illumination_sequence']
    )
    source = next(
        row for row in record['hardware']['sources']
        if row['id'] == 'singleline_730nm_laser_launch'
    )
    assert 'DM A660LP' in source['notes']


def test_3i_all_five_confocal_laser_sources_remain_on_the_recorded_route():
    record = ledger('3i CSU-W1 Spinning Disk.yaml')
    route = next(route for route in record['light_paths'] if route['id'] == 'confocal_spinning_disk')
    source_ids = [step['source_id'] for step in route['illumination_sequence'] if 'source_id' in step]
    assert source_ids == [
        'laserstack_v4',
        'laserstack_v4_2',
        'laserstack_v4_3',
        'laserstack_v4_4',
        'singleline_730nm_laser_launch',
    ]
    sources = {row['id']: row for row in record['hardware']['sources']}
    assert [sources[source_id]['wavelength_nm'] for source_id in source_ids] == [405, 488, 561, 640, 730]


def test_3i_confocal_camera_branches_use_separate_emission_wheels():
    record = ledger('3i CSU-W1 Spinning Disk.yaml')
    route = next(route for route in record['light_paths'] if route['id'] == 'confocal_spinning_disk')
    branch_block = next(step['branches'] for step in route['detection_sequence'] if 'branches' in step)
    assert branch_block['selection_mode'] == 'exclusive'
    branches = {branch['branch_id']: branch['sequence'] for branch in branch_block['items']}
    assert branches['to_camera_1'] == [
        {'optical_path_element_id': 'csu_w1_emission_wheel'},
        {'endpoint_id': 'detector_1'},
    ]
    assert branches['to_camera_2'] == [
        {'optical_path_element_id': 'csu_w1_emission_wheel_2'},
        {'endpoint_id': 'detector_2'},
    ]


def test_3i_emission_filters_match_confirmed_slidebook_and_filter_data():
    record = ledger('3i CSU-W1 Spinning Disk.yaml')
    elements = {row['id']: row for row in record['hardware']['optical_path_elements']}
    wheel1 = elements['csu_w1_emission_wheel']['positions']
    wheel2 = elements['csu_w1_emission_wheel_2']['positions']

    assert [(band['center_nm'], band['width_nm']) for band in wheel1['Pos_1']['bands']] == [
        (440, 40), (521, 21), (607, 34), (700, 45),
    ]
    assert wheel1['Pos_3']['bands'] == [{'center_nm': 525, 'width_nm': 50}]
    assert wheel1['Pos_6']['product_code'] == 'FF02-809/81-25'
    assert wheel1['Pos_6']['bands'] == [{'center_nm': 809, 'width_nm': 81}]
    assert set(wheel2) == {'Pos_6'}
    assert wheel2['Pos_6']['product_code'] == 'FF02-809/81-25'
    assert wheel2['Pos_6']['bands'] == [{'center_nm': 809, 'width_nm': 81}]


def test_3i_widefield_semrock_spectra_are_not_reused_from_the_old_25_nm_placeholders():
    record = ledger('3i CSU-W1 Spinning Disk.yaml')
    elements = {row['id']: row for row in record['hardware']['optical_path_elements']}
    dichroic = elements['widefield_dichroic']['positions']['Pos_1']
    emitter = elements['widefield_emission']['positions']['Pos_1']
    assert 'bands' not in dichroic  # on a dichroic, `bands` would not say transmitted or reflected
    assert [(b['center_nm'], b['width_nm']) for b in dichroic['transmission_bands']] == [
        (440, 40), (520.5, 21), (606.5, 34), (699.5, 45),
    ]
    assert [(b['center_nm'], b['width_nm']) for b in emitter['bands']] == [
        (440, 40), (521, 21), (607, 34), (700, 45),
    ]


@pytest.mark.parametrize('index, ex, di, em', [
    (0, (470, 40), 495, (525, 50)),
    (1, (550, 25), 570, (605, 70)),
])
def test_named_zeiss_filter_sets_have_phase_specific_composite_ops(index, ex, di, em):
    pos = position('Zeiss TIRF.yaml', 'cube', 'epi_turret', index)
    assert not pos.get('_cube_incomplete')
    ops = pos['spectral_ops']
    assert [op['op'] for op in ops['illumination']] == ['bandpass', 'dichroic_reflect']
    assert [op['op'] for op in ops['detection']] == ['dichroic_transmit', 'bandpass']
    assert ops['illumination'][0]['center_nm'] == ex[0]
    assert ops['illumination'][0]['width_nm'] == ex[1]
    assert ops['illumination'][1]['cut_on_nm'] == di
    assert ops['detection'][1]['center_nm'] == em[0]
    assert ops['detection'][1]['width_nm'] == em[1]
    assert not any(op.get('unsupported_reason') for phase in ops.values() for op in phase)


@pytest.mark.parametrize('name, mechanism, count', [
    ('xCELLigence RTCA eSight.yaml', 'internal_filter_turret', 3),
])
def test_partial_cube_repairs_preserve_missing_dichroic_diagnostics(name, mechanism, count):
    for index in range(count):
        pos = position(name, 'cube', mechanism, index)
        assert pos.get('_cube_incomplete')
        assert any(op.get('unsupported_reason') for op in pos['spectral_ops']['illumination'])
    source = next(item for item in ledger(name)['hardware']['optical_path_elements']
                  if item['id'] == mechanism)
    for index in range(count):
        cube = source['positions'][f'Pos_{index + 1}']
        assert cube['emission_filter']
        assert cube['excitation_filter']  # the excitation range given in the notes
        assert 'dichroic' not in cube
        assert 'bands' not in cube  # spectra live on the parts, not copied to the cube


def test_thunder_quad_cubes_are_simulated_from_the_dichroic_transmission_bands():
    # The Leica Thunder quad dichroics were once recorded by edges only (cutoffs_nm),
    # which does not say which side of each edge transmits; their transmission bands
    # now come from Leica's published spectra, so both cubes are simulated.
    source = next(item for item in ledger('Leica Thunder.yaml')['hardware']['optical_path_elements']
                  if item['id'] == 'filter_turret')
    for index in range(2):
        cube = source['positions'][f'Pos_{index + 1}']
        assert cube['excitation_filter'] and cube['emission_filter']
        assert 'cutoffs_nm' not in cube['dichroic'] and cube['dichroic']['transmission_bands']
        pos = position('Leica Thunder.yaml', 'cube', 'filter_turret', index)
        assert not pos.get('_unsupported_spectral_model')
        assert not pos.get('_cube_incomplete')



@pytest.mark.parametrize('index, ex, di, em', [
    (0, (392, 23), 409, (447, 60)),
    (1, (474, 27), 495, (525, 45)),
    (2, (554, 23), 573, (609, 54)),
])
def test_med_c_semrock_led_cubes_carry_their_catalogue_prescription(index, ex, di, em):
    pos = position('3i CSU-W1 Spinning Disk Med C.yaml', 'cube',
                   'zeiss_widefield_fluorescence_positions', index)
    assert not pos.get('_cube_incomplete')
    ops = pos['spectral_ops']
    assert [op['op'] for op in ops['illumination']] == ['bandpass', 'dichroic_reflect']
    assert [op['op'] for op in ops['detection']] == ['dichroic_transmit', 'bandpass']
    assert ops['illumination'][0]['center_nm'] == ex[0]
    assert ops['illumination'][0]['width_nm'] == ex[1]
    assert ops['illumination'][1]['cut_on_nm'] == di
    assert ops['detection'][1]['center_nm'] == em[0]
    assert ops['detection'][1]['width_nm'] == em[1]

def test_zeiss_multiband_cubes_are_complete_from_the_published_spectra():
    # Sets 76 HE and 77 HE: every part recorded, the beam splitter by the bands it
    # transmits (its edges alone would not say which side transmits).
    for index in (2, 3):
        assert not position('Zeiss TIRF.yaml', 'cube', 'epi_turret', index).get('_cube_incomplete')
    cubes = next(item for item in ledger('Zeiss TIRF.yaml')['hardware']['optical_path_elements']
                 if item['id'] == 'epi_turret')['positions']
    for key in ('Pos_3', 'Pos_4'):
        assert len(cubes[key]['excitation_filter']['bands']) == 3
        assert 'cutoffs_nm' not in cubes[key]['dichroic']
        assert cubes[key]['dichroic']['transmission_bands']


def test_filter_cube_spectra_live_only_on_its_parts():
    # A cube-level `bands` or `cut_on_nm` copied the emission filter (or, alone,
    # did not say which filter it belonged to). Spectra are recorded on the parts.
    import glob
    for path in glob.glob(str(Path(__file__).resolve().parents[1] / 'instruments' / '*.yaml')):
        record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
        for element in record['hardware'].get('optical_path_elements') or []:
            for key, pos in (element.get('positions') or {}).items():
                if isinstance(pos, dict) and pos.get('component_type') == 'filter_cube':
                    assert 'bands' not in pos and 'cut_on_nm' not in pos, (path, element['id'], key)


def test_axiozoom_filter_sets_carry_the_zeiss_prescription():
    source = next(item for item in ledger('Zeiss AxioZoom V16.yaml')['hardware']['optical_path_elements']
                  if item['id'] == 'epi_turret')
    expected = {'Pos_2': (470, 495, 525), 'Pos_3': (560, 585, 630), 'Pos_4': (640, 660, 690)}
    for key, (ex, ft, em) in expected.items():
        cube = source['positions'][key]
        assert cube['excitation_filter']['center_nm'] == ex
        assert cube['dichroic']['cut_on_nm'] == ft
        assert cube['emission_filter']['center_nm'] == em
