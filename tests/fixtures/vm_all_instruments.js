// Runs every active instrument's real virtual-microscope payload through the
// public runtime. Reads {instrument_id: payload} JSON on stdin and prints a JSON
// list of failures; an empty list means every scope loads and every recorded
// filter cube can be selected on its own route.
const rt = require('../../scripts/templates/virtual_microscope_runtime.js');
console.warn = () => {};

const payloads = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const failures = [];
const pass = { spectral_ops: { illumination: [{ op: 'passthrough' }], detection: [{ op: 'passthrough' }] } };

for (const [id, payload] of Object.entries(payloads)) {
  try {
    rt.normalizeInstrumentPayload(payload);
  } catch (error) {
    failures.push({ id, check: 'load', message: String(error.message || error) });
    continue;
  }
  const projection = (payload.projections || {}).virtual_microscope || {};
  for (const cube of ((projection.stages || {}).cube || [])) {
    for (const position of cube.positions || []) {
      const parts = { excitation: position.excitation_filter, dichroic: position.dichroic, emission: position.emission_filter };
      if (!Object.values(parts).some(Boolean)) continue;
      for (const route of position.routes || []) {
        const result = rt.simulateInstrument(payload, {
          excitation: parts.excitation ? [parts.excitation] : [],
          dichroic: parts.dichroic ? [parts.dichroic] : [],
          emission: parts.emission ? [parts.emission] : [],
          illuminationComponents: [{ component: pass, mode: 'excitation' }],
          detectionComponents: [{ component: pass, mode: 'emission' }],
        }, [], { currentRoute: route });
        const violations = (result && result.routeViolationDetails) || [];
        if (violations.length) {
          failures.push({ id, check: 'cube_route', cube: cube.id, position: position.position_id, route, message: violations.join(' ') });
        }
      }
    }
  }
}
process.stdout.write(JSON.stringify(failures));
