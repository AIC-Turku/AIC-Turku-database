// Large single-file module. Prefer adding new behaviour to a focused module
// rather than growing this one.
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  root.VirtualMicroscopeRuntime = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  // Route identifiers, labels, and ordering are DTO-owned. The runtime may
  // normalize strings for matching, but must not constrain routes to a fixed
  // modality vocabulary or invent route names beyond displaying the DTO id.
  const CAMERA_KINDS = new Set(['camera', 'scmos', 'cmos', 'ccd', 'emccd']);
  const HYBRID_KINDS = new Set(['hyd']);
  const APD_KINDS = new Set(['apd', 'spad']);
  const POINT_KINDS = new Set(['pmt', 'gaasp_pmt', 'hyd', 'apd', 'spad']);

  // Flow VMR-001
  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  // Flow VMR-002
  function cleanString(value) {
    return typeof value === 'string' ? value.trim() : '';
  }

  // Flow VMR-003
  function numberOrNull(value) {
    if (typeof value === 'number' && Number.isFinite(value)) {
      return value;
    }
    if (typeof value === 'string') {
      const cleaned = value.trim();
      if (!cleaned) return null;
      const numeric = Number(cleaned);
      return Number.isFinite(numeric) ? numeric : null;
    }
    return null;
  }

  // Flow VMR-004
  function normalizePercent(value, fallback = null) {
    const numeric = numberOrNull(value);
    if (numeric === null) return fallback;
    if (numeric > 1.1) return clamp(numeric / 100, 0, 1.25);
    return clamp(numeric, 0, 1.25);
  }

  // Flow VMR-005
  function normalizeRouteTags(value) {
    let items = [];
    if (typeof value === 'string') items = [value];
    else if (Array.isArray(value)) items = value;
    const tags = [];
    const seenTags = new Set();
    items.forEach((item) => {
      const cleaned = cleanString(item).toLowerCase();
      if (cleaned && !seenTags.has(cleaned)) {
        seenTags.add(cleaned);
        tags.push(cleaned);
      }
    });
    return tags;
  }

  // Flow VMR-006
  function normalizeRouteCatalog(rawRoutes) {
    const catalog = [];
    const seen = new Set();
    (Array.isArray(rawRoutes) ? rawRoutes : []).forEach((entry) => {
      const routeId = cleanString(typeof entry === 'string' ? entry : (entry && (entry.id || entry.route || entry.value))).toLowerCase();
      if (!routeId || seen.has(routeId)) return;
      seen.add(routeId);
      const dtoLabel = typeof entry === 'string' ? '' : cleanString(entry && (entry.label || entry.name || entry.display_label));
      catalog.push({
        id: routeId,
        label: dtoLabel || routeId,
      });
    });
    return catalog;
  }


  // Flow VMR-007
  function routesFromObject(obj) {
    if (!obj || typeof obj !== 'object') return [];
    return normalizeRouteTags(obj.routes || obj.path || obj.paths || obj.route || obj.tags || obj.__routes || []);
  }

  // Flow VMR-008
  function routeMatches(itemRoutes, activeRoute) {
    if (!activeRoute) return true;
    if (!Array.isArray(itemRoutes) || itemRoutes.length === 0) return false;
    return itemRoutes.includes(activeRoute);
  }

  // Flow VMR-009
  function componentMatchesActiveRoute(component, route) {
    if (!route) return true;
    const tags = routesFromObject(component);
    return routeMatches(tags, route);
  }

  // Flow VMR-010
  function detectorClass(kind) {
    const normalized = cleanString(kind).toLowerCase().replace(/[\s-]+/g, '_');
    if (['eyepiece', 'eyepieces', 'ocular', 'oculars'].includes(normalized)) return 'eyepiece';
    if (['camera_port', 'cameraport', 'camera_ports'].includes(normalized)) return 'camera_port';
    if (CAMERA_KINDS.has(normalized)) return 'camera';
    if (HYBRID_KINDS.has(normalized)) return 'hybrid';
    if (APD_KINDS.has(normalized)) return 'apd';
    if (POINT_KINDS.has(normalized)) return 'point';
    return 'detector';
  }

  // Flow VMR-011
  function coerceSlotKey(key) {
    if (typeof key === 'number' && Number.isFinite(key)) return String(Math.trunc(key));
    const str = String(key).trim();
    if (/^\d+$/.test(str)) return str;
    const match = str.match(/(\d+)$/);
    return match ? match[1] : str;
  }

  // Flow VMR-012
  function positionsToObject(positions) {
    if (Array.isArray(positions)) {
      return Object.fromEntries(
        positions
          .filter((entry) => entry && typeof entry === 'object')
          .map((entry, index) => [String(Number.isFinite(entry.slot) ? entry.slot : index + 1), entry])
      );
    }
    if (positions && typeof positions === 'object') {
      return Object.fromEntries(
        Object.entries(positions).map(([key, value]) => [coerceSlotKey(key), value])
      );
    }
    return {};
  }

  // Flow VMR-013
  function positionDisplayLabel(slot, component) {
    if (component.display_label) return component.display_label;
    const name = cleanString(component.name || component.label);
    const bands = Array.isArray(component.bands) ? component.bands : [];
    if (name) return `Slot ${slot}: ${name}`;
    if (bands.length) {
      const bandStr = bands.map((band) => {
        const center = numberOrNull(band && band.center_nm);
        const width = numberOrNull(band && band.width_nm);
        return center !== null && width !== null ? `${Math.round(center)}/${Math.round(width)}` : null;
      }).filter(Boolean).join(' + ');
      if (bandStr) return `Slot ${slot}: ${bandStr}`;
    }
    const componentType = cleanString(component.component_type || component.type).replace(/_/g, ' ');
    if (componentType && componentType !== 'unknown') return `Slot ${slot}: ${componentType}`;
    return `Slot ${slot}`;
  }

  // Flow VMR-014
  function normalizeMechanismList(rows) {
    return (Array.isArray(rows) ? rows : [])
      .filter((row) => row && typeof row === 'object')
      .map((mechanism, index) => {
        const routes = routesFromObject(mechanism);
        const positions = positionsToObject(mechanism.positions);
        const normalizedPositions = Object.fromEntries(
          Object.entries(positions).map(([slot, component], posIndex) => {
            const normalizedSlot = coerceSlotKey(slot);
            const entry = component && typeof component === 'object' ? { ...component } : {};
            const slotNum = Number(normalizedSlot);
            entry.slot = Number.isFinite(entry.slot) ? entry.slot : (Number.isFinite(slotNum) ? slotNum : posIndex + 1);
            entry.position_key = entry.position_key || String(slot);
            entry.__routes = routesFromObject(entry).length ? routesFromObject(entry) : routes;
            if (!entry.display_label) {
              entry.display_label = positionDisplayLabel(entry.slot, entry);
            }
            return [normalizedSlot, entry];
          })
        );
        const options = Array.isArray(mechanism.options)
          ? mechanism.options.map((option) => {
              const rawSlot = Number(option.slot);
              const coercedSlot = Number.isFinite(rawSlot) ? rawSlot : Number(coerceSlotKey(option.slot));
              return {
                ...option,
                slot: coercedSlot,
                value: option && option.value && typeof option.value === 'object'
                  ? {
                      ...option.value,
                      slot: Number.isFinite(option.value.slot) ? option.value.slot : coercedSlot,
                      __routes: routesFromObject(option.value).length ? routesFromObject(option.value) : routes,
                    }
                  : option.value,
              };
            })
          : Object.values(normalizedPositions).map((entry) => ({
              slot: entry.slot,
              display_label: entry.display_label || `Slot ${entry.slot}`,
              value: entry,
            }));
        return {
          ...mechanism,
          id: mechanism.id || `mechanism_${index}`,
          __routes: routes,
          positions: normalizedPositions,
          options,
        };
      });
  }

  // Flow VMR-015
  function normalizeIdentifier(value) {
    return cleanString(value).toLowerCase();
  }

  // Flow VMR-016
  function normalizeTargetIds(value) {
    const items = Array.isArray(value) ? value : [value];
    const ids = [];
    const seen = new Set();
    items.forEach((item) => {
      const cleaned = normalizeIdentifier(item);
      if (!cleaned || seen.has(cleaned)) return;
      seen.add(cleaned);
      ids.push(cleaned);
    });
    return ids;
  }

  // Flow VMR-017
  function normalizeEndpointType(value) {
    const normalized = normalizeIdentifier(value).replace(/[\s-]+/g, '_');
    if (!normalized) return 'detector';
    if (['eyepiece', 'eyepieces', 'ocular', 'oculars'].includes(normalized)) return 'eyepiece';
    if (['camera_port', 'cameraport', 'camera_ports'].includes(normalized)) return 'camera_port';
    return normalized;
  }

  // Flow VMR-018
  function normalizeTerminals(rows) {
    return (Array.isArray(rows) ? rows : [])
      .filter((row) => row && typeof row === 'object')
      .map((terminal, index) => {
        const routes = routesFromObject(terminal);
        const endpointType = normalizeEndpointType(terminal.endpoint_type || terminal.type || terminal.kind);
        const baseId = cleanString(terminal.id || terminal.terminal_id || terminal.name || terminal.display_label) || `terminal_${index + 1}`;
        const kind = cleanString(terminal.kind).toLowerCase() || endpointType;
        const out = {
          ...terminal,
          id: baseId,
          terminal_id: baseId,
          endpoint_type: endpointType,
          kind,
          name: cleanString(terminal.name) || cleanString(terminal.display_label) || `Endpoint ${index + 1}`,
          display_label: cleanString(terminal.display_label) || cleanString(terminal.name) || `Endpoint ${index + 1}`,
          detector_class: terminal.detector_class || detectorClass(kind),
          __routes: routes,
          default_enabled: terminal.default_enabled === undefined ? undefined : Boolean(terminal.default_enabled),
          is_digital: terminal.is_digital === undefined ? endpointType !== 'eyepiece' : Boolean(terminal.is_digital),
        };
        const collectionMin = numberOrNull(out.collection_min_nm);
        const collectionMax = numberOrNull(out.collection_max_nm);
        if (endpointType === 'eyepiece' && collectionMin === null && collectionMax === null) {
          out.collection_min_nm = 390;
          out.collection_max_nm = 700;
        }
        return out;
      });
  }

  // Flow VMR-019
  function normalizeSplitters(rows) {
    return (Array.isArray(rows) ? rows : [])
      .filter((row) => row && typeof row === 'object')
      .map((splitter, index) => {
        const routes = routesFromObject(splitter);
        // Flow VMR-020
        const buildBranch = (branch, branchIndex) => {
          const mode = cleanString(branch && branch.mode).toLowerCase() || (branchIndex === 0 ? 'transmitted' : 'reflected');
          let component = branch && branch.component && typeof branch.component === 'object' ? { ...branch.component } : null;
          if (!component && branch && branch.emission_filter && typeof branch.emission_filter === 'object') {
            component = { ...branch.emission_filter };
          }
          if (!component) {
            throw new Error('[VM] normalizeSplitters: splitter branch "' + (cleanString(branch && (branch.id || branch.label)) || (`${index + 1}:${branchIndex + 1}`)) + '" is missing parser component payload.');
          }
          return {
            ...branch,
            id: cleanString(branch && branch.id) || `splitter_${index}_branch_${branchIndex + 1}`,
            label: cleanString(branch && (branch.label || branch.name)) || `Branch ${branchIndex + 1}`,
            mode,
            component,
            target_ids: normalizeTargetIds(branch && branch.target_ids),
            __routes: routesFromObject(branch).length ? routesFromObject(branch) : routes,
          };
        };

        if (!Array.isArray(splitter.branches) || !splitter.branches.length) {
          throw new Error('[VM] normalizeSplitters: splitter "' + (cleanString(splitter && (splitter.id || splitter.name)) || `splitter_${index + 1}`) + '" is missing canonical branches.');
        }
        const branches = splitter.branches.map((branch, branchIndex) => buildBranch(branch, branchIndex));

        return {
          ...splitter,
          id: splitter.id || `splitter_${index}`,
          __routes: routes,
          branches,
          branch_selection_required: splitter.branch_selection_required === undefined
            ? (branches.length > 1 && branches.some((branch) => !branch.target_ids.length))
            : Boolean(splitter.branch_selection_required),
        };
      });
  }

  // Flow VMR-021
  function canonicalElements(rows) {
    return (Array.isArray(rows) ? rows : []).filter((row) => row && typeof row === 'object');
  }

  // A stage mechanism lists its positions once; its selector options are the
  // same positions, each as its own copy.
  // Flow VMR-022
  function withPositionOptions(mechanism) {
    if (Array.isArray(mechanism.options)) return mechanism;
    const positions = Array.isArray(mechanism.positions) ? mechanism.positions : Object.values(mechanism.positions || {});
    return {
      ...mechanism,
      options: positions.map((position) => ({
        slot: position.slot,
        display_label: position.display_label,
        value: JSON.parse(JSON.stringify(position)),
      })),
    };
  }

  // Flow VMR-023
  function virtualMicroscopeProjection(payload, runtimeProjection) {
    if (runtimeProjection && typeof runtimeProjection === 'object') return runtimeProjection;
    const projections = payload && payload.projections && typeof payload.projections === 'object' ? payload.projections : {};
    return projections.virtual_microscope && typeof projections.virtual_microscope === 'object'
      ? projections.virtual_microscope
      : {};
  }

  // Flow VMR-024
  function hasCanonicalDtoContract(payload) {
    if (!payload || typeof payload !== 'object') return false;
    return Array.isArray(payload.sources)
      && Array.isArray(payload.optical_path_elements)
      && Array.isArray(payload.endpoints)
      && Array.isArray(payload.light_paths)
      && payload.light_paths.every((route) =>
        route && typeof route === 'object'
        && route.selected_execution && typeof route.selected_execution === 'object'
        && Array.isArray(route.selected_execution.selected_route_steps)
      );
  }

  // Flow VMR-025
  function canonicalTopologyBindings(payload) {
    const sourceRoutes = new Map();
    const elementBindings = new Map();
    const endpointRoutes = new Map();
    const splitterBranches = new Map();
    const routeCatalog = [];

    // Flow VMR-026
    const addRoute = (map, id, routeId) => {
      const normalizedId = normalizeIdentifier(id);
      const normalizedRoute = normalizeIdentifier(routeId);
      if (!normalizedId || !normalizedRoute) return;
      if (!map.has(normalizedId)) map.set(normalizedId, new Set());
      map.get(normalizedId).add(normalizedRoute);
    };

    // Flow VMR-027
    const ensureElementBinding = (id) => {
      const normalizedId = normalizeIdentifier(id);
      if (!normalizedId) return null;
      if (!elementBindings.has(normalizedId)) {
        elementBindings.set(normalizedId, {
          routes: new Set(),
          illumination: [],
          detection: [],
        });
      }
      return elementBindings.get(normalizedId);
    };

    // Flow VMR-028
    const ensureSplitterBinding = (elementId, selectionMode, routeId) => {
      const normalizedId = normalizeIdentifier(elementId);
      if (!normalizedId) return null;
      if (!splitterBranches.has(normalizedId)) {
        splitterBranches.set(normalizedId, {
          selection_mode: cleanString(selectionMode).toLowerCase() || 'exclusive',
          routes: new Set(),
          branches: [],
          branchIndex: new Map(),
        });
      }
      const binding = splitterBranches.get(normalizedId);
      if (routeId) binding.routes.add(routeId);
      if (cleanString(selectionMode)) binding.selection_mode = cleanString(selectionMode).toLowerCase();
      return binding;
    };

    // Flow VMR-029
    const walkSequence = (sequence, routeId, phase, trail, routeRoutingContext) => {
      let previousElementId = normalizeIdentifier(trail);
      (Array.isArray(sequence) ? sequence : []).forEach((step, stepIndex) => {
        if (!(step && typeof step === 'object')) return;
        const branchBlock = step.branches && typeof step.branches === 'object' ? step.branches : null;
        if (branchBlock) {
          const splitterBinding = ensureSplitterBinding(previousElementId, branchBlock.selection_mode, routeId);
          const routingSteps = routeRoutingContext && Array.isArray(routeRoutingContext[phase]) ? routeRoutingContext[phase] : [];
          const cursor = routeRoutingContext && routeRoutingContext.__cursor && Number.isFinite(routeRoutingContext.__cursor[phase])
            ? routeRoutingContext.__cursor[phase]
            : 0;
          const routingStep = cursor < routingSteps.length ? routingSteps[cursor] : null;
          if (routeRoutingContext && routeRoutingContext.__cursor) routeRoutingContext.__cursor[phase] = cursor + 1;
          const resolvedRoutingBranches = Array.isArray(routingStep && routingStep.routing && routingStep.routing.branches)
            ? routingStep.routing.branches
            : [];
          (Array.isArray(branchBlock.items) ? branchBlock.items : []).forEach((branch, branchIndex) => {
            if (!(branch && typeof branch === 'object')) return;
            const branchId = normalizeIdentifier(branch.branch_id || branch.id) || `branch_${branchIndex + 1}`;
            const resolvedBranch = resolvedRoutingBranches.find((entry) => normalizeIdentifier(entry && (entry.branch_id || entry.id)) === branchId)
              || resolvedRoutingBranches[branchIndex]
              || null;
            const resolvedSequence = Array.isArray(resolvedBranch && resolvedBranch.sequence)
              ? resolvedBranch.sequence.map((item) => ({ ...item }))
              : (Array.isArray(branch.sequence) ? branch.sequence.map((item) => ({ ...item })) : []);
            const dedupeKey = branchId;
            if (!splitterBinding) {
              walkSequence(branch.sequence, routeId, phase, previousElementId, routeRoutingContext);
              return;
            }
            if (!splitterBinding.branchIndex.has(dedupeKey)) {
              splitterBinding.branchIndex.set(dedupeKey, splitterBinding.branches.length);
              splitterBinding.branches.push({
                id: branchId,
                label: cleanString(branch.label) || branchId,
                mode: cleanString(branch.mode).toLowerCase() || '',
                sequence: resolvedSequence,
                target_ids: [],
                __routes: new Set(routeId ? [routeId] : []),
              });
            }
            const entry = splitterBinding.branches[splitterBinding.branchIndex.get(dedupeKey)];
            // Prefer an explicit DTO label over the branch id.
            // The first route to provide a real label wins; subsequent routes keep it.
            if (!entry.label || entry.label === branchId) {
              const candidateLabel = cleanString(branch.label);
              if (candidateLabel) entry.label = candidateLabel;
            }
            entry.sequence = resolvedSequence;
            entry.__routes.add(routeId);
            const endpointIds = [];
            resolvedSequence.forEach((branchStep, branchStepIndex) => {
              if (!(branchStep && typeof branchStep === 'object')) return;
              if (branchStep.endpoint_id) {
                addRoute(endpointRoutes, branchStep.endpoint_id, routeId);
                const endpointId = normalizeIdentifier(branchStep.endpoint_id);
                if (endpointId && !endpointIds.includes(endpointId)) endpointIds.push(endpointId);
              }
              const branchElementBinding = ensureElementBinding(branchStep.optical_path_element_id || branchStep.component_id);
              if (branchElementBinding) {
                branchElementBinding.routes.add(routeId);
                branchElementBinding[phase].push({ route: routeId, index: `${stepIndex}.${branchIndex}.${branchStepIndex}` });
              }
            });
            entry.target_ids = endpointIds.slice();
            walkSequence(branch.sequence, routeId, phase, previousElementId, routeRoutingContext);
          });
          return;
        }
        addRoute(sourceRoutes, step.source_id, routeId);
        addRoute(endpointRoutes, step.endpoint_id, routeId);
        const binding = ensureElementBinding(step.optical_path_element_id);
        if (binding) {
          binding.routes.add(routeId);
          binding[phase].push({ route: routeId, index: stepIndex });
        }
        if (step.optical_path_element_id) previousElementId = normalizeIdentifier(step.optical_path_element_id);
      });
    };

    (Array.isArray(payload && payload.light_paths) ? payload.light_paths : []).forEach((route, routeIndex) => {
      const routeId = normalizeIdentifier(route && (route.id || route.route || route.name));
      if (!routeId) return;
      const selectedSteps = Array.isArray(route && route.selected_execution && route.selected_execution.selected_route_steps)
        ? route.selected_execution.selected_route_steps
        : [];
      const routeRoutingContext = {
        illumination: selectedSteps.filter((step) => step && step.kind === 'routing_component' && step.phase === 'illumination'),
        detection: selectedSteps.filter((step) => step && step.kind === 'routing_component' && step.phase === 'detection'),
        __cursor: { illumination: 0, detection: 0 },
      };
      routeCatalog.push({
        id: routeId,
        label: cleanString(route && (route.name || route.label || route.display_label)) || routeId,
        order: routeIndex,
      });

      walkSequence(route && route.illumination_sequence, routeId, 'illumination', null, routeRoutingContext);
      walkSequence(route && route.detection_sequence, routeId, 'detection', null, routeRoutingContext);
    });

    splitterBranches.forEach((value) => {
      value.routes = Array.from(value.routes);
      value.branches = value.branches.map((branch) => ({
        ...branch,
        __routes: Array.from(branch.__routes || []),
      }));
      value.branchIndex = undefined;
    });

    return { sourceRoutes, elementBindings, endpointRoutes, splitterBranches, routeCatalog };
  }

  // Flow VMR-030
  function orderedRoutesFromSet(routeSet) {
    const routes = normalizeRouteTags(Array.from(routeSet || []));
    if (routes.length) return routes;
    return [];
  }

  // Flow VMR-031
  function canonicalElementRoutes(element, topologyBindings) {
    const binding = topologyBindings && topologyBindings.elementBindings
      ? topologyBindings.elementBindings.get(normalizeIdentifier(element && element.id))
      : null;
    const boundRoutes = orderedRoutesFromSet(binding && binding.routes);
    if (boundRoutes.length) return boundRoutes;
    return [];
  }

  // Flow VMR-032
  function sortByRouteOccurrence(left, right) {
    const leftValue = Number.isFinite(left) ? left : Number.MAX_SAFE_INTEGER;
    const rightValue = Number.isFinite(right) ? right : Number.MAX_SAFE_INTEGER;
    return leftValue - rightValue;
  }

  // Flow VMR-033
  function sequenceStepIds(sequence, key) {
    const ids = [];
    (Array.isArray(sequence) ? sequence : []).forEach((step) => {
      if (!(step && typeof step === 'object')) return;
      if (step[key]) {
        const normalized = normalizeIdentifier(step[key]);
        if (normalized && !ids.includes(normalized)) ids.push(normalized);
      }
      const branchBlock = step.branches && typeof step.branches === 'object' ? step.branches : null;
      if (branchBlock) {
        (Array.isArray(branchBlock.items) ? branchBlock.items : []).forEach((branch) => {
          ids.push(...sequenceStepIds(branch && branch.sequence, key));
        });
      }
    });
    return ids.filter((id, index) => ids.indexOf(id) === index);
  }

  // Flow VMR-034
  function sequenceBranchBlocks(sequence) {
    const blocks = [];
    (Array.isArray(sequence) ? sequence : []).forEach((step) => {
      if (!(step && typeof step === 'object')) return;
      const branchBlock = step.branches && typeof step.branches === 'object' ? step.branches : null;
      if (!branchBlock) return;
      blocks.push({
        selection_mode: cleanString(branchBlock.selection_mode).toLowerCase() || 'exclusive',
        items: (Array.isArray(branchBlock.items) ? branchBlock.items : []).map((branch) => ({
          ...branch,
          sequence: Array.isArray(branch && branch.sequence) ? branch.sequence.map((branchStep) => ({ ...branchStep })) : [],
        })),
      });
    });
    return blocks;
  }

  // Flow VMR-035
  function canonicalRouteTopology(payload, topologyBindings) {
    const routeUsageById = new Map(
      (Array.isArray(payload && payload.route_hardware_usage) ? payload.route_hardware_usage : [])
        .filter((entry) => entry && typeof entry === 'object')
        .map((entry) => [normalizeIdentifier(entry.route_id), { ...entry }])
    );

    const routes = (Array.isArray(payload && payload.light_paths) ? payload.light_paths : [])
      .filter((route) => route && typeof route === 'object')
      .map((route, routeIndex) => {
        const routeId = normalizeIdentifier(route.id || route.route || route.name) || `route_${routeIndex + 1}`;
        const routeUsage = routeUsageById.get(routeId) || null;
        const explicitSourceIds = sequenceStepIds(route.illumination_sequence, 'source_id');
        const explicitEndpointIds = sequenceStepIds(route.detection_sequence, 'endpoint_id');
        const explicitElementIds = [
          ...sequenceStepIds(route.illumination_sequence, 'optical_path_element_id'),
          ...sequenceStepIds(route.detection_sequence, 'optical_path_element_id'),
        ].filter((value, index, items) => items.indexOf(value) === index);
        return {
          id: routeId,
          label: cleanString(route.name || route.label || route.display_label) || routeId,
          order: routeIndex,
          record: { ...route },
          routeHardwareUsage: routeUsage ? { ...routeUsage } : null,
          routeLocalHardwareUsage: routeUsage
            ? {
                hardware_inventory_ids: Array.isArray(routeUsage.hardware_inventory_ids) ? routeUsage.hardware_inventory_ids.slice() : [],
                endpoint_inventory_ids: Array.isArray(routeUsage.endpoint_inventory_ids) ? routeUsage.endpoint_inventory_ids.slice() : [],
              }
            : { hardware_inventory_ids: [], endpoint_inventory_ids: [] },
          branchBlocks: (
            routeUsage && Array.isArray(routeUsage.branch_blocks) && routeUsage.branch_blocks.length
              ? routeUsage.branch_blocks
              : [
                  ...sequenceBranchBlocks(route.illumination_sequence),
                  ...sequenceBranchBlocks(route.detection_sequence),
                ]
          ).map((block) => ({ ...block })),
          explicitSourceIds,
          explicitEndpointIds,
          explicitElementIds,
        };
      });

    return {
      routeCatalog: Array.isArray(topologyBindings && topologyBindings.routeCatalog)
        ? topologyBindings.routeCatalog.map((entry) => ({ ...entry }))
        : routes.map((route) => ({ id: route.id, label: route.label, order: route.order })),
      routes,
    };
  }

  // Flow VMR-036
  function canonicalStagePayload(payload, topologyBindings, runtimeProjection) {
    const stageRoles = ['cube', 'excitation', 'dichroic', 'emission', 'analyzer'];
    const out = Object.fromEntries(stageRoles.map((stageRole) => [stageRole, []]));
    const vmProjection = virtualMicroscopeProjection(payload, runtimeProjection);
    const projectionStages = vmProjection.stages && typeof vmProjection.stages === 'object'
      ? vmProjection.stages
      : null;

    // Flow VMR-037
    function sequenceUseForElement(element) {
      const binding = topologyBindings && topologyBindings.elementBindings
        ? topologyBindings.elementBindings.get(normalizeIdentifier(element && element.id))
        : null;
      return {
        illumination: Array.isArray(binding && binding.illumination) ? binding.illumination.map((entry) => ({ ...entry })) : [],
        detection: Array.isArray(binding && binding.detection) ? binding.detection.map((entry) => ({ ...entry })) : [],
      };
    }

    // Flow VMR-038
    function enrichMechanism(mechanism, stageRole) {
      const cloned = { ...(mechanism || {}), type: (mechanism && (mechanism.element_type || mechanism.type)) || 'mechanism' };
      const routes = routesFromObject(cloned).length
        ? routesFromObject(cloned)
        : canonicalElementRoutes({ ...(cloned || {}), stage_role: stageRole }, topologyBindings);
      if (routes.length) {
        cloned.routes = routes;
        cloned.path = routes[0];
        cloned.__routes = routes;
      }
      cloned.__sequence_use = sequenceUseForElement(cloned);
      if (cloned.positions && typeof cloned.positions === 'object') {
        cloned.positions = Object.fromEntries(
          Object.entries(positionsToObject(cloned.positions)).map(([slot, value]) => [slot, value && typeof value === 'object' ? { ...value } : value])
        );
      }
      if (Array.isArray(cloned.options)) {
        cloned.options = cloned.options.map((option) => ({
          ...(option || {}),
          value: option && option.value && typeof option.value === 'object'
            ? {
                ...option.value,
                __routes: routesFromObject(option.value).length ? routesFromObject(option.value) : routes,
              }
            : option.value,
        }));
      }
      return cloned;
    }

    if (projectionStages) {
      stageRoles.forEach((stageRole) => {
        out[stageRole] = canonicalElements(projectionStages[stageRole]).map((mechanism) => enrichMechanism(withPositionOptions(mechanism), stageRole));
      });
    } else {
      canonicalElements(payload && payload.optical_path_elements).forEach((element) => {
        const stageRole = cleanString(element && element.stage_role).toLowerCase();
        if (!stageRoles.includes(stageRole)) return;
        out[stageRole].push(enrichMechanism(element, stageRole));
      });
    }

    Object.keys(out).forEach((stageRole) => {
      out[stageRole].sort((left, right) => {
        const leftUse = left && left.__sequence_use;
        const rightUse = right && right.__sequence_use;
        const leftIllum = Array.isArray(leftUse && leftUse.illumination) && leftUse.illumination.length
          ? Math.min(...leftUse.illumination.map((entry) => entry.index))
          : null;
        const rightIllum = Array.isArray(rightUse && rightUse.illumination) && rightUse.illumination.length
          ? Math.min(...rightUse.illumination.map((entry) => entry.index))
          : null;
        const leftDetect = Array.isArray(leftUse && leftUse.detection) && leftUse.detection.length
          ? Math.min(...leftUse.detection.map((entry) => entry.index))
          : null;
        const rightDetect = Array.isArray(rightUse && rightUse.detection) && rightUse.detection.length
          ? Math.min(...rightUse.detection.map((entry) => entry.index))
          : null;
        const illumOrder = sortByRouteOccurrence(leftIllum, rightIllum);
        if (illumOrder !== 0) return illumOrder;
        const detectOrder = sortByRouteOccurrence(leftDetect, rightDetect);
        if (detectOrder !== 0) return detectOrder;
        return cleanString(left && (left.display_label || left.name || left.id)).localeCompare(cleanString(right && (right.display_label || right.name || right.id)));
      });
    });
    return out;
  }

  // Flow VMR-039
  function canonicalSourceMechanisms(payload, topologyBindings) {
    return canonicalElements(payload && payload.sources).map((source, index) => {
      const routes = orderedRoutesFromSet(
        topologyBindings && topologyBindings.sourceRoutes
          ? topologyBindings.sourceRoutes.get(normalizeIdentifier(source && source.id))
          : null
      );
      const value = {
        ...(source || {}),
        slot: 1,
        __routes: routes,
      };
      return {
        id: cleanString(source && source.id) || `source_${index + 1}`,
        name: cleanString(source && (source.name || source.display_label)) || `Source ${index + 1}`,
        display_label: cleanString(source && (source.display_label || source.name)) || `Source ${index + 1}`,
        __routes: routes,
        positions: { 1: value },
        options: [{ slot: 1, display_label: value.display_label || value.name || `Source ${index + 1}`, value }],
      };
    });
  }

  // Flow VMR-040
  function canonicalEndpointPayload(payload, topologyBindings) {
    return canonicalElements(payload && payload.endpoints).map((endpoint) => {
      const routes = orderedRoutesFromSet(
        topologyBindings && topologyBindings.endpointRoutes
          ? topologyBindings.endpointRoutes.get(normalizeIdentifier(endpoint && endpoint.id))
          : null
      );
      return { ...(endpoint || {}), __routes: routes };
    });
  }

  // Flow VMR-041
  function canonicalSplitterPayload(payload, topologyBindings, runtimeProjection) {
    const vmProjection = virtualMicroscopeProjection(payload, runtimeProjection);
    const projectionSplitters = Array.isArray(vmProjection.splitters) ? vmProjection.splitters : null;
    if (projectionSplitters) {
      // Projection-authored splitter payloads are the authoritative parser contract.
      return canonicalElements(projectionSplitters).map((splitter, index) => {
        const routes = routesFromObject(splitter).length
          ? routesFromObject(splitter)
          : canonicalElementRoutes({ ...(splitter || {}), stage_role: 'splitter' }, topologyBindings);
        const branches = canonicalElements(splitter && splitter.branches).map((branch, branchIndex) => {
          const payloadBranch = {
            ...(branch || {}),
            id: cleanString(branch && branch.id) || `${cleanString(splitter && splitter.id) || 'splitter'}_branch_${branchIndex + 1}`,
            label: cleanString(branch && (branch.label || branch.name)) || `Branch ${branchIndex + 1}`,
            mode: cleanString(branch && branch.mode).toLowerCase() || (branchIndex === 0 ? 'transmitted' : 'reflected'),
            component: branch && branch.component && typeof branch.component === 'object' ? { ...branch.component } : branch && branch.component,
            target_ids: normalizeTargetIds(branch && (branch.target_ids || branch.targets || branch.endpoint_id || branch.endpoint_ids || [])),
            sequence: Array.isArray(branch && branch.sequence) ? branch.sequence.map((step) => ({ ...(step || {}) })) : [],
            __routes: routesFromObject(branch).length ? routesFromObject(branch) : routes,
          };
          const branchRoutes = payloadBranch.__routes.length ? payloadBranch.__routes : routes;
          if (branchRoutes.length) {
            payloadBranch.routes = branchRoutes;
            payloadBranch.path = branchRoutes[0];
          }
          return payloadBranch;
        });
        const row = {
          ...(splitter || {}),
          id: cleanString(splitter && splitter.id) || `splitter_${index + 1}`,
          name: cleanString(splitter && (splitter.name || splitter.display_label)) || `Splitter ${index + 1}`,
          display_label: cleanString(splitter && (splitter.display_label || splitter.name)) || `Splitter ${index + 1}`,
          branches,
        };
        if (routes.length) {
          row.routes = routes;
          row.path = routes[0];
        }
        return row;
      });
    }
    const passthroughBranchComponent = {
      component_type: 'passthrough',
      type: 'passthrough',
      label: 'Passthrough',
      display_label: 'Passthrough',
      spectral_ops: {
        illumination: [{ op: 'passthrough' }],
        detection: [{ op: 'passthrough' }],
      },
    };
    // Flow VMR-042
    const branchSequenceComponent = (step) => {
      if (!(step && typeof step === 'object')) return null;
      if (!(step.spectral_ops && typeof step.spectral_ops === 'object')) return null;
      const label = cleanString(step.position_label || step.display_label || step.component_id) || 'Branch optical component';
      const detectionOps = Array.isArray(step.spectral_ops.detection) ? step.spectral_ops.detection : [];
      const firstBandpass = detectionOps.find((op) => op && op.op === 'bandpass');
      return {
        id: cleanString(step.component_id) || undefined,
        component_type: cleanString(step.component_type || step.type) || 'optical_component',
        type: cleanString(step.component_type || step.type) || 'optical_component',
        label,
        display_label: label,
        position_id: cleanString(step.position_id) || undefined,
        position_key: cleanString(step.position_key) || undefined,
        center_nm: numberOrNull(firstBandpass && firstBandpass.center_nm),
        width_nm: numberOrNull(firstBandpass && firstBandpass.width_nm),
        spectral_ops: {
          illumination: Array.isArray(step.spectral_ops.illumination) ? step.spectral_ops.illumination.map((op) => ({ ...op })) : [],
          detection: detectionOps.map((op) => ({ ...op })),
        },
        _unsupported_spectral_model: Boolean(step.unsupported_reason),
      };
    };
    return canonicalElements(payload && payload.optical_path_elements)
      .filter((element) => cleanString(element && element.stage_role).toLowerCase() === 'splitter')
      .map((element, index) => {
        const routes = canonicalElementRoutes(element, topologyBindings);
        const routeBranchBinding = topologyBindings && topologyBindings.splitterBranches
          ? topologyBindings.splitterBranches.get(normalizeIdentifier(element && element.id))
          : null;
        const branchSource = Array.isArray(routeBranchBinding && routeBranchBinding.branches) && routeBranchBinding.branches.length
          ? routeBranchBinding.branches
          : (Array.isArray(element && element.branches) ? element.branches : []);
        const branches = branchSource.map((branch, branchIndex) => {
          const sequence = Array.isArray(branch && branch.sequence) ? branch.sequence.map((item) => ({ ...item })) : [];
          const explicitComponent = branch && branch.component && typeof branch.component === 'object' ? { ...branch.component } : null;
          const resolvedComponent = sequence.map((step) => branchSequenceComponent(step)).find(Boolean);
          const component = explicitComponent && explicitComponent.spectral_ops ? explicitComponent : (resolvedComponent || { ...passthroughBranchComponent });
          const payloadBranch = {
            id: cleanString(branch && branch.id) || `${cleanString(element && element.id) || 'splitter'}_branch_${branchIndex + 1}`,
            label: cleanString(branch && (branch.label || branch.name)) || `Branch ${branchIndex + 1}`,
            mode: cleanString(branch && branch.mode).toLowerCase() || (branchIndex === 0 ? 'transmitted' : 'reflected'),
            component,
            target_ids: normalizeTargetIds(branch && (branch.target_ids || branch.targets || branch.endpoint_id || branch.endpoint_ids || [])),
            sequence,
            __routes: normalizeRouteTags(branch && (branch.__routes || branch.routes || branch.path || branch.route)),
          };
          const branchRoutes = payloadBranch.__routes.length ? payloadBranch.__routes : routes;
          if (branchRoutes.length) {
            payloadBranch.routes = branchRoutes;
            payloadBranch.path = branchRoutes[0];
          }
          return payloadBranch;
        });
        const row = {
          id: cleanString(element && element.id) || `splitter_${index + 1}`,
          name: cleanString(element && (element.name || element.display_label)) || `Splitter ${index + 1}`,
          display_label: cleanString(element && (element.display_label || element.name)) || `Splitter ${index + 1}`,
          branches,
          selection_mode: cleanString(routeBranchBinding && routeBranchBinding.selection_mode).toLowerCase() || cleanString(element && element.selection_mode).toLowerCase() || (branches.length <= 1 ? 'fixed' : 'multiple'),
          branch_selection_required: (cleanString(routeBranchBinding && routeBranchBinding.selection_mode).toLowerCase() || cleanString(element && element.selection_mode).toLowerCase()) === 'exclusive' && branches.length > 1,
        };
        if (routes.length) {
          row.routes = routes;
          row.path = routes[0];
        }
        return row;
      });
  }

  // Flow VMR-043
  function terminalsAsDetectorMechanisms(terminals) {
    return (Array.isArray(terminals) ? terminals : []).map((terminal, index) => {
      const routes = terminal.__routes || routesFromObject(terminal);
      const slot = 1;
      const value = {
        ...terminal,
        slot,
        __routes: routes,
      };

      return {
        id: `terminal_mechanism_${cleanString(terminal.id || terminal.terminal_id || index + 1)}`,
        display_label: terminal.display_label || terminal.name || `Endpoint ${index + 1}`,
        name: terminal.name || terminal.display_label || `Endpoint ${index + 1}`,
        __routes: routes,
        positions: { [slot]: value },
        options: [{ slot, display_label: value.display_label || value.name || 'Endpoint', value }],
      };
    });
  }

  // Flow VMR-044
  function deriveStageGroupAdapters(payload, topologyBindings, runtimeProjection) {
    const normalizedTerminals = normalizeTerminals(canonicalEndpointPayload(payload, topologyBindings));
    const stageSource = canonicalStagePayload(payload, topologyBindings, runtimeProjection);
    const splitterSource = canonicalSplitterPayload(payload, topologyBindings, runtimeProjection);
    return {
      lightSources: normalizeMechanismList(canonicalSourceMechanisms(payload, topologyBindings)),
      stages: {
        cube: normalizeMechanismList(stageSource && stageSource.cube),
        excitation: normalizeMechanismList(stageSource && stageSource.excitation),
        dichroic: normalizeMechanismList(stageSource && stageSource.dichroic),
        emission: normalizeMechanismList(stageSource && stageSource.emission),
        analyzer: normalizeMechanismList(stageSource && stageSource.analyzer),
      },
      splitters: normalizeSplitters(splitterSource),
      terminals: normalizedTerminals,
      detectors: terminalsAsDetectorMechanisms(normalizedTerminals),
    };
  }

  // Flow VMR-045
  function normalizeInstrumentPayload(rawPayload, options) {
    const inputPayload = rawPayload && typeof rawPayload === 'object' ? rawPayload : {};
    if (!hasCanonicalDtoContract(inputPayload)) {
      throw new Error('[VM] normalizeInstrumentPayload: missing canonical DTO contract (sources/optical_path_elements/endpoints/light_paths with selected_execution).');
    }
    const payload = inputPayload;
    const projections = payload.projections && typeof payload.projections === 'object' ? payload.projections : {};
    const runtimeProjection = projections.virtual_microscope && typeof projections.virtual_microscope === 'object'
      ? projections.virtual_microscope
      : {};
    const simulationMeta = payload.simulation && typeof payload.simulation === 'object' ? payload.simulation : {};
    const topologyBindings = canonicalTopologyBindings(payload);
    const routeTopology = canonicalRouteTopology(payload, topologyBindings);
    const derivedStageAdapters = deriveStageGroupAdapters(payload, topologyBindings, runtimeProjection);
    const normalized = {
      metadata: payload.metadata || {},
      // Authoritative downstream DTO surfaces.
      routeTopology,
      routeHardwareUsage: Array.isArray(payload.route_hardware_usage) ? payload.route_hardware_usage : [],
      // Derived compatibility adapters reconstructed from the authoritative payload.
      lightSources: derivedStageAdapters.lightSources,
      cube: derivedStageAdapters.stages.cube,
      excitation: derivedStageAdapters.stages.excitation,
      dichroic: derivedStageAdapters.stages.dichroic,
      emission: derivedStageAdapters.stages.emission,
      analyzer: derivedStageAdapters.stages.analyzer,
      splitters: derivedStageAdapters.splitters,
      detectors: derivedStageAdapters.detectors,
      terminals: derivedStageAdapters.terminals,
      validPaths: Array.isArray(runtimeProjection.valid_paths || payload.valid_paths) ? (runtimeProjection.valid_paths || payload.valid_paths) : [],
      routeOptions: [],
      defaultRoute: cleanString(simulationMeta.default_route || payload.default_route || (topologyBindings.routeCatalog[0] && topologyBindings.routeCatalog[0].id)).toLowerCase() || null,
      strictHardwareTruth: true,
      simulationMode: 'strict',
    };
    const explicitRouteOptions = normalizeRouteCatalog(
      simulationMeta.route_catalog
      || (Array.isArray(payload.light_paths) ? payload.light_paths.map((route) => ({ id: route.id, label: route.name })) : [])
    );
    normalized.routeOptions = explicitRouteOptions;
    if (!normalized.defaultRoute || !normalized.routeOptions.some((entry) => entry.id === normalized.defaultRoute)) {
      normalized.defaultRoute = normalized.routeOptions[0] ? normalized.routeOptions[0].id : null;
    }
    return normalized;
  }

  // Flow VMR-046
  function normalizePoints(rawPoints) {
    if (!Array.isArray(rawPoints)) return [];
    const points = rawPoints
      .map((point) => {
        if (Array.isArray(point)) return { x: Number(point[0]), y: Number(point[1]) };
        const x = Number(point && (point.x ?? point.wl ?? point.wavelength ?? point.nm));
        const y = Number(point && (point.y ?? point.value ?? point.intensity ?? point.v));
        return { x, y };
      })
      .filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y))
      .sort((a, b) => a.x - b.x);
    if (!points.length) return [];
    const max = Math.max(...points.map((point) => point.y));
    const scale = max > 0 && max <= 1.05 ? 100 : 1;
    return points.map((point) => ({ x: point.x, y: point.y * scale }));
  }

  // Flow VMR-047
  function normalizeResultsShape(data) {
    if (Array.isArray(data)) return data;
    if (Array.isArray(data && data.results)) return data.results;
    if (Array.isArray(data && data.proteins)) return data.proteins;
    return [];
  }


  // Flow VMR-048
  function defaultStateRecord(record) {
    const states = Array.isArray(record && record.states) ? record.states : [];
    return states.find((state) => Boolean(state && (state.is_default || state.default))) || states[0] || null;
  }

  // Flow VMR-049
  function firstDefinedNumber(...values) {
    for (const value of values) {
      const numeric = numberOrNull(value);
      if (numeric !== null) return numeric;
    }
    return null;
  }

  // Flow VMR-050
  function findMaxima(record, fallback) {
    const state = defaultStateRecord(record);
    const exMax = firstDefinedNumber(
      record && (record.exMax ?? record.ex_max ?? record.exc_max ?? record.excitation_max),
      state && (state.exMax ?? state.ex_max ?? state.exc_max ?? state.excitation_max),
      record && record.default_state && (record.default_state.exMax ?? record.default_state.ex_max),
    );
    const emMax = firstDefinedNumber(
      record && (record.emMax ?? record.em_max ?? record.emission_max),
      state && (state.emMax ?? state.em_max ?? state.emission_max),
      record && record.default_state && (record.default_state.emMax ?? record.default_state.em_max),
    );
    return {
      exMax: exMax ?? (fallback && fallback.exMax) ?? null,
      emMax: emMax ?? (fallback && fallback.emMax) ?? null,
    };
  }

  // Flow VMR-051
  function gaussianPointSeries(center, sigmaNm, minNm, maxNm, stepNm) {
    if (center === null || center === undefined) return [];
    const sigma = Math.max(8, numberOrNull(sigmaNm) ?? 35);
    const start = Math.max(300, Math.round((numberOrNull(minNm) ?? (center - (sigma * 4))) / 5) * 5);
    const stop = Math.min(1800, Math.round((numberOrNull(maxNm) ?? (center + (sigma * 4))) / 5) * 5);
    const step = Math.max(2, numberOrNull(stepNm) ?? 5);
    const points = [];
    for (let wavelength = start; wavelength <= stop + 1e-9; wavelength += step) {
      const exponent = -0.5 * (((wavelength - center) / sigma) ** 2);
      points.push({ x: Number(wavelength.toFixed(3)), y: Number((Math.exp(exponent) * 100).toFixed(6)) });
    }
    return points;
  }

  // Flow VMR-052
  function synthesizeSpectrumFromMaxima(kind, maximum) {
    const maxNm = numberOrNull(maximum);
    if (maxNm === null) return [];
    if (kind === 'ex2p') {
      return gaussianPointSeries(maxNm * 2, 80, maxNm * 2 - 260, maxNm * 2 + 260, 10);
    }
    if (kind === 'em') {
      return gaussianPointSeries(maxNm, 42, maxNm - 110, maxNm + 150, 5);
    }
    return gaussianPointSeries(maxNm, 34, maxNm - 130, maxNm + 110, 5);
  }

  // Flow VMR-053
  function stateScalar(record, keys, fallback = null) {
    const state = defaultStateRecord(record);
    const candidates = [];
    (Array.isArray(keys) ? keys : [keys]).forEach((key) => {
      candidates.push(record && record[key]);
      candidates.push(state && state[key]);
      candidates.push(record && record.default_state && record.default_state[key]);
    });
    const numeric = firstDefinedNumber(...candidates);
    return numeric ?? fallback;
  }

  // Flow VMR-054
  function normalizeFPbaseSearchResults(data) {
    return normalizeResultsShape(data).map((protein, index) => {
      const maxima = findMaxima(protein, null);
      const key = cleanString(protein && (protein.uuid || protein.slug || protein.id || protein.name)) || `protein_${index + 1}`;
      return {
        key,
        canonicalKey: key,
        id: protein && protein.id != null ? String(protein.id) : '',
        uuid: cleanString(protein && protein.uuid),
        slug: cleanString(protein && protein.slug),
        name: cleanString(protein && protein.name) || key,
        exMax: maxima.exMax,
        emMax: maxima.emMax,
        brightness: stateScalar(protein, ['brightness', 'spectral_brightness']),
        ec: stateScalar(protein, ['ec', 'ext_coeff', 'extinction_coefficient']),
        qy: stateScalar(protein, ['qy', 'quantum_yield']),
        raw: protein,
      };
    });
  }

  // Flow VMR-055
  function normalizeTypeToken(spectrum) {
    const raw = [
      spectrum && spectrum.spectrum_type,
      spectrum && spectrum.type,
      spectrum && spectrum.subtype,
      spectrum && spectrum.category,
      spectrum && spectrum.name,
      spectrum && spectrum.label,
      spectrum && spectrum.kind,
    ].map((value) => cleanString(value)).filter(Boolean).join(' ').toLowerCase();
    const token = raw.replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim();
    if (!token) return '';
    if (/\b(2p|two photon|two photons|two-photon|2 photon|twophoton|multiphoton)\b/.test(token)) return 'ex2p';
    if (/\b(em|emission|fluorescence|fluo)\b/.test(token)) return 'em';
    if (/\b(ex|excitation|absorption|absorbance|1p|one photon|one-photon)\b/.test(token)) return 'ex1p';
    return token;
  }

  // Flow VMR-056
  function matchSpectrumType(token, aliases) {
    const normalizedToken = cleanString(token).toLowerCase();
    return aliases.some((alias) => {
      const normalizedAlias = cleanString(alias).toLowerCase();
      return normalizedToken === normalizedAlias || normalizedToken.includes(normalizedAlias);
    });
  }

  // Flow VMR-057
  function pointsFromSpectrumRow(row) {
    if (Array.isArray(row)) return normalizePoints(row);
    return normalizePoints(
      row && (row.data || row.points || row.values || row.spectrum || row.curve || row.trace || row.measurements)
    );
  }

  // Flow VMR-058
  function collectSpectraContainers(detail) {
    const containers = [];
    const visited = new Set();
    const queue = [detail];
    while (queue.length) {
      const current = queue.shift();
      if (!current || typeof current !== 'object' || visited.has(current)) continue;
      visited.add(current);
      [current.spectra, current.spectrum, current.spectral_data, current.data, current.rows].forEach((value) => {
        if (Array.isArray(value) && value.length) containers.push(value);
      });
      if (Array.isArray(current.states)) queue.push(...current.states);
      if (current.default_state && typeof current.default_state === 'object') queue.push(current.default_state);
      if (current.state && typeof current.state === 'object') queue.push(current.state);
      if (current.protein && typeof current.protein === 'object') queue.push(current.protein);
      if (current.fp && typeof current.fp === 'object') queue.push(current.fp);
      if (current.fluorophore && typeof current.fluorophore === 'object') queue.push(current.fluorophore);
      if (Array.isArray(current.results)) queue.push(...current.results);
      if (Array.isArray(current.proteins)) queue.push(...current.proteins);
    }
    return containers;
  }

  // Flow VMR-059
  function collectTopLevelSpectra(detail) {
    return collectSpectraContainers(detail).flatMap((collection) => collection);
  }

  // Flow VMR-060
  function extractSpectra(detail, aliases) {
    for (const collection of collectSpectraContainers(detail)) {
      for (const spectrum of collection) {
        const token = normalizeTypeToken(spectrum);
        if (!matchSpectrumType(token, aliases)) continue;
        const points = pointsFromSpectrumRow(spectrum);
        if (points.length) return points;
      }
    }
    return [];
  }

  // Flow VMR-061
  function spectrumFromAliases(spectra, aliases) {
    return extractSpectra({ spectra: Array.isArray(spectra) ? spectra : [] }, aliases);
  }

  // Flow VMR-062
  function summarizeSpectrumSources(spectrumSources) {
    const preferredOrder = ['api', 'detail', 'bundled_cache', 'synthetic'];
    const seen = [];
    preferredOrder.forEach((source) => {
      if (Object.values(spectrumSources || {}).includes(source) && !seen.includes(source)) {
        seen.push(source);
      }
    });
    Object.values(spectrumSources || {}).forEach((source) => {
      const cleaned = cleanString(source).toLowerCase();
      if (cleaned && !seen.includes(cleaned)) seen.push(cleaned);
    });
    return seen.join('+') || 'none';
  }

  // Flow VMR-063
  function normalizedStateName(state, index) {
    const rawName = cleanString(state && (state.name || state.label));
    if (/^default$/i.test(rawName)) return 'Default state';
    return rawName || (index === 0 ? 'Default state' : `State ${index + 1}`);
  }

  // Flow VMR-064
  function spectrumRowCandidates(row) {
    const protein = row && (row.protein || row.fp || row.fluorophore || {});
    const state = row && (row.state || row.fp_state || {});
    const proteinKeys = [
      cleanString(row && row.protein_uuid),
      cleanString(row && row.protein_slug),
      cleanString(row && row.protein_name),
      cleanString(protein && (protein.uuid || protein.slug || protein.name || protein.id)),
    ].filter(Boolean);
    const stateKeys = [
      cleanString(row && row.state_uuid),
      cleanString(row && row.state_slug),
      cleanString(row && row.state_name),
      cleanString(state && (state.uuid || state.slug || state.name || state.id)),
    ].filter(Boolean);
    return { proteinKeys, stateKeys };
  }

  // Flow VMR-065
  function normalizeFPbaseSpectraResponse(data) {
    const rows = [];
    // Flow VMR-066
    const enqueue = (row) => {
      if (!row || typeof row !== 'object') return;
      const points = pointsFromSpectrumRow(row);
      if (!points.length && Array.isArray(row.spectra)) {
        row.spectra.forEach(enqueue);
        return;
      }
      if (!points.length) return;
      const token = normalizeTypeToken(row);
      const type = matchSpectrumType(token, ['ex2p', '2p', 'two photon'])
        ? 'ex2p'
        : matchSpectrumType(token, ['em', 'emission', 'fluorescence'])
          ? 'em'
          : 'ex1p';
      const { proteinKeys, stateKeys } = spectrumRowCandidates(row);
      rows.push({
        type,
        points,
        proteinKeys,
        stateKeys,
      });
    };

    if (Array.isArray(data)) data.forEach(enqueue);
    if (data && typeof data === 'object') {
      [data.results, data.spectra, data.data, data.rows].forEach((collection) => {
        if (Array.isArray(collection)) collection.forEach(enqueue);
      });
      if (Array.isArray(data.states)) {
        data.states.forEach((state) => {
          if (Array.isArray(state && state.spectra)) {
            state.spectra.forEach((spectrum) => enqueue({ ...spectrum, state_slug: state.slug, state_name: state.name }));
          }
        });
      }
      if (Array.isArray(data.proteins)) {
        data.proteins.forEach((protein) => {
          if (Array.isArray(protein && protein.states)) {
            protein.states.forEach((state) => {
              if (Array.isArray(state && state.spectra)) {
                state.spectra.forEach((spectrum) => enqueue({
                  ...spectrum,
                  protein_uuid: protein.uuid,
                  protein_slug: protein.slug,
                  protein_name: protein.name,
                  state_slug: state.slug,
                  state_name: state.name,
                }));
              }
            });
          }
        });
      }
    }
    return rows;
  }

  // Flow VMR-067
  function stateRecordFromRaw(state, index, detail, fallbackSummary) {
    const spectra = [];
    if (Array.isArray(state && state.spectra)) spectra.push(...state.spectra);
    if (!spectra.length) spectra.push(...collectTopLevelSpectra(detail));
    const spectraOrigin = cleanString(fallbackSummary && fallbackSummary.sourceOrigin).toLowerCase() || 'detail';
    const maxima = findMaxima(state, findMaxima(detail, fallbackSummary));
    const ec = firstDefinedNumber(
      state && (state.ec ?? state.ext_coeff ?? state.extinction_coefficient),
      detail && (detail.ec ?? detail.ext_coeff ?? detail.extinction_coefficient),
      fallbackSummary && fallbackSummary.ec,
    );
    const qy = firstDefinedNumber(
      state && (state.qy ?? state.quantum_yield),
      detail && (detail.qy ?? detail.quantum_yield),
      fallbackSummary && fallbackSummary.qy,
    );
    const brightness = firstDefinedNumber(
      state && (state.brightness ?? state.spectral_brightness),
      detail && (detail.brightness ?? detail.spectral_brightness),
      fallbackSummary && fallbackSummary.brightness,
    );
    const ex1p = spectrumFromAliases(spectra, ['excitation', 'absorption', '1p', ' ex']);
    const ex2p = spectrumFromAliases(spectra, ['2p', 'two-photon', 'two photon']);
    const em = spectrumFromAliases(spectra, ['emission', ' em']);
    const spectrumSources = {
      ex1p: ex1p.length ? spectraOrigin : null,
      ex2p: ex2p.length ? spectraOrigin : null,
      em: em.length ? spectraOrigin : null,
    };
    return {
      key: cleanString(state && (state.uuid || state.slug || state.id || state.name)) || `state_${index + 1}`,
      slug: cleanString(state && state.slug),
      name: normalizedStateName(state, index),
      isDefault: Boolean(state && (state.is_default || state.default || index === 0)),
      ex1p,
      ex2p,
      em,
      exMax: maxima.exMax,
      emMax: maxima.emMax,
      ec,
      qy,
      brightness,
      spectrumSources,
      spectraSource: summarizeSpectrumSources(spectrumSources),
    };
  }

  // Flow VMR-068
  function ensureStateList(detail, summary) {
    const rawStates = Array.isArray(detail && detail.states) && detail.states.length
      ? detail.states
      : [detail && detail.default_state ? detail.default_state : detail || {}];
    const states = rawStates.map((state, index) => stateRecordFromRaw(state, index, detail, summary));
    if (!states.length) {
      states.push({
        key: 'default',
        slug: 'default',
        name: 'Default state',
        isDefault: true,
        ex1p: [],
        ex2p: [],
        em: [],
        exMax: summary && summary.exMax,
        emMax: summary && summary.emMax,
        ec: summary && summary.ec,
        qy: summary && summary.qy,
        brightness: summary && summary.brightness,
        spectrumSources: { ex1p: null, ex2p: null, em: null },
        spectraSource: 'none',
      });
    }
    return states;
  }

  // Flow VMR-069
  function matchStateRecord(states, row) {
    const aliases = new Set((row.stateKeys || []).map((item) => cleanString(item).toLowerCase()).filter(Boolean));
    let matched = null;
    if (aliases.size) {
      matched = states.find((state) => aliases.has(cleanString(state.key).toLowerCase()) || aliases.has(cleanString(state.slug).toLowerCase()) || aliases.has(cleanString(state.name).toLowerCase()));
    }
    return matched || states.find((state) => state.isDefault) || states[0] || null;
  }

  // Flow VMR-070
  function injectExternalSpectra(states, spectraSeed, sourceOrigin) {
    const rows = normalizeFPbaseSpectraResponse(spectraSeed);
    const spectraOrigin = cleanString(sourceOrigin || (spectraSeed && spectraSeed.sourceOrigin)).toLowerCase() || 'api';
    rows.forEach((row) => {
      const target = matchStateRecord(states, row);
      if (!target) return;
      if (row.type === 'ex2p' && row.points.length) {
        target.ex2p = row.points;
        target.spectrumSources.ex2p = spectraOrigin;
      }
      if (row.type === 'ex1p' && row.points.length) {
        target.ex1p = row.points;
        target.spectrumSources.ex1p = spectraOrigin;
      }
      if (row.type === 'em' && row.points.length) {
        target.em = row.points;
        target.spectrumSources.em = spectraOrigin;
      }
      target.spectraSource = summarizeSpectrumSources(target.spectrumSources);
    });
  }

  // Flow VMR-071
  function ensureUsableStateSpectra(states) {
    (Array.isArray(states) ? states : []).forEach((state) => {
      if (!Array.isArray(state.ex1p) || !state.ex1p.length) {
        state.ex1p = synthesizeSpectrumFromMaxima('ex1p', state.exMax);
        if (state.ex1p.length) state.spectrumSources.ex1p = 'synthetic';
      }
      if (!Array.isArray(state.em) || !state.em.length) {
        state.em = synthesizeSpectrumFromMaxima('em', state.emMax);
        if (state.em.length) state.spectrumSources.em = 'synthetic';
      }
      state.spectraSource = summarizeSpectrumSources(state.spectrumSources);
    });
  }

  // Flow VMR-072
  function normalizeFluorophoreDetail(detail, summarySeed, spectraSeed) {
    const summary = summarySeed && typeof summarySeed === 'object'
      ? summarySeed
      : (normalizeFPbaseSearchResults([detail])[0] || {});
    const states = ensureStateList(detail || {}, summary);
    if (spectraSeed) injectExternalSpectra(states, spectraSeed, summary && summary.sourceOrigin);
    ensureUsableStateSpectra(states);
    const activeState = states.find((state) => state.isDefault) || states[0];
    const key = summary.key || cleanString(detail && (detail.uuid || detail.slug || detail.id || detail.name)) || 'fluorophore';
    return {
      key,
      canonicalKey: key,
      id: cleanString(detail && detail.id) || summary.id || '',
      slug: cleanString(detail && detail.slug) || summary.slug || '',
      uuid: cleanString(detail && detail.uuid) || summary.uuid || '',
      name: cleanString(detail && detail.name) || summary.name || key,
      activeStateKey: activeState.key,
      activeStateName: activeState.name,
      states,
      spectra: {
        ex1p: activeState.ex1p,
        ex2p: activeState.ex2p,
        em: activeState.em,
      },
      exMax: activeState.exMax ?? summary.exMax ?? null,
      emMax: activeState.emMax ?? summary.emMax ?? null,
      brightness: activeState.brightness ?? summary.brightness ?? null,
      ec: activeState.ec ?? summary.ec ?? null,
      qy: activeState.qy ?? summary.qy ?? null,
      spectraSource: activeState.spectraSource || 'detail',
      raw: {
        summary: summarySeed || {},
        detail: detail || {},
        detailId: cleanString(detail && (detail.id || detail.slug || detail.uuid || detail.name)),
      },
    };
  }

  // Flow VMR-073
  function setFluorophoreState(fluorophore, stateKey) {
    const states = Array.isArray(fluorophore && fluorophore.states) ? fluorophore.states : [];
    const nextState = states.find((state) => state.key === stateKey) || states[0];
    if (!nextState) return fluorophore;
    return {
      ...fluorophore,
      activeStateKey: nextState.key,
      activeStateName: nextState.name,
      spectra: {
        ex1p: nextState.ex1p,
        ex2p: nextState.ex2p,
        em: nextState.em,
      },
      exMax: nextState.exMax ?? fluorophore.exMax ?? null,
      emMax: nextState.emMax ?? fluorophore.emMax ?? null,
      brightness: nextState.brightness ?? fluorophore.brightness ?? null,
      ec: nextState.ec ?? fluorophore.ec ?? null,
      qy: nextState.qy ?? fluorophore.qy ?? null,
      spectraSource: nextState.spectraSource ?? fluorophore.spectraSource ?? 'detail',
    };
  }


  // Flow VMR-074
  function fluorophoreSpectra(fluorophore, options) {

    const preferTwoPhoton = Boolean(options && options.preferTwoPhoton);
    const ex2p = Array.isArray(fluorophore && fluorophore.spectra && fluorophore.spectra.ex2p) ? fluorophore.spectra.ex2p : [];
    const ex1p = Array.isArray(fluorophore && fluorophore.spectra && fluorophore.spectra.ex1p) ? fluorophore.spectra.ex1p : [];
    const em = Array.isArray(fluorophore && fluorophore.spectra && fluorophore.spectra.em) ? fluorophore.spectra.em : [];
    if (preferTwoPhoton && ex2p.length) {
      return { ex: ex2p, em, exMode: '2p', stateName: fluorophore.activeStateName || '' };
    }
    return { ex: ex1p, em, exMode: '1p', stateName: fluorophore.activeStateName || '' };
  }

  // Flow VMR-075
  function wavelengthGrid(metadata) {
    const gridMeta = metadata && metadata.wavelength_grid ? metadata.wavelength_grid : metadata;
    const min = numberOrNull(gridMeta && (gridMeta.min_nm ?? gridMeta.minNm)) ?? 350;
    const max = numberOrNull(gridMeta && (gridMeta.max_nm ?? gridMeta.maxNm)) ?? 900;
    const step = numberOrNull(gridMeta && (gridMeta.step_nm ?? gridMeta.stepNm)) ?? 2;
    const safeStep = Math.max(1, step);
    const wavelengths = [];
    for (let wavelength = min; wavelength <= max + 1e-9; wavelength += safeStep) {
      wavelengths.push(Number(wavelength.toFixed(6)));
    }
    return wavelengths;
  }

  // Flow VMR-076
  function interpolatePoints(points, wavelength) {
    if (!Array.isArray(points) || points.length === 0) return 0;
    const normalized = normalizePoints(points);
    if (!normalized.length) return 0;

    if (wavelength < normalized[0].x || wavelength > normalized[normalized.length - 1].x) {
      return 0;
    }
    if (wavelength === normalized[0].x) return normalized[0].y;
    if (wavelength === normalized[normalized.length - 1].x) return normalized[normalized.length - 1].y;

    for (let index = 0; index < normalized.length - 1; index += 1) {
      const left = normalized[index];
      const right = normalized[index + 1];
      if (wavelength < left.x || wavelength > right.x) continue;
      const range = right.x - left.x;
      if (range <= 0) return left.y;
      const ratio = (wavelength - left.x) / range;
      return left.y + ((right.y - left.y) * ratio);
    }
    return 0;
  }

  // Flow VMR-077
  function normalizeSpectrumForGrid(points, grid) {
    if (!Array.isArray(points) || !points.length) {
      return grid.map(() => 0);
    }
    const normalizedPoints = normalizePoints(points);
    if (!normalizedPoints.length) {
      return grid.map(() => 0);
    }
    const maxValue = Math.max(...normalizedPoints.map((point) => point.y));
    const divisor = maxValue > 1.01 ? maxValue : 1;
    return grid.map((wavelength) => clamp(interpolatePoints(normalizedPoints, wavelength) / divisor, 0, 1));
  }

  // Flow VMR-078
  function addArrays(left, right) {
    return left.map((value, index) => value + (right[index] || 0));
  }

  // Flow VMR-079
  function multiplyArrays(left, right) {
    return left.map((value, index) => value * (right[index] || 0));
  }

  // Flow VMR-080
  function scaleArray(values, factor) {
    return values.map((value) => value * factor);
  }

  // Flow VMR-081
  function integrateSpectrum(values, grid) {
    if (!Array.isArray(values) || !Array.isArray(grid) || values.length !== grid.length || values.length < 2) return 0;
    let area = 0;
    for (let index = 0; index < values.length - 1; index += 1) {
      const width = grid[index + 1] - grid[index];
      area += width * ((values[index] + values[index + 1]) / 2);
    }
    return area;
  }

  // Flow VMR-082
  function safeRatio(numerator, denominator) {
    return denominator > 0 ? numerator / denominator : 0;
  }

  // Flow VMR-083
  function smoothStep(value, edge, width) {
    const safeWidth = Math.max(1, width || 1);
    if (value <= edge - safeWidth) return 0;
    if (value >= edge + safeWidth) return 1;
    return clamp((value - (edge - safeWidth)) / (2 * safeWidth), 0, 1);
  }


  // Flow VMR-084
  function wavelengthToRGB(wavelength) {
    const wl = numberOrNull(wavelength);
    if (wl === null) return [0, 0, 0];
    if (wl < 380) return [90, 0, 150];
    if (wl > 780) return [120, 0, 0];
    let red = 0;
    let green = 0;
    let blue = 0;
    if (wl >= 380 && wl < 440) {
      red = -(wl - 440) / 60;
      blue = 1;
    } else if (wl < 490) {
      green = (wl - 440) / 50;
      blue = 1;
    } else if (wl < 510) {
      green = 1;
      blue = -(wl - 510) / 20;
    } else if (wl < 580) {
      red = (wl - 510) / 70;
      green = 1;
    } else if (wl < 645) {
      red = 1;
      green = -(wl - 645) / 65;
    } else {
      red = 1;
    }
    let factor = 1;
    if (wl < 420) factor = 0.3 + ((0.7 * (wl - 380)) / 40);
    else if (wl > 700) factor = 0.3 + ((0.7 * (780 - wl)) / 80);
    const gamma = 0.8;
    // Flow VMR-085
    const channel = (value) => Math.round(255 * Math.pow(clamp(value * factor, 0, 1), gamma));
    return [channel(red), channel(green), channel(blue)];
  }

  // Flow VMR-086
  function spectrumToCSSColor(spectrumArray, grid) {
    if (!Array.isArray(spectrumArray) || !Array.isArray(grid) || !spectrumArray.length || !grid.length) {
      return 'rgba(0,0,0,0)';
    }
    const count = Math.min(spectrumArray.length, grid.length);
    let total = 0;
    let peak = 0;
    let red = 0;
    let green = 0;
    let blue = 0;
    let visibleBins = 0;
    let visibleActive = 0;
    for (let index = 0; index < count; index += 1) {
      const intensity = Math.max(0, Number(spectrumArray[index] || 0));
      if (intensity <= 0) continue;
      const wavelength = grid[index];
      const [r, g, b] = wavelengthToRGB(wavelength);
      red += r * intensity;
      green += g * intensity;
      blue += b * intensity;
      total += intensity;
      peak = Math.max(peak, intensity);
      if (wavelength >= 390 && wavelength <= 700) visibleBins += 1;
    }
    if (total <= 1e-9) return 'rgba(0,0,0,0)';
    const threshold = peak * 0.18;
    for (let index = 0; index < count; index += 1) {
      const wavelength = grid[index];
      if (wavelength < 390 || wavelength > 700) continue;
      const intensity = Math.max(0, Number(spectrumArray[index] || 0));
      if (intensity >= threshold) visibleActive += 1;
    }
    const coverage = visibleBins ? (visibleActive / visibleBins) : 0;
    let outRed = red / total;
    let outGreen = green / total;
    let outBlue = blue / total;
    if (coverage >= 0.35) {
      const whiten = clamp((coverage - 0.35) / 0.45, 0, 1) * 0.88;
      outRed = ((1 - whiten) * outRed) + (whiten * 248);
      outGreen = ((1 - whiten) * outGreen) + (whiten * 248);
      outBlue = ((1 - whiten) * outBlue) + (whiten * 248);
    }
    return `rgb(${Math.round(outRed)}, ${Math.round(outGreen)}, ${Math.round(outBlue)})`;
  }

  // Flow VMR-087
  function bandMask(grid, start, end, edgeWidth) {
    const low = Math.min(start, end);
    const high = Math.max(start, end);
    const shoulder = Math.max(0.5, numberOrNull(edgeWidth) ?? 2);
    return grid.map((wavelength) => {
      if (wavelength < low || wavelength > high) return 0;
      if (wavelength <= low + shoulder) return clamp((wavelength - low) / shoulder, 0, 1);
      if (wavelength >= high - shoulder) return clamp((high - wavelength) / shoulder, 0, 1);
      return 1;
    });
  }

  // Flow VMR-088
  function gaussianSpectrum(grid, center, fwhm) {
    const sigma = Math.max((fwhm || 2) / 2.355, 0.5);
    return grid.map((wavelength) => Math.exp(-0.5 * ((wavelength - center) / sigma) ** 2));
  }

  // Flow VMR-089
  function sumMasks(masks, grid) {
    if (!masks.length) return grid.map(() => 1);
    return masks.reduce((accumulator, mask, index) => (index === 0 ? mask : accumulator.map((value, i) => clamp(value + mask[i], 0, 1))), grid.map(() => 0));
  }

  // Flow VMR-090
  function normalizedBandMasks(grid, bands) {
    const rows = Array.isArray(bands) ? bands : [];
    return rows
      .map((band) => {
        const center = numberOrNull(band && band.center_nm);
        const width = numberOrNull(band && band.width_nm);
        if (center === null || width === null || width <= 0) return null;
        return bandMask(grid, center - (width / 2), center + (width / 2), 2);
      })
      .filter(Boolean);
  }

  // Flow VMR-091
  function dichroicTransmitMask(grid, component) {
    const cutOn = numberOrNull(component && component.cut_on_nm);
    if (cutOn !== null) return grid.map((wavelength) => smoothStep(wavelength, cutOn, 2));

    const transmissionMasks = normalizedBandMasks(grid, component && component.transmission_bands);
    if (transmissionMasks.length) return sumMasks(transmissionMasks, grid);

    const reflectionMasks = normalizedBandMasks(grid, component && component.reflection_bands);
    if (reflectionMasks.length) {
      const reflected = sumMasks(reflectionMasks, grid);
      return reflected.map((value) => 1 - clamp(value, 0, 1));
    }

    throw new Error('[VM] dichroicTransmitMask: parser op missing required dichroic spectral data (transmission_bands, reflection_bands, or cut_on_nm)');
  }

  /**
   * Execute a single parser-provided spectral operation.
   *
   * The parser is the sole authority for deciding which spectral operation
   * applies to any optical component.  This function is a pure mechanical
   * executor that maps an op specification to a wavelength mask.
   */
  // Flow VMR-092
  function executeSingleSpectralOp(op, grid) {
    if (!op || typeof op !== 'object') return grid.map(() => 1);
    const kind = cleanString(op.op).toLowerCase();
    if (!kind || kind === 'passthrough') return grid.map(() => 1);
    if (kind === 'block') return grid.map(() => 0);
    if (kind === 'bandpass') {
      const center = numberOrNull(op.center_nm);
      const width = numberOrNull(op.width_nm);
      if (center === null || width === null) {
        throw new Error('[VM] executeSingleSpectralOp: bandpass op missing center_nm/width_nm');
      }
      return bandMask(grid, center - (width / 2), center + (width / 2), 2);
    }
    if (kind === 'multiband_bandpass') {
      const bands = normalizedBandMasks(grid, op.bands);
      if (!bands.length) {
        throw new Error('[VM] executeSingleSpectralOp: multiband_bandpass op has no valid bands');
      }
      const longpassCutOn = numberOrNull(op.cut_on_nm);
      if (longpassCutOn !== null) bands.push(grid.map((wavelength) => smoothStep(wavelength, longpassCutOn, 2)));
      return sumMasks(bands, grid);
    }
    if (kind === 'longpass') {
      const cutOn = numberOrNull(op.cut_on_nm);
      if (cutOn === null) {
        throw new Error('[VM] executeSingleSpectralOp: longpass op missing cut_on_nm');
      }
      return grid.map((wavelength) => smoothStep(wavelength, cutOn, 2));
    }
    if (kind === 'shortpass') {
      const cutOff = numberOrNull(op.cut_off_nm);
      if (cutOff === null) {
        throw new Error('[VM] executeSingleSpectralOp: shortpass op missing cut_off_nm');
      }
      return grid.map((wavelength) => 1 - smoothStep(wavelength, cutOff, 2));
    }
    if (kind === 'notch') {
      const center = numberOrNull(op.center_nm);
      const width = numberOrNull(op.width_nm);
      if (center === null || width === null) {
        throw new Error('[VM] executeSingleSpectralOp: notch op missing center_nm/width_nm');
      }
      const blocked = bandMask(grid, center - (width / 2), center + (width / 2), 2);
      return blocked.map((value) => 1 - value);
    }
    if (kind === 'tunable_bandpass') {
      const start = numberOrNull(op.start_nm);
      const end = numberOrNull(op.end_nm);
      if (start === null || end === null) {
        throw new Error('[VM] executeSingleSpectralOp: tunable_bandpass op missing start_nm/end_nm');
      }
      return bandMask(grid, start, end, 2);
    }
    if (kind === 'dichroic_reflect' || kind === 'dichroic_transmit') {
      const transmit = dichroicTransmitMask(grid, op);
      return kind === 'dichroic_reflect' ? transmit.map((value) => 1 - value) : transmit;
    }
    throw new Error('[VM] executeSingleSpectralOp: unknown op "' + kind + '"');
  }

  /**
   * Execute an ordered array of parser-provided spectral operations.
   *
   * Each op is applied multiplicatively in order.  The parser decides
   * the exact sequence; the runtime just executes it.
   */
  // Flow VMR-093
  function executeSpectralOps(ops, grid) {
    if (!Array.isArray(ops) || !ops.length) return grid.map(() => 1);
    let mask = grid.map(() => 1);
    for (let i = 0; i < ops.length; i++) {
      const opMask = executeSingleSpectralOp(ops[i], grid);
      mask = mask.map((value, idx) => value * opMask[idx]);
    }
    return mask;
  }

  // Flow VMR-094
  function componentMask(component, grid, context) {
    if (!(component && component.spectral_ops && typeof component.spectral_ops === 'object')) {
      throw new Error('[VM] componentMask: component "' + cleanString(component && (component.id || component.display_label || component.label)) + '" is missing parser spectral_ops.');
    }
    if (Array.isArray(component.spectral_ops.illumination)) {
      component.spectral_ops.illumination.forEach((op) => {
        if (op && op.unsupported_reason && cleanString(component && (component.component_type || component.type)).toLowerCase() === 'analyzer') {
          console.warn('[VM] componentMask: analyzer "' + cleanString(component.name || component.label) + '" treated as spectrally transparent — polarization effects are not modeled. Results may not reflect polarization-dependent behavior.');
        }
      });
    }
    if (Array.isArray(component.spectral_ops.detection)) {
      component.spectral_ops.detection.forEach((op) => {
        if (op && op.unsupported_reason && cleanString(component && (component.component_type || component.type)).toLowerCase() === 'analyzer') {
          console.warn('[VM] componentMask: analyzer "' + cleanString(component.name || component.label) + '" treated as spectrally transparent — polarization effects are not modeled. Results may not reflect polarization-dependent behavior.');
        }
      });
    }
    const mode = cleanString(context && context.mode).toLowerCase();
    const phase = (mode === 'excitation' || mode === 'illumination') ? 'illumination' : 'detection';
    const branchMode = cleanString((context && context.branchMode) || (component && component.branch_mode)).toLowerCase();
    if (branchMode === 'reflected' && Array.isArray(component.spectral_ops.illumination)) {
      return executeSpectralOps(component.spectral_ops.illumination, grid);
    }
    if (branchMode === 'transmitted' && Array.isArray(component.spectral_ops.detection)) {
      return executeSpectralOps(component.spectral_ops.detection, grid);
    }
    const ops = component.spectral_ops[phase];
    if (!Array.isArray(ops) || !ops.length) {
      throw new Error('[VM] componentMask: component "' + cleanString(component && (component.id || component.display_label || component.label)) + '" has no spectral_ops for phase "' + phase + '".');
    }
    return executeSpectralOps(ops, grid);
  }

  // Flow VMR-095
  function sourceCenters(source) {
    const chosen = numberOrNull(source && source.selected_wavelength_nm);
    if (chosen !== null) return [chosen];

    const explicitCenter = numberOrNull(source && source.wavelength_nm);
    if (explicitCenter !== null) return [explicitCenter];

    const values = [];
    // Flow VMR-096
    const pushCandidate = (value) => {
      const numeric = numberOrNull(value);
      if (numeric !== null && numeric >= 300 && numeric <= 2000) {
        values.push(Number(numeric));
      }
    };

    [source && source.wavelengths_nm, source && source.lines_nm, source && source.lines].forEach((candidate) => {
      if (Array.isArray(candidate)) candidate.forEach(pushCandidate);
    });

    // Only parse the wavelength_nm field itself when it is a multi-value
    // string (e.g. "405; 488; 561").  display_label, name, model,
    // product_code, and notes are never parsed for wavelengths — the parser
    // is the single source of truth for source identity.
    const rawWavelength = source && source.wavelength_nm;
    if (typeof rawWavelength === 'string') {
      rawWavelength.split(/[;,]/).map((item) => item.trim()).filter(Boolean).forEach((token) => {
        const nmLead = token.match(/(\d+(?:\.\d+)?)\s*nm/i);
        if (nmLead) { pushCandidate(nmLead[1]); return; }
        const slashLead = token.match(/(\d+(?:\.\d+)?)\s*\//);
        if (slashLead) { pushCandidate(slashLead[1]); return; }
        const bare = token.match(/^(\d+(?:\.\d+)?)(?:\b|$)/);
        if (bare) pushCandidate(bare[1]);
      });
    }

    return Array.from(new Set(values));
  }

  // Flow VMR-097
  function broadbandSpectrum(grid, source) {
    const minNm = firstDefinedNumber(source && source.broadband_min_nm, source && source.min_nm, 380) ?? 380;
    const maxNm = firstDefinedNumber(source && source.broadband_max_nm, source && source.max_nm, 760) ?? 760;
    const kind = cleanString(source && source.kind).toLowerCase();
    const mode = cleanString(source && source.spectral_mode).toLowerCase();
    const envelope = bandMask(grid, minNm, maxNm, 18);
    const warmBias = kind === 'halogen_lamp' ? 0.16 : 0.08;
    const amplitude = mode === 'broadband' ? ((kind === 'white_light_laser' || kind === 'supercontinuum') ? 0.22 : 0.12) : 0.1;
    return envelope.map((value, index) => {
      const wavelength = grid[index];
      const redTilt = clamp(1 + (((wavelength - 550) / 240) * warmBias), 0.65, 1.25);
      return clamp(value * amplitude * redTilt, 0, 1);
    });
  }

  // Flow VMR-098
  function sourceSpectrum(source, grid) {
    const centers = sourceCenters(source);
    const center = centers.length ? centers[0] : null;
    const width = numberOrNull(source && source.width_nm);
    const tunableMin = numberOrNull(source && source.tunable_min_nm);
    const tunableMax = numberOrNull(source && source.tunable_max_nm);
    const mode = cleanString(source && source.spectral_mode).toLowerCase();
    const kind = cleanString(source && source.kind).toLowerCase();

    const broadbandMin = numberOrNull(source && source.broadband_min_nm);
    const broadbandMax = numberOrNull(source && source.broadband_max_nm);
    if (mode === 'broadband' || kind === 'halogen_lamp' || kind === 'arc_lamp' || kind === 'metal_halide'
      || (broadbandMin !== null && broadbandMax !== null)) {
      return broadbandSpectrum(grid, source);
    }
    if (centers.length > 1 && (mode === 'line' || mode === 'tunable_line' || !mode)) {
      return centers.reduce((sum, item) => addArrays(sum, gaussianSpectrum(grid, item, width || 2)), grid.map(() => 0));
    }
    if ((mode === 'line' || mode === 'tunable_line') && center !== null) {
      return gaussianSpectrum(grid, center, width || 2);
    }
    if ((mode === 'band' || mode === 'tunable_band') && center !== null) {
      const safeWidth = width || 30;
      return bandMask(grid, center - (safeWidth / 2), center + (safeWidth / 2), 3);
    }
    if (tunableMin !== null && tunableMax !== null) {
      if (center !== null) {
        if (mode === 'tunable_band') {
          return bandMask(grid, center - ((width || 30) / 2), center + ((width || 30) / 2), 3);
        }
        return gaussianSpectrum(grid, center, width || 2);
      }
      // Untuned tunable source: display broadband bounded by the authored tunable range so
      // the user can see the full accessible excitation range, not a midpoint artefact.
      if (mode === 'tunable_band') {
        return bandMask(grid, tunableMin, tunableMax, 3);
      }
      return broadbandSpectrum(grid, { ...source, min_nm: tunableMin, max_nm: tunableMax });
    }
    if (center !== null) {
      return width && width > 2
        ? bandMask(grid, center - (width / 2), center + (width / 2), 3)
        : gaussianSpectrum(grid, center, 2);
    }
    // No spectral data recorded: simulate broadband light so the instrument stays
    // usable, as the ledger-gap report (source_spectrum) tells staff.
    return broadbandSpectrum(grid, source);
  }

  // Flow VMR-099
  function sourceWeight(source) {
    const explicit = numberOrNull(source && source.user_weight);
    if (explicit !== null) return Math.max(0, explicit);

    const intrinsic = numberOrNull(source && source.power_weight);
    if (intrinsic !== null) return Math.max(0, intrinsic);

    return 1;
  }

  // Flow VMR-100
  function fluorophoreBrightnessFactor(fluorophore) {
    const referenceBrightness = 55000 * 0.6;
    const explicitEc = numberOrNull(fluorophore && fluorophore.ec);
    const explicitQy = numberOrNull(fluorophore && fluorophore.qy);
    const explicitBrightness = numberOrNull(fluorophore && fluorophore.brightness);
    if (explicitEc !== null || explicitQy !== null) {
      const ec = explicitEc !== null ? explicitEc : 50000;
      const qy = explicitQy !== null ? explicitQy : 0.5;
      return clamp((ec * qy) / referenceBrightness, 0.05, 4);
    }
    if (explicitBrightness !== null) {
      return clamp(explicitBrightness / referenceBrightness, 0.05, 4);
    }
    return 1;
  }

  // Flow VMR-101
  function sourceExcitationContribution(sourceSpectrumAtSample, excitationCurve, grid) {
    const overlapPower = integrateSpectrum(multiplyArrays(sourceSpectrumAtSample, excitationCurve), grid);
    const BASELINE_LASER_AREA = 2.12;
    const strength = overlapPower / BASELINE_LASER_AREA;
    return clamp(strength, 0, 1.5);
  }

  // Flow VMR-102
  function dominantWavelength(spectrum, grid) {
    let max = -Infinity;
    let wavelength = null;
    spectrum.forEach((value, index) => {
      if (value > max) {
        max = value;
        wavelength = grid[index];
      }
    });
    return wavelength;
  }


  // Flow VMR-103
  function detectorResponse(detector, grid) {
    const kind = cleanString(detector && detector.kind).toLowerCase();
    const className = detectorClass(kind || (detector && detector.endpoint_type));
    let center = 550;
    let width = 260;
    let floor = 0.1;
    let peak = normalizePercent(detector && detector.qe_peak_pct, null);

    if (className === 'eyepiece') {
      const bounds = detectorCollectionBounds(detector);
      const eyeMin = bounds.min !== null ? bounds.min : 390;
      const eyeMax = bounds.max !== null ? bounds.max : 700;
      const visibleMask = bandMask(grid, eyeMin, eyeMax, 12);
      return visibleMask.map((value) => clamp((0.15 + (0.85 * value)) * 0.95, 0, 1));
    }
    if (className === 'camera_port') {
      return grid.map((wavelength) => (wavelength >= 350 && wavelength <= 900 ? 1 : 0));
    }
    if (className === 'camera') {
      center = 560;
      width = 280;
      floor = 0.18;
      if (peak === null) peak = kind === 'emccd' ? 0.9 : 0.75;
    } else if (className === 'hybrid') {
      center = 560;
      width = 240;
      floor = 0.12;
      if (peak === null) peak = 0.65;
    } else if (className === 'apd') {
      center = 650;
      width = 170;
      floor = 0.05;
      if (peak === null) peak = 0.55;
    } else if (className === 'point') {
      center = kind === 'gaasp_pmt' ? 540 : 520;
      width = kind === 'gaasp_pmt' ? 230 : 250;
      floor = 0.08;
      if (peak === null) peak = kind === 'gaasp_pmt' ? 0.5 : 0.35;
    } else if (peak === null) {
      peak = 0.5;
    }

    const gaussian = gaussianSpectrum(grid, center, width);
    return gaussian.map((value) => clamp((floor + ((1 - floor) * value)) * peak, 0, 1.25));
  }

  // Flow VMR-104
  function detectorCollectionBounds(detector) {
    const className = detector && detector.detector_class ? detector.detector_class : detectorClass(detector && (detector.kind || detector.endpoint_type));
    const explicitMin = firstDefinedNumber(
      detector && detector.collection_min_nm,
    );
    const explicitMax = firstDefinedNumber(
      detector && detector.collection_max_nm,
    );
    if (explicitMin !== null && explicitMax !== null) {
      const low = Math.min(explicitMin, explicitMax);
      const high = Math.max(explicitMin, explicitMax);
      return { min: low, max: high };
    }
    if (className === 'eyepiece') return { min: 390, max: 700 };
    if (className === 'camera' || className === 'camera_port') return { min: null, max: null };
    const center = firstDefinedNumber(
      detector && detector.collection_center_nm,
      detector && detector.wavelength_nm,
    );
    const width = firstDefinedNumber(
      detector && detector.collection_width_nm,
      detector && detector.width_nm,
    );
    if (center === null || width === null) return { min: null, max: null };
    const halfWidth = Math.max(2, width / 2);
    return { min: center - halfWidth, max: center + halfWidth };
  }

// Flow VMR-105
function detectorCollectionMask(detector, grid) {
    const className = detector && detector.detector_class ? detector.detector_class : detectorClass(detector && (detector.kind || detector.endpoint_type));
    if (className === 'camera' || className === 'camera_port') return grid.map(() => 1);
    if (detector && detector.collection_enabled === false) return grid.map(() => 1);

    const bounds = detectorCollectionBounds(detector);
    if (bounds.min === null || bounds.max === null) return grid.map(() => 1);

    if (className === 'eyepiece') {
      return bandMask(grid, bounds.min, bounds.max, 12);
    }

    // Detector collection windows are detector metadata, not parser-authored
    // optical components. Model them directly as a detector-side band mask
    // instead of fabricating synthetic spectral_ops.
    // Edge steepness 8 (narrower than eyepiece 12) models typical detector QE roll-off.
    return bandMask(grid, bounds.min, bounds.max, 8);
  }

  // Flow VMR-106
  function leakageWarningLevel(leakageThroughput) {
    if (leakageThroughput >= 0.1) return 'high';
    if (leakageThroughput >= 0.03) return 'moderate';
    if (leakageThroughput >= 0.005) return 'low';
    return 'none';
  }

  // Flow VMR-107
  function leakagePenalty(leakageThroughput) {
    const level = leakageWarningLevel(leakageThroughput);
    if (level === 'high') return 0.2;
    if (level === 'moderate') return 0.45;
    if (level === 'low') return 0.7;
    return 1;
  }

  // Flow VMR-108
  function detectorGatingFactor(detector) {
    if (!detector || detector.supports_time_gating !== true) return 1;
    const delay = numberOrNull(detector.default_gating_delay_ns) ?? 0;
    const width = numberOrNull(detector.default_gate_width_ns) ?? 0;
    if (delay <= 0 && width <= 0) return 1;
    // First-order engineering approximation: narrower gates reduce recorded intensity
    // but are never modeled as complete loss because gating is often used to improve
    // contrast rather than simply block signal.
    return clamp((width + 1) / (width + delay + 1), 0.25, 1);
  }

  // Flow VMR-109
  function applyMask(spectrum, mask) {
    return spectrum.map((value, index) => value * (mask[index] || 0));
  }

  // Flow VMR-110
  function applyComponentSeries(inputSpectrum, components, grid, contextFactory) {
    return (Array.isArray(components) ? components : []).reduce((spectrum, component, index) => {
      if (!component || typeof component !== 'object') return spectrum;

      const stageRole = cleanString(component && (component._maskStage || component.stage_role)).toLowerCase();
      const componentType = cleanString(component && (component.component_type || component.type)).toLowerCase();

      // Splitter route controls are never spectral mask components.
      if (stageRole === 'splitter' || componentType === 'splitter') {
        return spectrum;
      }

      const context = typeof contextFactory === 'function' ? contextFactory(component, index) : contextFactory;
      return applyMask(spectrum, componentMask(component, grid, context || {}));
    }, inputSpectrum.slice());
  }

  // Flow VMR-111
  function branchTargetIds(branch) {
    return normalizeTargetIds(branch && branch.target_ids);
  }

  // Flow VMR-112
  function selectedBranchIdsForSplitter(splitter, branchDefs) {
    const selected = new Set(normalizeTargetIds(splitter && (splitter.selected_branch_ids || splitter.selectedBranchIds || splitter.active_branch_ids || splitter.activeBranchIds)));
    if (!selected.size && splitter && splitter.branch_selection_required && Array.isArray(branchDefs) && branchDefs.length) {
      throw new Error('[VM] selectedBranchIdsForSplitter: splitter "' + cleanString(splitter && (splitter.id || splitter.label || splitter.name)) + '" requires explicit selected_branch_ids.');
    }
    return selected;
  }

  // Flow VMR-113
  function applyBranchSequenceSpectrum(inputSpectrum, branchDef, normalizedInstrument, grid) {
    const sequenceComponents = (Array.isArray(branchDef && branchDef.sequence) ? branchDef.sequence : []).map((step) => {
      if (!(step && typeof step === 'object')) return null;
      if (step.spectral_ops && typeof step.spectral_ops === 'object') {
        const label = cleanString(step.position_label || step.display_label || step.component_id) || 'Branch optical component';
        const detectionOps = Array.isArray(step.spectral_ops.detection) ? step.spectral_ops.detection : [];
        const firstBandpass = detectionOps.find((op) => op && op.op === 'bandpass');
        return {
          id: cleanString(step.component_id) || undefined,
          component_type: cleanString(step.component_type || step.type) || 'optical_component',
          type: cleanString(step.component_type || step.type) || 'optical_component',
          label,
          display_label: label,
          position_id: cleanString(step.position_id) || undefined,
          position_key: cleanString(step.position_key) || undefined,
          center_nm: numberOrNull(firstBandpass && firstBandpass.center_nm),
          width_nm: numberOrNull(firstBandpass && firstBandpass.width_nm),
          spectral_ops: {
            illumination: Array.isArray(step.spectral_ops.illumination) ? step.spectral_ops.illumination.map((op) => ({ ...op })) : [],
            detection: detectionOps.map((op) => ({ ...op })),
          },
          _unsupported_spectral_model: Boolean(step.unsupported_reason),
        };
      }
      return null;
    }).filter(Boolean);
    return applyComponentSeries(inputSpectrum, sequenceComponents, grid, { mode: 'emission' });
  }

  // The splitter's own dichroic: its first position, or the dichroic itself;
  // null when none is recorded (an empty placeholder has no positions).
  // Flow VMR-156
  function recordedSplitterDichroic(splitter) {
    const dichroic = splitter && splitter.dichroic && typeof splitter.dichroic === 'object' ? splitter.dichroic : null;
    if (!dichroic) return null;
    return dichroic.positions ? (dichroic.positions[1] || dichroic.positions['1'] || null) : dichroic;
  }

  // Flow VMR-114
  function propagateSplitters(inputSpectrum, splitters, normalizedInstrument, grid) {
    let branches = [{ id: 'main', label: 'Main Path', spectrum: inputSpectrum.slice(), targetIds: [] }];
    (Array.isArray(splitters) ? splitters : []).forEach((splitter, splitterIndex) => {
      const nextBranches = [];
      const splitterDichroic = recordedSplitterDichroic(splitter);
      const branchDefs = Array.isArray(splitter && splitter.branches) && splitter.branches.length
        ? splitter.branches
        : [];
      if (!branchDefs.length) {
        throw new Error('[VM] propagateSplitters: splitter "' + cleanString(splitter && (splitter.id || splitter.label || splitter.name)) + '" has no branches.');
      }
      const explicitlySelectedBranchIds = selectedBranchIdsForSplitter(splitter, branchDefs);
      const requiresSelection = Boolean(splitter && splitter.branch_selection_required) && branchDefs.length > 1;

      branches.forEach((branch) => {
        branchDefs.forEach((branchDef, branchIndex) => {
          const normalizedBranchId = normalizeIdentifier(branchDef && (branchDef.branch_id || branchDef.id)) || `splitter_${splitterIndex}_branch_${branchIndex + 1}`;
          if ((requiresSelection || explicitlySelectedBranchIds.size) && !explicitlySelectedBranchIds.has(normalizedBranchId)) return;
          const mode = cleanString(branchDef && branchDef.mode).toLowerCase() || (branchIndex === 0 ? 'transmitted' : 'reflected');
          const baseSpectrum = splitterDichroic
            ? applyMask(branch.spectrum, componentMask(splitterDichroic, grid, { mode: 'emission', branchMode: mode }))
            : branch.spectrum.slice();
          const afterBranchComponent = applyMask(baseSpectrum, componentMask((branchDef && branchDef.component) || {}, grid, { mode: 'emission', branchMode: mode }));
          const branchSpectrum = applyBranchSequenceSpectrum(afterBranchComponent, branchDef, normalizedInstrument, grid);
          const localTargets = branchTargetIds(branchDef);
          const inheritedTargets = Array.isArray(branch.targetIds) ? branch.targetIds : [];
          const mergedTargets = inheritedTargets.length && localTargets.length
            ? inheritedTargets.filter((id) => localTargets.includes(id))
            : (inheritedTargets.length ? inheritedTargets.slice() : localTargets.slice());
          // Two explicit, incompatible target constraints mean no reachable
          // detector, not an unrestricted branch.
          if (inheritedTargets.length && localTargets.length && !mergedTargets.length) return;
          nextBranches.push({
            id: `${branch.id}/${cleanString(branchDef && branchDef.id) || `branch_${branchIndex + 1}`}`,
            label: `${branch.label} -> ${cleanString(branchDef && (branchDef.label || branchDef.name)) || `Branch ${branchIndex + 1}`}`,
            spectrum: branchSpectrum,
            targetIds: mergedTargets,
            splitterId: splitter && splitter.id ? splitter.id : `splitter_${splitterIndex}`,
            branchId: normalizedBranchId,
          });
        });
      });
      branches = nextBranches;
    });
    return branches;
  }

  // Flow VMR-115
  function evaluateStedPair(fluorophore, excitationSources, depletionSources, grid) {
    if (!Array.isArray(depletionSources) || depletionSources.length === 0) {
      return {
        applied: false,
        label: 'off',
        score: 0,
        suppressionFactor: 1,
        sourceLabel: 'No depletion source',
      };
    }
    const spectra = fluorophoreSpectra(fluorophore, { preferTwoPhoton: false });
    const excitationCurve = normalizeSpectrumForGrid(spectra.ex, grid);
    const emissionCurve = normalizeSpectrumForGrid(spectra.em, grid);
    const selectedExcitationWavelengths = (Array.isArray(excitationSources) ? excitationSources : [])
      .map((source) => numberOrNull(source && (source.selected_wavelength_nm ?? source.wavelength_nm)))
      .filter((wavelength) => wavelength !== null);

    let best = null;
    depletionSources.forEach((source) => {
      const depSpectrum = sourceSpectrum(source, grid);
      const depArea = integrateSpectrum(depSpectrum, grid);
      const emissionOverlap = safeRatio(integrateSpectrum(multiplyArrays(depSpectrum, emissionCurve), grid), depArea);
      const excitationOverlap = safeRatio(integrateSpectrum(multiplyArrays(depSpectrum, excitationCurve), grid), depArea);
      const depCenter = dominantWavelength(depSpectrum, grid);
      const redShift = fluorophore.emMax != null && depCenter != null ? clamp((depCenter - fluorophore.emMax) / 220, 0, 1) : 0;
      const targets = Array.isArray(source && source.depletion_targets_nm) ? source.depletion_targets_nm.map((item) => numberOrNull(item)).filter((item) => item !== null) : [];
      const targetMatch = targets.length
        ? (selectedExcitationWavelengths.some((wavelength) => targets.some((target) => Math.abs(target - wavelength) <= 25)) ? 1 : 0)
        : 0.45;
      const timingMode = cleanString(source && source.timing_mode).toLowerCase();
      const timingBonus = timingMode === 'pulsed' ? 1 : timingMode === 'cw' ? 0.75 : 0.6;
      // First-order engineering heuristic: a good depletion line should overlap emission,
      // be red-shifted from the fluorophore emission peak, and avoid strongly driving
      // the fluorophore excitation spectrum.
      const score = clamp((0.48 * emissionOverlap) + (0.2 * redShift) + (0.2 * targetMatch) + (0.12 * timingBonus) - (0.45 * excitationOverlap), 0, 1);
      const suppressionFactor = clamp(1 - (0.8 * score), 0.2, 1);
      const label = score >= 0.65 ? 'good' : score >= 0.4 ? 'usable' : 'poor';
      const candidate = {
        applied: true,
        label,
        score,
        suppressionFactor,
        sourceLabel: source.display_label || source.name || 'Depletion source',
        emissionOverlap,
        excitationPenalty: excitationOverlap,
      };
      if (!best || candidate.score > best.score) {
        best = candidate;
      }
    });
    return best || {
      applied: false,
      label: 'off',
      score: 0,
      suppressionFactor: 1,
      sourceLabel: 'No depletion source',
    };
  }

  // Flow VMR-116
  function pickPositionValue(mechanism, slot) {
    const positions = mechanism && mechanism.positions ? mechanism.positions : {};
    return positions[String(slot)] || positions[slot] || null;
  }

  // Flow VMR-117
  function mechanismOptionsForRoute(mechanism, route) {
    if (!mechanism || typeof mechanism !== 'object') return [];
    const options = Array.isArray(mechanism.options) && mechanism.options.length
      ? mechanism.options
      : Object.values(mechanism.positions || {}).map((entry) => ({
          slot: entry.slot,
          display_label: entry.display_label || entry.label || `Slot ${entry.slot}`,
          value: entry,
        }));
    return options.filter((option) => routeMatches((option.value && option.value.__routes) || mechanism.__routes, route));
  }

  // Flow VMR-118
  function routeMechanismsForOptimization(rows, route) {
    return (Array.isArray(rows) ? rows : []).filter((mechanism) => routeMatches(mechanism.__routes, route));
  }

  // Flow VMR-119
  function positionValuesForRoute(mechanism, route) {
    return Object.values((mechanism && mechanism.positions) || {}).filter((entry) =>
      routeMatches((entry && entry.__routes) || (mechanism && mechanism.__routes), route)
    );
  }

  // Bands around a dye's peaks over which optics are ranked (nm from the peak).
  const EXCITATION_BAND = [-30, 10];
  const EMISSION_BAND = [-10, 40];

  // Flow VMR-120
  // The default window (±1 nm) always holds a point of the 2 nm grid.
  // Flow VMR-157
  function pointMaskScore(component, wavelengths, mode, window = [-1, 1]) {
    if (!component || !Array.isArray(wavelengths) || !wavelengths.length) return 0;
    const min = Math.floor(Math.min(...wavelengths) + window[0] - 20);
    const max = Math.ceil(Math.max(...wavelengths) + window[1] + 20);
    const grid = wavelengthGrid({ min_nm: min, max_nm: max, step_nm: 2 });
    const mask = componentMask(component, grid, { mode });
    // A dye is excited and collected over a band, not only at its peak (a Cy5 cube
    // collects 672-712 nm, past Cy5's 666 nm peak), so average over the window.
    // Flow VMR-121
    const sampleAt = (target) => {
      const idx = grid.map((wavelength, index) => index).filter((index) => grid[index] >= target + window[0] && grid[index] <= target + window[1]);
      return idx.reduce((sum, index) => sum + mask[index], 0) / idx.length;
    };
    return wavelengths.reduce((sum, target) => sum + sampleAt(target), 0) / wavelengths.length;
  }


  const BROADBAND_SEARCH_GRID = Array.from({ length: 401 }, (_, index) => 300 + (index * 2));

  // Flow VMR-122
  function nearestSourceDistance(source, target) {
    const targetNm = numberOrNull(target);
    if (targetNm === null) return Infinity;
    const centers = sourceCenters(source);
    if (centers.length) return Math.min(...centers.map((center) => Math.abs(center - targetNm)));
    const min = numberOrNull(source && source.tunable_min_nm);
    const max = numberOrNull(source && source.tunable_max_nm);
    if (min !== null && max !== null) {
      if (targetNm >= min && targetNm <= max) return 0;
      return Math.min(Math.abs(targetNm - min), Math.abs(targetNm - max));
    }
    // A lamp or white LED has no single wavelength: it covers the range its
    // simulated spectrum lights, so it is as near to a dye as that range is.
    const spectrum = sourceSpectrum(source, BROADBAND_SEARCH_GRID);
    const peak = Math.max(...spectrum);
    const lit = BROADBAND_SEARCH_GRID.filter((nm, index) => peak > 0 && spectrum[index] >= peak * 0.05);
    if (!lit.length) return Infinity;
    if (targetNm >= lit[0] && targetNm <= lit[lit.length - 1]) return 0;
    return Math.min(Math.abs(targetNm - lit[0]), Math.abs(targetNm - lit[lit.length - 1]));
  }

  // Flow VMR-123
  function tunedSourceForTarget(source, target) {
    const clone = { ...(source || {}) };
    const targetNm = numberOrNull(target);
    const min = numberOrNull(source && source.tunable_min_nm);
    const max = numberOrNull(source && source.tunable_max_nm);
    if (targetNm !== null && min !== null && max !== null) {
      clone.selected_wavelength_nm = clamp(targetNm, Math.min(min, max), Math.max(min, max));
    } else if (targetNm !== null && numberOrNull(source && source.wavelength_nm) === null && sourceCenters(source).length) {
      const centers = sourceCenters(source);
      clone.selected_wavelength_nm = centers.reduce((best, center) => Math.abs(center - targetNm) < Math.abs(best - targetNm) ? center : best, centers[0]);
    }
    return clone;
  }

  // Flow VMR-124
  function uniqueByKey(entries, keyFn) {
    const seen = new Set();
    return (Array.isArray(entries) ? entries : []).filter((entry) => {
      const key = keyFn(entry);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  // Flow VMR-125
  function sourceCandidateSetsForRoute(normalizedInstrument, fluorophores, route) {
    const candidates = [];
    const mechanisms = routeMechanismsForOptimization(normalizedInstrument.lightSources, route);
    const targets = (Array.isArray(fluorophores) ? fluorophores : []).map((fluor) => numberOrNull(fluor && fluor.exMax)).filter((value) => value !== null);
    mechanisms.forEach((mechanism) => {
      positionValuesForRoute(mechanism, route).forEach((source) => {
        const role = cleanString(source && source.role).toLowerCase();
        if (role === 'depletion' || role === 'transmitted_illumination' || role === 'alignment') return;
        targets.forEach((target) => {
          const distance = nearestSourceDistance(source, target);
          if (!Number.isFinite(distance)) return;
          candidates.push({
            mechanismId: mechanism.id,
            slot: source.slot,
            score: Math.max(0, 160 - distance),
            source: tunedSourceForTarget(source, target),
          });
        });
      });
    });
    const narrowed = uniqueByKey(candidates.sort((a, b) => b.score - a.score).slice(0, 10), (entry) => `${entry.mechanismId}::${entry.slot}`);
    const sourceRefs = narrowed.slice(0, Math.min(4, Math.max(1, targets.length || 1)));
    const sets = [];
    const total = 2 ** sourceRefs.length;
    for (let mask = 1; mask < total; mask += 1) {
      const chosen = sourceRefs.filter((_, index) => mask & (1 << index));
      const coversAll = targets.every((target) => chosen.some((entry) => nearestSourceDistance(entry.source, target) <= 35));
      if (!coversAll) continue;
      sets.push(chosen);
    }
    if (!sets.length && sourceRefs.length) sets.push(sourceRefs);
    return sets.slice(0, 16);
  }

  // Flow VMR-126
  function topMechanismOptions(mechanisms, route, scorer, limit = 3) {
    return routeMechanismsForOptimization(mechanisms, route).map((mechanism) => {
      const scored = mechanismOptionsForRoute(mechanism, route)
        .filter((option) => !optionIsUnsimulatable(option))
        .map((option) => ({ ...option, score: scorer(option.value, mechanism) }))
        .sort((a, b) => b.score - a.score)
        .slice(0, limit);
      return { mechanism, options: scored.length ? scored : mechanismOptionsForRoute(mechanism, route).slice(0, 1) };
    }).filter((group) => group.options.length); // nothing to choose (AOBS, SP module): leave it as is
  }

  // Mechanisms on the route with no recorded spectrum to simulate: every
  // position unsupported, or no positions recorded at all (an AOBS).
  // Flow VMR-150
  function unsimulatableMechanismNames(normalizedInstrument, route) {
    return ['cube', 'excitation', 'dichroic', 'emission'].flatMap((stage) => routeMechanismsForOptimization(normalizedInstrument[stage], route)
      .filter((mechanism) => {
        const options = mechanismOptionsForRoute(mechanism, route);
        return !options.length || options.every(optionIsUnsimulatable);
      })
      .map((mechanism) => cleanString(mechanism.display_label || mechanism.name || mechanism.id)))
      .concat(routeMechanismsForOptimization(normalizedInstrument.splitters, route)
        .filter(splitIsUnrecorded)
        .map((splitter) => cleanString(splitter.name || splitter.display_label || splitter.id)));
  }

  // A splitter sending light down several branches at once with no recorded
  // dichroic: how it divides the light is unknown, so every branch gets all of
  // it. (An exclusive port selector passing all light to one branch is right.)
  // Flow VMR-158
  function splitIsUnrecorded(splitter) {
    return cleanString(splitter && splitter.selection_mode).toLowerCase() === 'multiple' && !recordedSplitterDichroic(splitter);
  }

  // Flow VMR-151
  function optionIsUnsimulatable(option) {
    return Boolean(option && option.value && (option.value._cube_incomplete || option.value._unsupported_spectral_model));
  }

  // Flow VMR-127
  function combineMechanismSelections(groups) {
    const rows = Array.isArray(groups) ? groups : [];
    if (!rows.length) return [[]];
    const [head, ...tail] = rows;
    const tailCombos = combineMechanismSelections(tail);
    const out = [];
    (head.options || []).forEach((option) => {
      tailCombos.forEach((combo) => {
        out.push([{ mechanism: head.mechanism, option }, ...combo]);
      });
    });
    return out;
  }

  // Flow VMR-128
  function detectorCandidatesForRoute(normalizedInstrument, fluorophores, route) {
    const emTargets = (Array.isArray(fluorophores) ? fluorophores : []).map((fluor) => numberOrNull(fluor && fluor.emMax)).filter((value) => value !== null);
    const scored = [];
    routeMechanismsForOptimization(normalizedInstrument.detectors, route).forEach((mechanism) => {
      positionValuesForRoute(mechanism, route).forEach((detector) => {
        const bounds = detectorCollectionBounds(detector);
        const coverage = emTargets.reduce((sum, emMax) => sum + ((bounds.min === null || bounds.max === null || (emMax >= bounds.min && emMax <= bounds.max)) ? 1 : 0), 0);
        
        // Collection windows are detector metadata, not parser optical components.
        const response = emTargets.length
          ? detectorCollectionMask(detector, emTargets).reduce((sum, value) => sum + value, 0) / emTargets.length
          : 0;
        const qe = normalizePercent(detector && detector.qe_peak_pct, 0.5) ?? 0.5;
        scored.push({ mechanismId: mechanism.id, slot: detector.slot, detector: { ...detector }, score: (coverage * 10) + response + (qe * 5) });
      });
    });
    // Suggest an acquisition: the eyepieces only when the route has nothing else.
    const recording = scored.filter((entry) => detectorClass(entry.detector.kind || entry.detector.endpoint_type) !== 'eyepiece');
    const pool = recording.length ? recording : scored;
    const narrowed = pool.sort((a, b) => b.score - a.score).slice(0, 3);
    if (!narrowed.length) return [[]];
    const sets = narrowed.map((entry) => [entry]);
    if (narrowed.length > 1) sets.push(narrowed.slice(0, 2));
    return [...sets, ...tunedDetectorSets(pool, emTargets)];
  }

  // A detector with a recorded adjustable range (a spectral HyD or PMT) is also
  // tried with its window set around each dye's emission, one detector per dye.
  // Flow VMR-152
  function tunedDetectorSets(scored, emTargets) {
    const bestPerTarget = emTargets.map((emMax) => scored
      .filter((entry) => numberOrNull(entry.detector.collection_min_nm) !== null && numberOrNull(entry.detector.collection_max_nm) !== null)
      .map((entry) => {
        const bounds = detectorCollectionBounds(entry.detector);
        const min = Math.max(bounds.min, emMax + EMISSION_BAND[0]);
        const max = Math.min(bounds.max, emMax + EMISSION_BAND[1]);
        return max - min < 10 ? null : { ...entry, detector: { ...entry.detector, collection_min_nm: min, collection_max_nm: max } };
      })
      .filter(Boolean));
    if (!bestPerTarget.every((entries) => entries.length)) return [];
    const used = new Set();
    const combined = bestPerTarget.map((entries) => {
      const pick = entries.find((entry) => !used.has(entry.mechanismId)) || entries[0];
      used.add(pick.mechanismId);
      return pick;
    });
    return [...bestPerTarget.map((entries) => [entries[0]]), combined];
  }

  // Flow VMR-129
  function splitterSelectionsForRoute(normalizedInstrument, route) {
    const splitters = routeMechanismsForOptimization(normalizedInstrument.splitters, route);
    if (!splitters.length) return [[]];

    const perSplitter = splitters.map((splitter) => {
      const branches = (Array.isArray(splitter.branches) ? splitter.branches : []).filter((branch) =>
        routeMatches((branch && branch.__routes) || splitter.__routes, route)
      );
      const selectedBranchIds = branches
        .filter((branch) => !splitter.branch_selection_required || (Array.isArray(branch.target_ids) && branch.target_ids.length))
        .map((branch) => normalizeIdentifier(branch.id));

      if (splitter.branch_selection_required && !selectedBranchIds.length) return [];

      return [{
        ...splitter,
        branches: branches.map((branch) => ({ ...branch })),
        selected_branch_ids: selectedBranchIds,
      }];
    });

    if (perSplitter.some((group) => !group.length)) return [];
    return perSplitter.reduce(
      (combos, group) => combos.flatMap((combo) => group.map((entry) => [...combo, entry])),
      [[]]
    );
  }

  const TRAVERSAL_MASKABLE_STAGE_KEYS = new Set(['cube', 'excitation', 'dichroic', 'emission', 'analyzer']);

  // Flow VMR-130
  function selectedRouteStepsForRecord(routeRecord) {
    const record = routeRecord && typeof routeRecord === 'object'
      ? routeRecord
      : null;
    const selectedExecution = record && record.selected_execution && typeof record.selected_execution === 'object'
      ? record.selected_execution
      : (record && record.selectedExecution && typeof record.selectedExecution === 'object'
          ? record.selectedExecution
          : null);
    if (Array.isArray(selectedExecution && selectedExecution.selected_route_steps)) {
      return selectedExecution.selected_route_steps.map((step) => ({ ...(step || {}) }));
    }
    return [];
  }

  // Flow VMR-131
  function selectedComponentForMechanism(mechanism, slot) {
    if (!mechanism || slot === undefined || slot === null) return null;
    const option = mechanismOptionsForRoute(mechanism, null).find((entry) => {
      if (!(entry && typeof entry === 'object')) return false;
      const optionSlot = entry.slot ?? (entry.value && entry.value.slot);
      if (String(optionSlot) === String(slot)) return true;
      const positionKey = cleanString(entry.value && (entry.value.position_key || entry.value.position_id));
      return positionKey && positionKey === cleanString(slot);
    });
    const value = option && option.value && typeof option.value === 'object'
      ? option.value
      : pickPositionValue(mechanism, slot);
    if (!(value && typeof value === 'object')) return null;
    const selectedSlot = numberOrNull(value.slot) ?? numberOrNull(slot) ?? slot;
    const positionKey = cleanString(value.position_key || value.position_id) || cleanString(selectedSlot);
    return {
      ...value,
      slot: selectedSlot,
      position_key: positionKey || undefined,
      position_id: cleanString(value.position_id) || positionKey || undefined,
      stage_role: cleanString(value.stage_role) || cleanString(mechanism.stage_role) || undefined,
      component_type: cleanString(value.component_type || value.type) || undefined,
    };
  }

  // Flow VMR-132
  function mechanismSelectionsFromSelection(normalizedInstrument, selection) {
    const catalog = new Map();
    ['cube', 'excitation', 'dichroic', 'emission', 'analyzer'].forEach((stageKey) => {
      (Array.isArray(normalizedInstrument && normalizedInstrument[stageKey]) ? normalizedInstrument[stageKey] : []).forEach((mechanism) => {
        const mechanismId = normalizeIdentifier(mechanism && mechanism.id);
        if (mechanismId) catalog.set(mechanismId, mechanism);
      });
    });
    return Object.fromEntries(
      Object.entries((selection && selection.selectionMap) || {}).map(([mechanismId, slot]) => {
        const normalizedId = normalizeIdentifier(mechanismId);
        const mechanism = normalizedId ? catalog.get(normalizedId) : null;
        const component = selectedComponentForMechanism(mechanism, slot);
        return component ? [normalizedId, component] : null;
      }).filter(Boolean)
    );
  }

  // Flow VMR-133
  function resolveTraversalExecution(selectedRouteSteps, mechanismSelections) {
    if (!Array.isArray(selectedRouteSteps)) return [];
    const byMechanism = mechanismSelections && typeof mechanismSelections === 'object'
      ? mechanismSelections
      : {};

    // Flow VMR-134
    function resolveStep(step) {
      if (!(step && typeof step === 'object')) return step;

      let resolvedStep = { ...step };
      if (resolvedStep.selection_state === 'unresolved') {
        const mechanismId = normalizeIdentifier(resolvedStep.mechanism_id);
        const selectedComponent = mechanismId ? byMechanism[mechanismId] : null;
        if (selectedComponent) {
          const positionKey = cleanString(selectedComponent.position_key || selectedComponent.position_id || selectedComponent.slot);
          const candidates = Array.isArray(resolvedStep.available_positions) ? resolvedStep.available_positions : [];
          const matched = positionKey
            ? candidates.find((candidate) => cleanString(candidate && candidate.position_key) === positionKey)
            : null;
          const resolvedOps = (matched && matched.spectral_ops) || selectedComponent.spectral_ops || null;
          const resolvedLabel = cleanString(matched && matched.label)
            || cleanString(selectedComponent.display_label || selectedComponent.label || selectedComponent.name)
            || positionKey;
          const resolvedType = cleanString((matched && matched.component_type) || selectedComponent.component_type || selectedComponent.type).toLowerCase() || null;

          resolvedStep = {
            ...resolvedStep,
            selection_state: 'user_resolved',
            selected_position_id: positionKey || String(selectedComponent.slot || ''),
            selected_position_key: positionKey,
            selected_position_label: resolvedLabel,
            position_id: positionKey || String(selectedComponent.slot || ''),
            position_key: positionKey,
            position_label: resolvedLabel,
            component_type: resolvedType,
            spectral_ops: resolvedOps,
            _resolved_component: selectedComponent,
          };
        }
      }

      if (resolvedStep.routing && Array.isArray(resolvedStep.routing.branches)) {
        resolvedStep = {
          ...resolvedStep,
          routing: {
            ...resolvedStep.routing,
            branches: resolvedStep.routing.branches.map((branch) => ({
              ...branch,
              sequence: Array.isArray(branch && branch.sequence)
                ? branch.sequence.map(resolveStep)
                : [],
            })),
          },
        };
      }

      return resolvedStep;
    }

    return selectedRouteSteps.map(resolveStep);
  }

  // Flow VMR-135
  function orderedTraversalComponentsFromExecution(resolvedSteps, phase) {
    if (!Array.isArray(resolvedSteps)) return [];
    const mode = phase === 'illumination' ? 'excitation' : 'emission';
    const ordered = [];

    (Array.isArray(resolvedSteps) ? resolvedSteps : []).forEach((step) => {
      if (!(step && typeof step === 'object')) return;
      if (step.phase !== phase || step.kind !== 'optical_component') return;

      const stageKey = cleanString(step.stage_role).toLowerCase();
      const componentType = cleanString(step.component_type || step.type).toLowerCase();
      if (!TRAVERSAL_MASKABLE_STAGE_KEYS.has(stageKey)) return;
      if (stageKey === 'splitter' || componentType === 'splitter' || componentType === 'port_selector') return;

      const component = step._resolved_component || {
        id: step.component_id,
        display_label: step.display_label || step.position_label,
        component_type: step.component_type,
        type: step.component_type,
        spectral_ops: step.spectral_ops,
        position_id: step.position_id || step.selected_position_id,
        position_key: step.position_key || step.selected_position_key,
        _unsupported_spectral_model: step.unsupported_reason === 'unsupported_spectral_model' || undefined,
        _cube_incomplete: step.unsupported_reason === 'filter_cube_incomplete_reconstruction' || undefined,
      };
      if (!(component && component.spectral_ops && typeof component.spectral_ops === 'object')) return;

      ordered.push({
        component,
        mode,
        routeStepId: step.step_id || step.route_step_id,
        stageKey: stageKey || null,
      });
    });

    return ordered;
  }

  // Flow VMR-136
  function materializeTraversalSelection(instrument, selection, options) {
    const normalizedInstrument = instrument
      && typeof instrument === 'object'
      && instrument.routeTopology
      && Array.isArray(instrument.routeTopology.routes)
      && Array.isArray(instrument.lightSources)
      ? instrument
      : normalizeInstrumentPayload(instrument, options);
    const activeRoute = cleanString(options && options.currentRoute).toLowerCase()
      || normalizedInstrument.defaultRoute
      || null;
    const routeEntry = (Array.isArray(normalizedInstrument && normalizedInstrument.routeTopology && normalizedInstrument.routeTopology.routes)
      ? normalizedInstrument.routeTopology.routes
      : []).find((route) => normalizeIdentifier(route && route.id) === normalizeIdentifier(activeRoute)) || null;
    const selectedRouteSteps = routeEntry
      ? selectedRouteStepsForRecord(routeEntry.record || routeEntry)
      : (Array.isArray(selection && selection.resolvedExecution) ? selection.resolvedExecution.map((step) => ({ ...(step || {}) })) : null);
    if (!Array.isArray(selectedRouteSteps)) return null;

    const resolvedExecution = resolveTraversalExecution(
      selectedRouteSteps,
      mechanismSelectionsFromSelection(normalizedInstrument, selection)
    );
    return {
      resolvedExecution,
      illuminationComponents: orderedTraversalComponentsFromExecution(resolvedExecution, 'illumination'),
      detectionComponents: orderedTraversalComponentsFromExecution(resolvedExecution, 'detection'),
    };
  }

  // Flow VMR-137
  function evaluateConfigurationScore(simulation, fluorophores, tolerance) {
    if (!simulation || simulation.validSelection === false || !Array.isArray(simulation.results) || !simulation.results.length) {
      return null;
    }

    // Match the runtime's blocked-signal criterion. Zero signal is not a
    // successful configuration merely because it also produces zero leakage.
    const usefulRows = simulation.results.filter(row =>
      Number.isFinite(row.detectorWeightedIntensity) && row.detectorWeightedIntensity > 1e-6
      && Number.isFinite(row.excitationStrength) && row.excitationStrength > 0.02
    );
    if (!fluorophores.every(fluor => usefulRows.some(row => row.fluorophoreKey === fluor.key))) return null;
    const leakFree = usefulRows.filter((row) =>
      (row.excitationLeakageWeightedIntensity || 0) <= tolerance
      && (row.excitationLeakageThroughput || 0) <= tolerance
    );

    const byFluor = new Map();
    leakFree.forEach((row) => {
      const current = byFluor.get(row.fluorophoreKey);
      const rowScore = row.detectorEfficiencyFraction || row.detectorWeightedIntensity || row.benchmarkFraction || 0;
      const currentScore = current
        ? (current.detectorEfficiencyFraction || current.detectorWeightedIntensity || current.benchmarkFraction || 0)
        : -Infinity;
      if (!current || rowScore > currentScore) {
        byFluor.set(row.fluorophoreKey, row);
      }
    });

    const fluorList = Array.isArray(fluorophores) ? fluorophores : [];
    const chosenRows = Array.from(byFluor.values());
    const strict = fluorList.every((fluor) => byFluor.has(fluor.key));
    const captureScore = chosenRows.reduce((sum, row) => sum + (row.detectorEfficiencyFraction || row.benchmarkFraction || 0), 0);

    const matrix = simulation.crosstalkMatrix || {};
    const pairwiseCrosstalkByTarget = chosenRows.map((targetRow) => chosenRows.reduce((sum, sourceRow) => {
      if (sourceRow.fluorophoreKey === targetRow.fluorophoreKey) return sum;
      return sum + ((((matrix[sourceRow.fluorophoreKey] || {})[targetRow.fluorophoreKey] || {}).percentOfTargetChannel) || 0);
    }, 0));

    const maxLeak = Math.max(...simulation.results.map((row) =>
      Math.max(row.excitationLeakageWeightedIntensity || 0, row.excitationLeakageThroughput || 0)
    ), 0);

    const maxCrosstalk = Math.max(0, ...pairwiseCrosstalkByTarget);
    const crosstalkPenalty = pairwiseCrosstalkByTarget.reduce(
      (product, pct) => product * clamp(1 - (pct / 100), 0.001, 1),
      1
    );

    return {
      // A channel that collects more light from another dye than from its own
      // cannot tell them apart, so that shared setup does not count.
      strict: strict && maxCrosstalk <= 100,
      score: captureScore * crosstalkPenalty,
      maxLeak,
      maxCrosstalk,
    };
  }

  // Flow VMR-138
  function computeCrosstalkMatrix(results) {
    const rows = Array.isArray(results) ? results : [];
    const bestChannelByFluor = new Map();

    rows.forEach((row) => {
      const current = bestChannelByFluor.get(row.fluorophoreKey);
      if (!current || (row.detectorWeightedIntensity || 0) > (current.detectorWeightedIntensity || 0)) {
        bestChannelByFluor.set(row.fluorophoreKey, row);
      }
    });

    const matrix = {};
    Array.from(bestChannelByFluor.values()).forEach((targetRow) => {
      const targetSignal = targetRow.detectorWeightedIntensity || 0;
      if (targetSignal <= 1e-6) return; // not collected: no crosstalk figure
      const contributors = rows.filter((row) => row.pathKey === targetRow.pathKey);

      contributors.forEach((sourceRow) => {
        if (!matrix[sourceRow.fluorophoreKey]) matrix[sourceRow.fluorophoreKey] = {};
        matrix[sourceRow.fluorophoreKey][targetRow.fluorophoreKey] = {
          sourceFluorophoreKey: sourceRow.fluorophoreKey,
          targetFluorophoreKey: targetRow.fluorophoreKey,
          detectorKey: targetRow.detectorKey,
          pathKey: targetRow.pathKey,
          weightedIntensity: sourceRow.detectorWeightedIntensity || 0,
          percentOfTargetChannel: ((sourceRow.detectorWeightedIntensity || 0) / targetSignal) * 100,
        };
      });
    });

    return matrix;
  }

  // Flow VMR-139
  function optimizeLightPath(fluorophores, instrument, options) {
    const normalizedInstrument = normalizeInstrumentPayload(instrument);
    const fluorList = Array.isArray(fluorophores) ? fluorophores.filter(Boolean) : [];
    if (!fluorList.length) return null;
    const exTargets = fluorList.map((fluor) => numberOrNull(fluor.exMax)).filter((value) => value !== null);
    const emTargets = fluorList.map((fluor) => numberOrNull(fluor.emMax)).filter((value) => value !== null);
    const requestedRoute = cleanString(options && options.currentRoute).toLowerCase();
    const routes = requestedRoute
      ? [requestedRoute]
      : Array.from(new Set([
          normalizedInstrument.defaultRoute,
          ...((normalizedInstrument.routeOptions || []).map((entry) => entry.id)),
        ].filter(Boolean)));
    const tolerance = numberOrNull(options && options.leakageTolerance) ?? 0.005;
    const EPS = 1e-9;
    let bestStrict = null;
    let bestFallback = null;
    // Recorded optics are preferred; a part with no recorded alternative is
    // simulated as passing all light and named, so the result can say so.
    const unrecorded = Array.from(new Set(routes.flatMap((route) => unsimulatableMechanismNames(normalizedInstrument, route))));
    // Flow VMR-155
    const noted = (result) => (result && unrecorded.length ? { ...result, unrecordedOptics: unrecorded } : result);

    routes.forEach((route) => {
      const sourceSets = sourceCandidateSetsForRoute(normalizedInstrument, fluorList, route);
      const cubeGroups = routeMechanismsForOptimization(normalizedInstrument.cube, route).map((mechanism) => {
        const all = mechanismOptionsForRoute(mechanism, route);
        const recorded = all.filter((option) => !optionIsUnsimulatable(option));
        const options = (recorded.length ? recorded : all)
          .map((option) => {
            // Score the cube using parser-authoritative composite spectral_ops.
            // componentMask selects the illumination or detection phase ops
            // so this evaluates the full optical effect without reconstructing
            // sub-component optics in JavaScript.
            const score = pointMaskScore(option.value, exTargets, 'excitation', EXCITATION_BAND) * 5
              + pointMaskScore(option.value, emTargets, 'emission', EMISSION_BAND) * 7;
            return { ...option, score };
          })
          .sort((a, b) => b.score - a.score)
          .slice(0, 3);
        return { mechanism, options };
      }).filter((group) => group.options.length);
      const excitationGroups = cubeGroups.length ? [] : topMechanismOptions(normalizedInstrument.excitation, route, (value) => pointMaskScore(value, exTargets, 'excitation', EXCITATION_BAND) * 5, 3);
      const dichroicGroups = cubeGroups.length ? [] : topMechanismOptions(normalizedInstrument.dichroic, route, (value) => (pointMaskScore(value, exTargets, 'excitation', EXCITATION_BAND) * 3) + (pointMaskScore(value, emTargets, 'emission', EMISSION_BAND) * 4), 3);
      const emissionGroups = topMechanismOptions(normalizedInstrument.emission, route, (value) => (pointMaskScore(value, emTargets, 'emission', EMISSION_BAND) * 5) + ((1 - pointMaskScore(value, exTargets, 'emission')) * 2), 3);
      const detectorSets = detectorCandidatesForRoute(normalizedInstrument, fluorList, route);

      const cubeCombos = combineMechanismSelections(cubeGroups);
      const excitationCombos = cubeGroups.length ? [[]] : combineMechanismSelections(excitationGroups);
      const dichroicCombos = cubeGroups.length ? [[]] : combineMechanismSelections(dichroicGroups);
      const emissionCombos = combineMechanismSelections(emissionGroups);
      const splitterCombos = splitterSelectionsForRoute(normalizedInstrument, route);

      sourceSets.forEach((sourceSet) => {
        cubeCombos.forEach((cubeCombo) => {
          excitationCombos.forEach((exCombo) => {
            dichroicCombos.forEach((diCombo) => {
              emissionCombos.forEach((emCombo) => {
                splitterCombos.forEach((splitterCombo) => {
                  detectorSets.forEach((detectorSet) => {
                    const selectionMap = {};
                    const selection = {
                      sources: sourceSet.map((entry) => ({ ...entry.source })),
                      excitation: [],
                      dichroic: [],
                      emission: [],
                      splitters: splitterCombo.map((entry) => ({ ...entry })),
                      detectors: detectorSet.map((entry) => ({ ...entry.detector })),
                      selectionMap,
                    };
                  cubeCombo.forEach(({ mechanism, option }) => {
                    selectionMap[mechanism.id] = Number(option.slot || (option.value && option.value.slot));
                    // Extract sub-components using canonical parser field names
                    // (CUBE_LINK_KEYS: excitation_filter, dichroic, emission_filter).
                    const cube = option.value || {};
                    if (cube.excitation_filter) selection.excitation.push({ ...cube.excitation_filter, _mechanismId: mechanism.id });
                    if (cube.dichroic) selection.dichroic.push({ ...cube.dichroic, _mechanismId: mechanism.id });
                    if (cube.emission_filter) selection.emission.push({ ...cube.emission_filter, _mechanismId: mechanism.id });
                  });
                  exCombo.forEach(({ mechanism, option }) => {
                    selectionMap[mechanism.id] = Number(option.slot || (option.value && option.value.slot));
                    selection.excitation.push({ ...(option.value || {}), _mechanismId: mechanism.id });
                  });
                  diCombo.forEach(({ mechanism, option }) => {
                    selectionMap[mechanism.id] = Number(option.slot || (option.value && option.value.slot));
                    selection.dichroic.push({ ...(option.value || {}), _mechanismId: mechanism.id });
                  });
                  emCombo.forEach(({ mechanism, option }) => {
                    selectionMap[mechanism.id] = Number(option.slot || (option.value && option.value.slot));
                    selection.emission.push({ ...(option.value || {}), _mechanismId: mechanism.id });
                  });
                  if (!selectionIsValid(normalizedInstrument.validPaths, selectionMap)) return;
                  const traversalSelection = materializeTraversalSelection(
                    normalizedInstrument,
                    selection,
                    { ...(options || {}), currentRoute: route }
                  );
                  const simulation = simulateInstrument(
                    instrument,
                    traversalSelection
                      ? { ...selection, ...traversalSelection }
                      : selection,
                    fluorList,
                    { ...(options || {}), currentRoute: route }
                  );
                  const evaluated = evaluateConfigurationScore(simulation, fluorList, tolerance);
                  if (!evaluated) return;
                  const descriptor = {
                    route,
                    selectionMap,
                    sources: sourceSet.map((entry) => ({ mechanismId: entry.mechanismId, slot: entry.slot, selected_wavelength_nm: entry.source.selected_wavelength_nm || entry.source.wavelength_nm || null })),
                    detectors: detectorSet.map((entry) => {
                      const bounds = detectorCollectionBounds(entry.detector);
                      return { mechanismId: entry.mechanismId, slot: entry.slot, collection_min_nm: bounds.min, collection_max_nm: bounds.max };
                    }),
                    splitters: splitterCombo.map((entry) => ({ mechanismId: entry.id, selected_branch_ids: Array.isArray(entry.selected_branch_ids) ? entry.selected_branch_ids.slice() : [] })),
                    score: evaluated.score,
                    strictLeakageSatisfied: evaluated.strict,
                    maxLeakage: evaluated.maxLeak,
                    maxCrosstalk: evaluated.maxCrosstalk,
                  };
                    if (evaluated.strict) {
                      if (!bestStrict || descriptor.score > bestStrict.score) bestStrict = descriptor;
                    } else {
                      const isBetterFallback = !bestFallback
                        || descriptor.maxCrosstalk < (bestFallback.maxCrosstalk - EPS)
                        || (
                          Math.abs(descriptor.maxCrosstalk - bestFallback.maxCrosstalk) <= EPS
                          && descriptor.maxLeakage < (bestFallback.maxLeakage - EPS)
                        )
                        || (
                          Math.abs(descriptor.maxCrosstalk - bestFallback.maxCrosstalk) <= EPS
                          && Math.abs(descriptor.maxLeakage - bestFallback.maxLeakage) <= EPS
                          && descriptor.score > bestFallback.score
                        );
                      if (isBetterFallback) bestFallback = descriptor;
                    }
                  });
                });
              });
            });
          });
        });
      });
    });

    const sharedResult = noted(bestStrict || bestFallback);
    if (bestStrict || fluorList.length <= 1) return sharedResult;

    // No common configuration satisfies all fluorophores simultaneously.
    // Try optimizing per-fluorophore to detect sequential-acquisition scenarios.
    const perFluorophoreConfigs = [];
    const notImageable = [];
    fluorList.forEach((fluor) => {
      const single = optimizeLightPath([fluor], instrument, options);
      if (!single) notImageable.push(fluor);
      // A step with leakage still beats no plan; the plan's reason says so.
      if (single && (single.strictLeakageSatisfied || !sharedResult)) {
        perFluorophoreConfigs.push({
          fluorophoreKey: fluor.key,
          fluorophoreName: fluor.name || fluor.key,
          configuration: single,
        });
      }
    });

    // A dye nothing on the route can excite and collect is named, and the rest
    // are configured, rather than giving up on all of them.
    if (!sharedResult && notImageable.length && notImageable.length < fluorList.length) {
      const rest = optimizeLightPath(fluorList.filter((fluor) => !notImageable.includes(fluor)), instrument, options);
      return rest ? noted({ ...rest, notImageable: notImageable.map((fluor) => fluor.name || fluor.key) }) : null;
    }

    if (perFluorophoreConfigs.length === fluorList.length) {
      const sequentialPlan = perFluorophoreConfigs.map((entry, index) => {
        const config = entry && entry.configuration ? entry.configuration : {};
        return {
          step: index + 1,
          fluorophoreKey: entry.fluorophoreKey,
          fluorophoreName: entry.fluorophoreName,
          route: cleanString(config.route).toLowerCase() || null,
          detectors: Array.isArray(config.detectors) ? config.detectors.map((detector) => ({
            mechanismId: detector.mechanismId || '',
            slot: detector.slot,
            collection_min_nm: detector.collection_min_nm,
            collection_max_nm: detector.collection_max_nm,
          })) : [],
          splitters: Array.isArray(config.splitters) ? config.splitters.map((splitter) => ({
            mechanismId: splitter.mechanismId || '',
            selected_branch_ids: Array.isArray(splitter.selected_branch_ids) ? splitter.selected_branch_ids.slice() : [],
          })) : [],
          configuration: config,
        };
      });
      return noted({
        requiresSequentialAcquisition: true,
        reason: perFluorophoreConfigs.every((entry) => entry.configuration.strictLeakageSatisfied)
          ? 'No shared configuration met the signal and excitation-leakage constraints. A complete per-fluorophore acquisition plan is available.'
          : 'No shared configuration excites and collects every fluorophore. A per-fluorophore plan is available; excitation leakage remains in some steps.',
        perFluorophoreConfigs,
        sequentialPlan,
      });
    }

    return sharedResult;
  }

  // Flow VMR-140
  function selectionIsValid(validPaths, selectionMap) {
    if (!Array.isArray(validPaths) || !validPaths.length) return true;
    const requiredEntries = Object.entries(selectionMap || {}).filter(([, value]) => Number.isFinite(value));
    if (!requiredEntries.length) return true;
    return validPaths.some((path) => requiredEntries.every(([key, value]) => path[key] === undefined || path[key] === value));
  }


  // Flow VMR-141
  function knownDetectorCatalog(normalizedInstrument) {
    const catalog = [];
    (Array.isArray(normalizedInstrument && normalizedInstrument.detectors) ? normalizedInstrument.detectors : []).forEach((mechanism) => {
      Object.values(mechanism.positions || {}).forEach((detector) => catalog.push({ ...detector }));
    });
    (Array.isArray(normalizedInstrument && normalizedInstrument.terminals) ? normalizedInstrument.terminals : []).forEach((terminal) => {
      catalog.push({
        ...terminal,
        id: terminal.id || terminal.terminal_id,
        terminal_id: terminal.terminal_id || terminal.id,
        display_label: terminal.display_label || terminal.name || 'Endpoint',
        name: terminal.name || terminal.display_label || 'Endpoint',
        kind: terminal.kind || terminal.endpoint_type || 'detector',
        detector_class: terminal.detector_class || detectorClass(terminal.kind || terminal.endpoint_type),
      });
    });
    const seen = new Set();
    return catalog.filter((entry) => {
      const key = Array.from(detectorIdentifiers(entry))[0] || `${seen.size}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  // Flow VMR-142
  function detectorIdentifiers(detector) {
    const ids = new Set();
    [
      detector && detector.id,
      detector && detector.terminal_id,
      detector && detector.display_label,
      detector && detector.name,
      detector && detector.channel_name,
      detector && detector.source_mechanism_id,
    ].forEach((value) => {
      const cleaned = normalizeIdentifier(value);
      if (cleaned) ids.add(cleaned);
    });
    return ids;
  }

  // Flow VMR-143
  function hydrateDetectorSelection(detector, normalizedInstrument) {
    const catalog = knownDetectorCatalog(normalizedInstrument);
    const ids = detectorIdentifiers(detector);
    const match = catalog.find((entry) => Array.from(detectorIdentifiers(entry)).some((value) => ids.has(value)));
    if (match) {
      return {
        ...match,
        ...detector,
        id: detector && detector.id ? detector.id : (match.id || match.terminal_id),
        terminal_id: detector && detector.terminal_id ? detector.terminal_id : (match.terminal_id || match.id),
        display_label: detector && detector.display_label ? detector.display_label : (match.display_label || match.name),
        name: detector && detector.name ? detector.name : (match.name || match.display_label),
        kind: detector && detector.kind ? detector.kind : (match.kind || match.endpoint_type || 'detector'),
        detector_class: detector && detector.detector_class ? detector.detector_class : (match.detector_class || detectorClass(match.kind || match.endpoint_type)),
      };
    }
    const fallbackId = cleanString(detector && (detector.id || detector.terminal_id || detector.display_label || detector.name)) || 'detector';
    return {
      ...(detector || {}),
      id: fallbackId,
      terminal_id: detector && detector.terminal_id ? detector.terminal_id : fallbackId,
      display_label: cleanString(detector && (detector.display_label || detector.name)) || 'Detector',
      name: cleanString(detector && (detector.name || detector.display_label)) || 'Detector',
      kind: cleanString(detector && detector.kind) || cleanString(detector && detector.endpoint_type) || 'detector',
      detector_class: detector && detector.detector_class ? detector.detector_class : detectorClass(detector && (detector.kind || detector.endpoint_type)),
    };
  }

  // Flow VMR-144
  function branchAcceptsDetector(branch, detector) {
    if (!branch || !branch.splitterId) return true;
    const targets = Array.isArray(branch && branch.targetIds) ? branch.targetIds : branchTargetIds(branch);
    if (!targets.length) return true;
    const ids = detectorIdentifiers(detector);
    return targets.some((target) => ids.has(normalizeIdentifier(target)));
  }

  // Mechanisms that sit only on splitter branches leading to no selected
  // detector: light never reaches them, so their source compatibility does not
  // bear on the setup (the 3i camera-2 wheel when only camera 1 is used).
  // Flow VMR-159
  function offPathMechanismIds(resolvedExecution, detectors) {
    const selected = new Set((Array.isArray(detectors) ? detectors : []).flatMap((detector) => Array.from(detectorIdentifiers(detector))));
    const onPath = new Set();
    const offPath = new Set();
    if (!selected.size) return offPath;
    // Flow VMR-160
    const walk = (items, reached) => (Array.isArray(items) ? items : []).forEach((item) => {
      if (!item || typeof item !== 'object') return;
      const branches = (item.routing && Array.isArray(item.routing.branches)) ? item.routing.branches : [];
      if (!branches.length) {
        const id = normalizeIdentifier(item.component_id);
        if (id) (reached ? onPath : offPath).add(id);
        return;
      }
      branches.forEach((branch) => {
        const ends = branchEndpointIds(branch.sequence);
        walk(branch.sequence, reached && ends.some((id) => selected.has(id)));
      });
    });
    walk(resolvedExecution, true);
    onPath.forEach((id) => offPath.delete(id));
    return offPath;
  }

  // Flow VMR-161
  function branchEndpointIds(sequence) {
    return (Array.isArray(sequence) ? sequence : []).flatMap((item) => [
      normalizeIdentifier(item && item.detector_id),
      normalizeIdentifier(item && item.endpoint_id),
      ...(((item && item.routing && item.routing.branches) || []).flatMap((branch) => branchEndpointIds(branch.sequence))),
    ]).filter(Boolean);
  }

  // Flow VMR-145
  function simulateInstrument(instrument, selection, fluorophores, options) {
    const normalizedInstrument = normalizeInstrumentPayload(instrument, options);
    const activeRoute = cleanString(options && options.currentRoute).toLowerCase()
      || normalizedInstrument.defaultRoute
      || null;
    const grid = wavelengthGrid(normalizedInstrument.metadata && normalizedInstrument.metadata.wavelength_grid);
    const selected = selection && typeof selection === 'object' ? selection : {};
    const selectedSources = Array.isArray(selected.sources) ? selected.sources : [];
    const selectedSplitters = Array.isArray(selected.splitters) ? selected.splitters : [];
    const explicitDetectorSelections = Array.isArray(selected.detectors) ? selected.detectors : [];

    const routeViolations = [];
    selectedSources.forEach((source) => {
      // Only check route membership when the selection object has explicit routes set.
      // Selection objects without routes are user-provided choices that are
      // route-agnostic; route filtering is enforced through traversal steps.
      const tags = routesFromObject(source);
      if (tags.length > 0 && !componentMatchesActiveRoute(source, activeRoute)) {
        routeViolations.push(`Source ${source.display_label || source.name || 'Source'} is not on route ${activeRoute}.`);
      }
    });
    explicitDetectorSelections.forEach((detector) => {
      const tags = routesFromObject(detector);
      if (tags.length > 0 && !componentMatchesActiveRoute(detector, activeRoute)) {
        routeViolations.push(`Detector ${detector.display_label || detector.name || 'Detector'} is not on route ${activeRoute}.`);
      }
    });
    selectedSplitters.forEach((splitter) => {
      const tags = routesFromObject(splitter);
      if (tags.length > 0 && !componentMatchesActiveRoute(splitter, activeRoute)) {
        routeViolations.push(`Splitter ${splitter.display_label || splitter.name || splitter.id || 'Splitter'} is not on route ${activeRoute}.`);
      }
    });
    const excitationComponents = Array.isArray(selected.excitation) ? selected.excitation : [];
    const dichroicComponents = Array.isArray(selected.dichroic) ? selected.dichroic : [];
    const emissionComponents = Array.isArray(selected.emission) ? selected.emission : [];
    let resolvedExecution = Array.isArray(selected.resolvedExecution) ? selected.resolvedExecution : [];
    let illuminationOrdered = Array.isArray(selected.illuminationComponents) ? selected.illuminationComponents : [];
    let detectionOrdered = Array.isArray(selected.detectionComponents) ? selected.detectionComponents : [];
    if (!illuminationOrdered.length || !detectionOrdered.length) {
      const traversalSelection = materializeTraversalSelection(normalizedInstrument, selected, { ...(options || {}), currentRoute: activeRoute });
      if (traversalSelection) {
        if (!resolvedExecution.length) resolvedExecution = traversalSelection.resolvedExecution;
        if (!illuminationOrdered.length) illuminationOrdered = traversalSelection.illuminationComponents;
        if (!detectionOrdered.length) detectionOrdered = traversalSelection.detectionComponents;
      }
    }
    if ((!Array.isArray(selected.illuminationComponents) && !Array.isArray(selected.detectionComponents))
        && !illuminationOrdered.length
        && !detectionOrdered.length
        && !resolvedExecution.length) {
      throw new Error('[VM] simulateInstrument: selection is missing ordered traversal components from parser route steps.');
    }
    const illuminationOrderedRaw = illuminationOrdered.map((entry) => entry.component);
    // Flow VMR-146
    const illuminationOrderedCtx = (component, index) => ({ mode: illuminationOrdered[index].mode });
    const detectionOrderedRaw = detectionOrdered.map((e) => e.component);
    // Flow VMR-147
    const detectionOrderedCtx = (component, index) => ({ mode: detectionOrdered[index].mode });

    [
      ['Excitation component', excitationComponents],
      ['Dichroic', dichroicComponents],
      ['Emission component', emissionComponents],
    ].forEach(([label, components]) => {
      components.forEach((component) => {
        if (!componentMatchesActiveRoute(component, activeRoute)) {
          routeViolations.push(`${label} ${component.display_label || component.name || component.id || ''}`.trim() + ` is not on route ${activeRoute}.`);
        }
      });
    });

    // Some installations explicitly document which source lines can use a
    // mechanism position. This is authoritative installation metadata, unlike a
    // wavelength guess from incomplete spectra. Reject a selected position when
    // none of the selected sources is recorded as compatible.
    // Flow VMR-148
    const hardwareId = (value) => {
      const raw = cleanString(value);
      if (!raw) return '';
      const tail = raw.includes(':') ? raw.split(':').pop() : raw;
      return normalizeIdentifier(tail);
    };
    const selectedSourceIds = new Set();
    selectedSources.forEach((source) => {
      [
        source && source.id,
        source && source.source_id,
        source && source.hardware_id,
        source && source.component_id,
        source && source.mechanismId,
      ].forEach((value) => {
        const normalized = hardwareId(value);
        if (normalized) selectedSourceIds.add(normalized);
      });
    });

    const compatibilityComponents = [
      ...excitationComponents,
      ...dichroicComponents,
      ...emissionComponents,
      ...illuminationOrderedRaw,
      ...detectionOrderedRaw,
    ];
    const offPath = offPathMechanismIds(resolvedExecution, explicitDetectorSelections);
    const seenCompatibilityComponents = new Set();
    compatibilityComponents.forEach((component) => {
      if (!(component && typeof component === 'object')) return;
      if (offPath.has(normalizeIdentifier(component._mechanismId))) return;
      const compatible = Array.isArray(component.compatible_source_ids)
        ? component.compatible_source_ids.map(hardwareId).filter(Boolean)
        : [];
      if (!compatible.length || !selectedSourceIds.size) return;
      const identity = cleanString(
        component.position_key
        || component.position_id
        || component.display_label
        || component.label
        || component.name
        || component.id
      );
      const dedupeKey = `${identity}::${compatible.join(",")}`;
      if (seenCompatibilityComponents.has(dedupeKey)) return;
      seenCompatibilityComponents.add(dedupeKey);
      if (!compatible.some((sourceId) => selectedSourceIds.has(sourceId))) {
        routeViolations.push(
          `${component.display_label || component.label || component.name || component.id || "Selected optical position"} is not recorded as compatible with the selected source.`
        );
      }
    });

    if (routeViolations.length) {
      return {
        grid,
        excitationAtSample: grid.map(() => 0),
        emittedSpectra: [],
        pathSpectra: [],
        selectedSources: selectedSources.map((source) => source.display_label || source.name || 'Source'),
        selectedDetectors: explicitDetectorSelections.map((detector) => detector.display_label || detector.name || 'Detector'),
        validSelection: false,
        routeViolation: true,
        routeViolationDetails: routeViolations,
        results: [],
        crosstalkMatrix: {},
      };
    }

    const excitationSources = selectedSources.filter((source) => {
      const role = cleanString(source.role).toLowerCase();
      return role !== 'depletion' && role !== 'transmitted_illumination' && role !== 'alignment';
    });
    const depletionSources = selectedSources.filter((source) => cleanString(source.role).toLowerCase() === 'depletion');
    const resolvedDetectors = explicitDetectorSelections.map((detector) => hydrateDetectorSelection(detector, normalizedInstrument));
    const fluorList = Array.isArray(fluorophores) ? fluorophores : [];

    const propagatedExcitationSources = excitationSources.map((source) => {
      const weightedSpectrum = scaleArray(sourceSpectrum(source, grid), sourceWeight(source));
      const atSample = applyComponentSeries(weightedSpectrum, illuminationOrderedRaw, grid, illuminationOrderedCtx);
      return { source, weightedSpectrum, atSample };
    });
    const combinedExcitation = propagatedExcitationSources.reduce(
      (sum, entry) => addArrays(sum, entry.atSample),
      grid.map(() => 0)
    );
    const excitationAtSample = combinedExcitation;
    const totalExcitationAtSampleArea = propagatedExcitationSources.reduce(
      (sum, entry) => sum + integrateSpectrum(entry.atSample, grid),
      0
    );
    const excitationLeakageBySource = propagatedExcitationSources.map((entry) => {
      const afterDetectionOptics = applyComponentSeries(entry.atSample, detectionOrderedRaw, grid, detectionOrderedCtx);
      const branches = selectedSplitters.length
        ? propagateSplitters(afterDetectionOptics, selectedSplitters, normalizedInstrument, grid)
        : [{ id: 'main', label: 'Main Path', spectrum: afterDetectionOptics, targetIds: [] }];
      return {
        sourceLabel: entry.source.display_label || entry.source.name || 'Source',
        sourceCenters: sourceCenters(entry.source),
        sourceArea: integrateSpectrum(entry.atSample, grid),
        branches: new Map(branches.map((branch) => [branch.id, branch])),
      };
    });

    const results = [];
    const emittedSpectra = [];
    const pathSpectra = [];
    fluorList.forEach((fluorophore) => {
      const { ex, em } = fluorophoreSpectra(fluorophore, { preferTwoPhoton: Boolean(options && options.preferTwoPhoton) });
      const excitationCurve = normalizeSpectrumForGrid(ex, grid);
      const emissionCurve = normalizeSpectrumForGrid(em, grid);
      const excitationOverlapPower = integrateSpectrum(multiplyArrays(excitationAtSample, excitationCurve), grid);
      const excitationStrength = clamp(
        propagatedExcitationSources.reduce(
          (sum, entry) => sum + sourceExcitationContribution(entry.atSample, excitationCurve, grid),
          0
        ),
        0,
        1.5
      );
      const sted = evaluateStedPair(fluorophore, excitationSources, depletionSources, grid);
      const brightnessFactor = fluorophoreBrightnessFactor(fluorophore);
      const generatedEmission = scaleArray(emissionCurve, excitationStrength * sted.suppressionFactor * brightnessFactor);
      const theoreticalBestEmission = scaleArray(emissionCurve, brightnessFactor);
      const afterEmissionFilters = applyComponentSeries(generatedEmission, detectionOrderedRaw, grid, detectionOrderedCtx);
      const branches = selectedSplitters.length
        ? propagateSplitters(afterEmissionFilters, selectedSplitters, normalizedInstrument, grid)
        : [{ id: 'main', label: 'Main Path', spectrum: afterEmissionFilters, targetIds: [] }];
      const emissionArea = integrateSpectrum(generatedEmission, grid);
      const theoreticalBestArea = integrateSpectrum(theoreticalBestEmission, grid);

      emittedSpectra.push({
        fluorophoreKey: fluorophore.key,
        fluorophoreName: fluorophore.name,
        absorptionSpectrum: excitationCurve,
        generatedSpectrum: generatedEmission,
        postOpticsSpectrum: afterEmissionFilters,
        excitationOverlapPower,
        excitationEfficiency: excitationStrength,
        depletionOverlap: sted.applied ? sted.emissionOverlap : 0,
        sted,
      });

      branches.forEach((branch) => {
        const candidateDetectors = resolvedDetectors.filter((detector) => branchAcceptsDetector(branch, detector));
        if (!candidateDetectors.length) return;
        candidateDetectors.forEach((detector) => {
          const response = detectorResponse(detector, grid);
          const collectionMask = detectorCollectionMask(detector, grid);
          const gatingFactor = detectorGatingFactor(detector);
          const collectedSpectrum = applyMask(branch.spectrum, collectionMask);
          const emissionPathThroughput = safeRatio(integrateSpectrum(collectedSpectrum, grid), emissionArea);
          const detectorWeightedIntensity = integrateSpectrum(multiplyArrays(collectedSpectrum, response), grid) * gatingFactor;

          const leakageContributions = excitationLeakageBySource.map((entry) => {
            const branchLeakage = entry.branches.get(branch.id);
            const preDetectorSpectrum = branchLeakage && Array.isArray(branchLeakage.spectrum)
              ? branchLeakage.spectrum
              : grid.map(() => 0);
            const collectedLeakageSpectrum = applyMask(preDetectorSpectrum, collectionMask);
            return {
              sourceLabel: entry.sourceLabel,
              sourceCenters: entry.sourceCenters,
              spectrum: collectedLeakageSpectrum,
              weightedIntensity: integrateSpectrum(multiplyArrays(collectedLeakageSpectrum, response), grid) * gatingFactor,
              throughput: safeRatio(integrateSpectrum(collectedLeakageSpectrum, grid), entry.sourceArea),
            };
          });
          const excitationLeakageSpectrum = leakageContributions.reduce(
            (sum, entry) => addArrays(sum, entry.spectrum),
            grid.map(() => 0)
          );
          const excitationLeakageWeightedIntensity = leakageContributions.reduce(
            (sum, entry) => sum + entry.weightedIntensity,
            0
          );
          const excitationLeakageThroughput = safeRatio(
            integrateSpectrum(excitationLeakageSpectrum, grid),
            totalExcitationAtSampleArea
          );
          const excitationLeakageWarningLevel = leakageWarningLevel(excitationLeakageThroughput);
          const excitationLeakageSourceLabels = leakageContributions
            .filter((entry) => entry.throughput >= 0.005)
            .map((entry) => entry.sourceLabel);
          const collectedArea = integrateSpectrum(collectedSpectrum, grid);
          const detectorId = detector.id || detector.terminal_id || detector.display_label || detector.name || 'detector';
          const pathKey = `${branch.id}::${detectorId}`;
          const pathLabel = `${branch.label} -> ${detector.display_label || detector.name || 'Detector'}`;

          pathSpectra.push({
            fluorophoreKey: fluorophore.key,
            fluorophoreName: fluorophore.name,
            detectorKey: detectorId,
            detectorLabel: detector.display_label || detector.name || 'Detector',
            detectorClass: detector.detector_class || detectorClass(detector.kind || detector.endpoint_type),
            endpointType: detector.endpoint_type || 'detector',
            pathKey,
            pathLabel,
            spectrum: collectedSpectrum,
            preDetectorSpectrum: branch.spectrum.slice(),
            collectionMask,
            detectorResponse: response,
            collectionMinNm: detectorCollectionBounds(detector).min,
            collectionMaxNm: detectorCollectionBounds(detector).max,
            excitationLeakageSpectrum,
            excitationLeakageWeightedIntensity,
            excitationLeakageThroughput,
            excitationLeakageWarningLevel,
            excitationLeakageSourceLabels,
            targetIds: Array.isArray(branch.targetIds) ? branch.targetIds.slice() : [],
          });
          results.push({
            fluorophoreKey: fluorophore.key,
            fluorophoreName: fluorophore.name,
            fluorophoreState: fluorophore.activeStateName || 'Default state',
            detectorKey: detectorId,
            detectorLabel: detector.display_label || detector.name || 'Detector',
            detectorClass: detector.detector_class || detectorClass(detector.kind || detector.endpoint_type),
            endpointType: detector.endpoint_type || 'detector',
            pathKey,
            pathLabel,
            excitationStrength,
            emissionPathThroughput,
            detectorWeightedIntensity,
            detectorEfficiencyFraction: safeRatio(detectorWeightedIntensity, theoreticalBestArea),
            gatingFactor,
            sted,
            excitationLeakageWeightedIntensity,
            excitationLeakageThroughput,
            excitationLeakageWarningLevel,
            excitationLeakageSourceLabels,
            benchmarkGeneratedEmission: emissionArea,
            benchmarkCollectedEmission: collectedArea,
            theoreticalBestCase: theoreticalBestArea,
            benchmarkFraction: safeRatio(collectedArea, theoreticalBestArea),
          });
        });
      });
    });

    const crosstalkMatrix = computeCrosstalkMatrix(results);

    const bestChannelByFluor = new Map();
    results.forEach((result) => {
      const current = bestChannelByFluor.get(result.fluorophoreKey);
      if (!current || (result.detectorWeightedIntensity || 0) > (current.detectorWeightedIntensity || 0)) {
        bestChannelByFluor.set(result.fluorophoreKey, result);
      }
    });

    // Flow VMR-149
    // Crosstalk is relative to the dye's own signal in its channel; a dye its
    // channel does not collect has no crosstalk figure (null), not a huge one.
    // Flow VMR-162
    const pairwiseCrosstalkForTargetRow = (targetRow) => {
      const targetSignal = (targetRow && targetRow.detectorWeightedIntensity) || 0;
      if (targetSignal <= 1e-6) return null;
      return results.reduce((sum, sourceRow) => {
        if (!sourceRow || sourceRow.fluorophoreKey === targetRow.fluorophoreKey) return sum;
        if (sourceRow.pathKey !== targetRow.pathKey) return sum;
        return sum + (((sourceRow.detectorWeightedIntensity || 0) / targetSignal) * 100);
      }, 0);
    };

    results.forEach((result) => {
      const totalPairwise = pairwiseCrosstalkForTargetRow(result);
      result.pairwiseCrosstalkPct = totalPairwise;
      result.crosstalkPct = totalPairwise;
      result.bleedThrough = totalPairwise === null ? 0 : ((result.detectorWeightedIntensity || 0) * totalPairwise) / 100;
    });

    results.forEach((result) => {
      const crosstalkPenalty = clamp(1 - ((result.pairwiseCrosstalkPct || 0) / 100), 0.1, 1);
      const leakPenalty = leakagePenalty(result.excitationLeakageThroughput || 0);
      const benchmarkFraction = result.benchmarkFraction || 0;
      result.recordedIntensity = result.detectorWeightedIntensity;
      result.relativePlanningScore = benchmarkFraction;
      result.planningScore = clamp(100 * benchmarkFraction * crosstalkPenalty * leakPenalty, 0, 100);
      result.correctnessScore = clamp(100 * benchmarkFraction * crosstalkPenalty * leakPenalty, 0, 100);
      result.detectorEfficiencyPct = (result.detectorEfficiencyFraction || 0) * 100;
      result.benchmarkPct = benchmarkFraction * 100;
      result.theoreticalBenchmarkPct = result.detectorEfficiencyPct;
      if (result.detectorWeightedIntensity <= 1e-6 || result.excitationStrength <= 0.02) {
        result.qualityLabel = 'blocked';
      } else if (benchmarkFraction >= 0.55 && result.excitationLeakageWarningLevel !== 'high' && (result.crosstalkPct || 0) < 20) {
        result.qualityLabel = 'good';
      } else if (benchmarkFraction >= 0.25 && result.excitationLeakageWarningLevel !== 'high') {
        result.qualityLabel = 'usable';
      } else {
        result.qualityLabel = 'poor';
      }
      result.laserLeakageLikely = result.excitationLeakageWarningLevel !== 'none';
      const leakingSources = (result.excitationLeakageSourceLabels || []).join(', ');
      if (result.excitationLeakageWarningLevel === 'high') {
        result.laserLeakageNote = `Selected excitation light is poorly rejected by this detection path${leakingSources ? ` (${leakingSources})` : ''}.`;
      } else if (result.excitationLeakageWarningLevel === 'moderate') {
        result.laserLeakageNote = `Some selected excitation light can leak into this detection path${leakingSources ? ` (${leakingSources})` : ''}.`;
      } else if (result.excitationLeakageWarningLevel === 'low') {
        result.laserLeakageNote = `Minor excitation-path leakage is possible${leakingSources ? ` (${leakingSources})` : ''}.`;
      } else {
        result.laserLeakageNote = '';
      }
    });

    return {
      grid,
      excitationAtSample,
      emittedSpectra,
      pathSpectra,
      selectedSources: selectedSources.map((source) => source.display_label || source.name || 'Source'),
      selectedDetectors: resolvedDetectors.map((detector) => detector.display_label || detector.name || 'Detector'),
      validSelection: selectionIsValid(normalizedInstrument.validPaths, selected.selectionMap || {}),
      results,
      crosstalkMatrix,
    };
  }

  return {
    normalizeRouteTags,

    routesFromObject,
    routeMatches,
    componentMatchesActiveRoute,
    detectorClass,
    normalizeMechanismList,
    normalizeSplitters,
    normalizeTerminals,
    normalizeInstrumentPayload,
    normalizeResultsShape,
    normalizeFPbaseSearchResults,
    normalizeTypeToken,
    collectSpectraContainers,
    extractSpectra,
    normalizeFPbaseSpectraResponse,
    normalizeFluorophoreDetail,
    setFluorophoreState,
    fluorophoreSpectra,
    normalizePoints,
    wavelengthGrid,
    wavelengthToRGB,
    spectrumToCSSColor,
    componentMask,
    executeSpectralOps,
    executeSingleSpectralOp,
    sourceCenters,
    sourceSpectrum,
    detectorResponse,
    detectorCollectionBounds,
    detectorCollectionMask,
    selectionIsValid,
    simulateInstrument,
    optimizeLightPath,
  };
});
