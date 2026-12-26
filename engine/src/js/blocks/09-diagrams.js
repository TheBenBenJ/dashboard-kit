const SCH_NS = 'http://www.w3.org/2000/svg';
let SCH_N = 0;
const SCH_KIND = {
  unit: 'Unité systemd',
  script: 'Script',
  door: 'Porte SSH (commande forcée)',
  mount: 'Montage rclone',
  remote: 'Remote rclone',
  model: 'Modèle d’IA',
  file: 'Fichier',
  service: 'Service',
  app: 'Application',
  device: 'Appareil',
  port: 'Port local',
};
const SCH_ICO = {
  unit: 'rk-horloge',
  script: 'clavier',
  door: 'sy-cle',
  mount: 'sy-disque',
  remote: 'cloud',
  model: 'sparkles',
  file: 'fichier',
  service: 'sy-reseau',
  app: 'telephone',
  device: 'tv',
  port: 'sy-reseau',
};
function diagramSvgEl(tag, at, { parent, text } = {}) {
  const element = document.createElementNS(SCH_NS, tag);
  for (const key in at) if (at[key] != null) element.setAttribute(key, at[key]);
  if (text != null) element.textContent = text;
  if (parent) parent.appendChild(element);
  return element;
}
function diagramTruncate(inputText, maxChars) {
  inputText = String(inputText || '');
  return inputText.length > maxChars ? inputText.slice(0, maxChars - 1) + '…' : inputText;
}
function diagramIcon(component) {
  if (SYS_ROUTINE_ICONS[component.entry || component.id])
    return SYS_ROUTINE_ICONS[component.entry || component.id];
  const labelText = (component.label + ' ' + (component.detail || '')).toLowerCase();
  const regexList = [
    [/chromecast/, 'rk-cast'],
    [/apple tv|\btv\b|télé/, 'tv'],
    [/voiture|peugeot|stellantis/, 'voiture'],
    [/homekit|app maison|hubaura/, 'maison'],
    [/gmail|imap|mail/, 'mail'],
    [/agenda|calendar/, 'agenda'],
    [/sheets|tableur/, 'rk-calcul'],
    [/tasks|tâches/, 'checks'],
    [/ntfy|notif/, 'rk-tel'],
    [/github|branche|\bci\b/, 'clavier'],
    [/drive|icloud|rclone/, 'cloud'],
    [/raccourci|siri/, 'telephone'],
  ];
  for (let i = 0; i < regexList.length; i++)
    if (regexList[i][0].test(labelText)) return regexList[i][1];
  return SCH_ICO[component.kind] || 'activite';
}
function diagramLogo(component) {
  return component.host === 'anthropic' ||
    (/claude/i.test(component.label || '') && component.kind === 'model')
    ? 'claude.ai'
    : null;
}
function diagramImage(parent, { x: imageX, y: imageY, size, icon, logo }) {
  if (logo) {
    diagramSvgEl(
      'image',
      {
        x: imageX,
        y: imageY,
        width: size,
        height: size,
        href: rkRenderBrandIcon(logo),
        preserveAspectRatio: 'xMidYMid meet',
      },
      { parent }
    );
    return;
  }
  const { viewBox, className, markup } = getIconBody(icon);
  const iconGroup = diagramSvgEl(
    'svg',
    { x: imageX, y: imageY, width: size, height: size, viewBox, class: className },
    { parent }
  );
  iconGroup.innerHTML = markup;
}
function diagramTone(serviceEntry) {
  if (!serviceEntry) return '';
  const badge = sysLabelBadge(serviceEntry).tone;
  return badge === 'rouge'
    ? 'echec'
    : badge === 'ambre'
      ? 'alerte'
      : badge === 'bleu'
        ? 'cours'
        : badge === 'vert'
          ? 'ok'
          : '';
}
const SCH_PASSIVE_KINDS = {
  file: 1,
  service: 1,
  device: 1,
  mount: 1,
  remote: 1,
  port: 1,
  model: 1,
  door: 1,
};
const SCH_K = {
  NW: 208,
  NH: 68,
  PAD: 12,
  SP: 14,
  SPN: 64,
  SPMIN: 11,
  GN: 26,
  GNV: 16,
  GVV: 10,
  LH: 18,
  LM: 6,
  LMC: 11,
  TS: 9,
  SAT: 40,
  M: 18,
};
function diagramMode(edge, modeFrom, modeTo) {
  if (edge.mode) return edge.mode;
  const labelLower = String(edge.label || '').toLowerCase();
  if (modeFrom && modeFrom.kind === 'unit' && modeTo && modeTo.kind === 'script') return 'run';
  if (modeTo && (modeTo.kind === 'model' || modeTo.id === 'port-11234')) return 'call';
  return /\b(lit|lire|relit|lecture|get|fetch)\b/.test(labelLower) ? 'read' : 'write';
}
function diagramProtocol(edge) {
  if (edge.proto) return edge.proto;
  const edgeLabel = String(edge.label || '');
  const separatorIndex = edgeLabel.indexOf(' : ');
  return diagramTruncate(
    separatorIndex > 0 ? edgeLabel.slice(0, separatorIndex) : edgeLabel,
    SCH_PROTOCOL_MAX_CHARS
  );
}
function diagramComponents(keys, succ) {
  const idx = {};
  const low = {};
  const stack = [];
  const onStack = {};
  let visitOrder = 0;
  const result = [];
  function visite(nodeKey) {
    idx[nodeKey] = low[nodeKey] = visitOrder++;
    stack.push(nodeKey);
    onStack[nodeKey] = 1;
    (succ[nodeKey] || []).forEach((neighborKey) => {
      if (idx[neighborKey] == null) {
        visite(neighborKey);
        low[nodeKey] = Math.min(low[nodeKey], low[neighborKey]);
      } else if (onStack[neighborKey]) low[nodeKey] = Math.min(low[nodeKey], idx[neighborKey]);
    });
    if (low[nodeKey] === idx[nodeKey]) {
      const componentList = [];
      let poppedKey;
      do {
        poppedKey = stack.pop();
        onStack[poppedKey] = 0;
        componentList.push(poppedKey);
      } while (poppedKey !== nodeKey);
      result.push(componentList);
    }
  }
  keys.forEach((rootKey) => {
    if (idx[rootKey] == null) visite(rootKey);
  });
  return result;
}
const SCH_GRAPH_MAX_STORE_SPLITS = 8;
function diagramGraphArcs(routineData) {
  const nodes = {};
  const keys = [];
  const arcs = [];
  const parallel = {};
  routineData.comps.forEach((compEntry) => {
    nodes[compEntry.id] = { k: compEntry.id, id: compEntry.id, c: compEntry };
    keys.push(compEntry.id);
  });
  routineData.edges.forEach((edgeEntry) => {
    const from = nodes[edgeEntry.from];
    const to = nodes[edgeEntry.to];
    if (!from || !to || from === to) return;
    const mode = diagramMode(edgeEntry, from.c, to.c);
    const tail = mode === 'read' ? to.k : from.k;
    const head = mode === 'read' ? from.k : to.k;
    const key = tail + '>' + head + '>' + mode;
    if (parallel[key]) parallel[key].es.push(edgeEntry);
    else {
      parallel[key] = { t: tail, h: head, m: mode, es: [edgeEntry], rev: false };
      arcs.push(parallel[key]);
    }
  });
  return { N: nodes, keys, arcs };
}
function diagramGraphSuccessors(arcs) {
  const successors = {};
  arcs.forEach((arcItem) => {
    (successors[arcItem.t] = successors[arcItem.t] || []).push(arcItem.h);
  });
  return successors;
}
function diagramGraphBackArcTails(keys, arcs, successors) {
  const seen = {};
  const inProgress = {};
  const tails = {};
  const roots = keys.filter((key) => !arcs.some((arcFilter) => arcFilter.h === key)).concat(keys);
  const walk = (walkKey) => {
    seen[walkKey] = inProgress[walkKey] = 1;
    (successors[walkKey] || []).forEach((walkNeighbor) => {
      if (inProgress[walkNeighbor]) tails[walkKey] = 1;
      else if (!seen[walkNeighbor]) walk(walkNeighbor);
    });
    inProgress[walkKey] = 0;
  };
  roots.forEach((key) => {
    if (!seen[key]) walk(key);
  });
  return tails;
}
function diagramGraphSplitStore(nodes, keys, arcs) {
  const successors = diagramGraphSuccessors(arcs);
  const cycle = diagramComponents(keys, successors).filter((cycleList) => cycleList.length > 1)[0];
  if (!cycle) return false;
  const inCycle = {};
  cycle.forEach((key) => {
    inCycle[key] = 1;
  });
  const candidates = cycle.filter((key) => {
    const compObj = nodes[key].c;
    return (
      SCH_PASSIVE_KINDS[compObj.kind] &&
      !nodes[key].double &&
      arcs.some((incomingArc) => incomingArc.h === key && inCycle[incomingArc.t]) &&
      arcs.some((outgoingArc) => outgoingArc.t === key && inCycle[outgoingArc.h])
    );
  });
  if (!candidates.length) return false;
  const tails = diagramGraphBackArcTails(keys, arcs, successors);
  const score = (key) => {
    const compScore = nodes[key].c;
    const outside = compScore.host !== 'server' && compScore.kind !== 'door';
    const mutual = arcs.some(
      (tailArc) =>
        tailArc.t === key &&
        arcs.some((returnArc) => returnArc.h === key && returnArc.t === tailArc.h)
    );
    return (outside ? 4 : 0) + (mutual ? 2 : 0) + (tails[key] ? 1 : 0);
  };
  candidates.sort(
    (candidateA, candidateB) =>
      score(candidateB) - score(candidateA) || keys.indexOf(candidateA) - keys.indexOf(candidateB)
  );
  const store = candidates[0];
  const source = store + '#s';
  nodes[source] = { k: source, id: nodes[store].id, c: nodes[store].c, src: true, double: true };
  nodes[store].dst = true;
  nodes[store].double = true;
  keys.splice(keys.indexOf(store), 0, source);
  arcs.forEach((arcRetarget) => {
    if (arcRetarget.t === store && inCycle[arcRetarget.h]) arcRetarget.t = source;
    else if (arcRetarget.h === store && !inCycle[arcRetarget.t]) arcRetarget.h = source;
  });
  return true;
}
function diagramGraphReverseCycles(keys, arcs) {
  const seen = {};
  const onStack = {};
  const back = [];
  const walk = (outerWalkKey) => {
    seen[outerWalkKey] = onStack[outerWalkKey] = 1;
    arcs.forEach((walkedArc) => {
      if (walkedArc.t !== outerWalkKey || walkedArc.rev) return;
      if (onStack[walkedArc.h]) back.push(walkedArc);
      else if (!seen[walkedArc.h]) walk(walkedArc.h);
    });
    onStack[outerWalkKey] = 0;
  };
  keys
    .filter((key) => !arcs.some((rootFilter) => rootFilter.h === key))
    .concat(keys)
    .forEach((key) => {
      if (!seen[key]) walk(key);
    });
  back.forEach((backArc) => {
    const tail = backArc.t;
    backArc.t = backArc.h;
    backArc.h = tail;
    backArc.rev = true;
  });
}
function diagramBuildGraph(routine) {
  const { N: nodes, keys, arcs } = diagramGraphArcs(routine);
  for (let round = 0; round < SCH_GRAPH_MAX_STORE_SPLITS; round++) {
    if (!diagramGraphSplitStore(nodes, keys, arcs)) break;
  }
  diagramGraphReverseCycles(keys, arcs);
  return {
    N: nodes,
    nodeKeys: keys,
    arcs: arcs,
  };
}
const SCH_RANK_LEAF_MIN_STAGES = 4;
const SCH_ORDER_MAX_SWEEPS = 10;
function diagramRankAdjacency(keys, arcs) {
  const incoming = {};
  const outgoing = {};
  keys.forEach((key) => {
    incoming[key] = [];
    outgoing[key] = [];
  });
  arcs.forEach((arcOutgoing) => {
    outgoing[arcOutgoing.t].push(arcOutgoing);
    incoming[arcOutgoing.h].push(arcOutgoing);
  });
  return { incoming, outgoing };
}
function diagramRankTopology(keys, incoming, outgoing) {
  const degree = {};
  const queue = [];
  const topo = [];
  keys.forEach((key) => {
    degree[key] = incoming[key].length;
    if (!degree[key]) queue.push(key);
  });
  while (queue.length) {
    const queueNode = queue.shift();
    topo.push(queueNode);
    outgoing[queueNode].forEach((outArc) => {
      if (--degree[outArc.h] === 0) queue.push(outArc.h);
    });
  }
  return topo;
}
function diagramRankLongestPath(topo, incoming, outgoing) {
  const rg = {};
  topo.forEach((key) => {
    rg[key] = incoming[key].reduce((maxRank, inArc) => Math.max(maxRank, rg[inArc.t] + 1), 0);
  });
  topo
    .slice()
    .reverse()
    .forEach((key) => {
      if (!incoming[key].length && outgoing[key].length)
        rg[key] =
          Math.min.apply(
            null,
            outgoing[key].map((mapArc) => rg[mapArc.h])
          ) - 1;
    });
  const lowest = Math.min.apply(
    null,
    topo.map((key) => rg[key])
  );
  topo.forEach((key) => {
    rg[key] -= lowest;
  });
  return rg;
}
function diagramRankFoldStage(ranking, stage, head) {
  const { topo, rg, incoming, outgoing, sat } = ranking;
  const ks = topo.filter((key) => rg[key] === stage);
  const qualifies = (key) => {
    const list = head ? outgoing[key] : incoming[key];
    const partner = list.length === 1 ? (head ? list[0].h : list[0].t) : null;
    return (
      partner &&
      (head
        ? !incoming[key].length && incoming[partner].length === 1
        : !outgoing[key].length && outgoing[partner].length === 1) &&
      !sat[partner]
    );
  };
  if (!ks.length || !ks.every(qualifies)) return false;
  ks.forEach((key) => {
    const partner = head ? outgoing[key][0].h : incoming[key][0].t;
    sat[key] = { p: partner, haut: head };
    rg[key] = rg[partner];
  });
  return true;
}
function diagramAssignRanks(graph, options) {
  const keys = graph.nodeKeys;
  const { incoming, outgoing } = diagramRankAdjacency(keys, graph.arcs);
  const topo = diagramRankTopology(keys, incoming, outgoing);
  const rg = diagramRankLongestPath(topo, incoming, outgoing);
  let maxStage = Math.max.apply(null, topo.map((key) => rg[key]).concat([0]));
  const sat = {};
  if (!options.etroit && maxStage >= SCH_RANK_LEAF_MIN_STAGES) {
    const ranking = { topo, rg, incoming, outgoing, sat };
    if (diagramRankFoldStage(ranking, maxStage, false)) maxStage--;
    if (diagramRankFoldStage(ranking, 0, true)) {
      topo.forEach((key) => {
        rg[key]--;
      });
      maxStage--;
    }
  }
  graph.ent = incoming;
  graph.sor = outgoing;
  graph.topo = topo;
  graph.sat = sat;
  graph.rg = rg;
  graph.R = maxStage;
}
function diagramLayerRank(graph, key) {
  return graph.V[key] ? +key.split('.')[1] : graph.rg[key];
}
function diagramLayerPositions(columns) {
  const positions = {};
  columns.forEach((col) => {
    col.forEach((key, i) => {
      positions[key] = i;
    });
  });
  return positions;
}
function diagramLayerCrossings(graph) {
  const positions = diagramLayerPositions(graph.L);
  let count = 0;
  for (let layerIndex = 0; layerIndex < graph.L.length - 1; layerIndex++) {
    const segs = graph.seg.filter(
      (segmentList) => diagramLayerRank(graph, segmentList.t) === layerIndex
    );
    for (let i = 0; i < segs.length; i++)
      for (let j = i + 1; j < segs.length; j++) {
        const segI = segs[i];
        const segJ = segs[j];
        if ((positions[segI.t] - positions[segJ.t]) * (positions[segI.h] - positions[segJ.h]) < 0)
          count++;
      }
  }
  return count;
}
function diagramLayerSweep(graph, { up, dn, descending }) {
  const columns = graph.L;
  const positions = diagramLayerPositions(columns);
  for (
    let sweepLayer = descending ? 1 : columns.length - 2;
    descending ? sweepLayer < columns.length : sweepLayer >= 0;
    sweepLayer += descending ? 1 : -1
  ) {
    const neighbours = descending ? up : dn;
    const barycentre = {};
    columns[sweepLayer].forEach((key, i) => {
      const faced = (neighbours[key] || []).filter(
        (prevNode) =>
          diagramLayerRank(graph, prevNode) === (descending ? sweepLayer - 1 : sweepLayer + 1)
      );
      barycentre[key] = faced.length
        ? faced.reduce((barySum, baryNode) => barySum + positions[baryNode], 0) / faced.length
        : i;
    });
    const before = columns[sweepLayer].slice();
    columns[sweepLayer].sort(
      (compareA, compareB) =>
        barycentre[compareA] - barycentre[compareB] ||
        before.indexOf(compareA) - before.indexOf(compareB)
    );
    columns[sweepLayer].forEach((key, i) => {
      positions[key] = i;
    });
  }
}
function diagramLayerSegments(graph) {
  const { rg, sat } = graph;
  const columns = [];
  const seg = [];
  const virtuals = {};
  for (let stageIndex = 0; stageIndex <= graph.R; stageIndex++) columns.push([]);
  graph.topo.forEach((key) => {
    if (!sat[key]) columns[rg[key]].push(key);
  });
  graph.arcs.forEach((rankArc, i) => {
    if (
      (sat[rankArc.t] && sat[rankArc.t].p === rankArc.h) ||
      (sat[rankArc.h] && sat[rankArc.h].p === rankArc.t)
    ) {
      rankArc.sat = true;
      return;
    }
    let prev = rankArc.t;
    const ch = [rankArc.t];
    for (let virtStage = rg[rankArc.t] + 1; virtStage < rg[rankArc.h]; virtStage++) {
      const virtKey = '~' + i + '.' + virtStage;
      virtuals[virtKey] = { k: virtKey, virt: true, arc: rankArc };
      columns[virtStage].push(virtKey);
      ch.push(virtKey);
      seg.push({ a: rankArc, t: prev, h: virtKey });
      prev = virtKey;
    }
    ch.push(rankArc.h);
    seg.push({ a: rankArc, t: prev, h: rankArc.h });
    rankArc.ch = ch;
  });
  graph.V = virtuals;
  graph.L = columns;
  graph.seg = seg;
}
function diagramOrderLayers(graph, options) {
  diagramLayerSegments(graph);
  const up = {};
  const dn = {};
  graph.seg.forEach((rankSegment) => {
    (dn[rankSegment.t] = dn[rankSegment.t] || []).push(rankSegment.h);
    (up[rankSegment.h] = up[rankSegment.h] || []).push(rankSegment.t);
  });
  graph.rg2 = (key) => diagramLayerRank(graph, key);
  let best = graph.L.map((col) => col.slice());
  let fewest = diagramLayerCrossings(graph);
  for (let it = 0; it < SCH_ORDER_MAX_SWEEPS && fewest > 0; it++) {
    diagramLayerSweep(graph, { up, dn, descending: it % 2 === 0 });
    const count = diagramLayerCrossings(graph);
    if (count < fewest) {
      fewest = count;
      best = graph.L.map((col) => col.slice());
    }
  }
  graph.L = best;
  graph.crossings = fewest;
  graph.up = up;
  graph.dn = dn;
}
function diagramIsNarrow(graph, options) {
  const colThreshold = (graph.C = 1);
  const rg = graph.rg;
  const offset = {};
  graph.L.forEach((colEntry, colRank) => {
    const actual = colEntry.filter((key) => !graph.V[key]);
    if (actual.length <= colThreshold) return;
    const cle = (key) => (graph.ent[key].length ? 0 : 2) + (graph.sor[key].length ? 0 : -1);
    actual.sort(
      (sortA, sortB) => cle(sortA) - cle(sortB) || colEntry.indexOf(sortA) - colEntry.indexOf(sortB)
    );
    actual.forEach((key, i) => {
      offset[key] = Math.floor(i / colThreshold);
    });
    offset['#' + colRank] = Math.ceil(actual.length / colThreshold) - 1;
  });
  const base = [];
  let cum = 0;
  graph.L.forEach((rankCol, rankColIdx) => {
    base[rankColIdx] = cum;
    cum += 1 + (offset['#' + rankColIdx] || 0);
  });
  graph.topo.forEach((key) => {
    rg[key] = base[rg[key]] + (offset[key] || 0);
  });
  graph.R = cum - 1;
}
function diagramPoolAdjacentViolators(desiredPos, weightList, spacingList) {
  const posCount = desiredPos.length;
  const off = [0];
  const bl = [];
  for (let i = 1; i < posCount; i++) off[i] = off[i - 1] + spacingList[i - 1];
  for (let i = 0; i < posCount; i++) {
    bl.push({ v: desiredPos[i] - off[i], w: weightList[i], a: i, b: i });
    while (bl.length > 1) {
      const blockB = bl[bl.length - 1];
      const blockA = bl[bl.length - 2];
      if (blockA.v <= blockB.v) break;
      blockA.v = (blockA.v * blockA.w + blockB.v * blockB.w) / (blockA.w + blockB.w);
      blockA.w += blockB.w;
      blockA.b = blockB.b;
      bl.pop();
    }
  }
  const positionArray = [];
  bl.forEach((blockEntry) => {
    for (let j = blockEntry.a; j <= blockEntry.b; j++) positionArray[j] = blockEntry.v + off[j];
  });
  return positionArray;
}
const SCH_LAYOUT_SWEEP_ROUNDS = 6;
const SCH_LAYOUT_PORT_CLASH_PX = 9;
const SCH_LAYOUT_PORT_NUDGE_PX = 10;
const SCH_LAYOUT_NUDGE_ROUNDS = 3;
const SCH_LAYOUT_LABEL_PAD_PX = 12;
const SCH_LAYOUT_ZONE_MARGIN_PX = 3;
const SCH_LAYOUT_STRAIGHT_PX = 0.5;
const SCH_LAYOUT_JOG_LINK_PX = 16;
const SCH_LAYOUT_COLUMN_MIN_PX = 168;
const SCH_LAYOUT_COLUMN_MAX_PX = 252;
const SCH_LAYOUT_FIRST_TRACK_PX = 10;
const SCH_LAYOUT_GAP_MIN_NARROW_PX = 30;
const SCH_LAYOUT_GAP_MIN_WIDE_PX = 36;
const SCH_LAYOUT_FREE_LABEL_STEP_PX = 4;
const SCH_LAYOUT_WIDE_VERTICAL_PENALTY_PX = 40;
const SCH_LAYOUT_OBSTACLE_LEAD_PX = 12;
const SCH_LAYOUT_OBSTACLE_MARGIN_PX = 3;
const SCH_LAYOUT_WEIGHT_VIRTUAL = 2;
const SCH_LAYOUT_WEIGHT_FREE = 0.2;
const SCH_LAYOUT_LANE_COUNT_COST = 0.01;
const SCH_LAYOUT_LANE_NESTED_COST = 1;
const SCH_LAYOUT_LANE_CROSSING_COST = 10;
function diagramLayoutContext(graph, options) {
  const layoutState = {
    G: graph,
    o: options,
    K: SCH_K,
    narrow: !!options.etroit,
    N: graph.N,
    V: graph.V,
    L: graph.L,
    sat: graph.sat,
    up: graph.up,
    dn: graph.dn,
    measure: options.mesure,
    ext: {},
    centres: {},
    ports: {},
    satByAnchor: {},
    label: [],
    zone: {},
    rows: {},
  };
  Object.keys(layoutState.sat).forEach((key) => {
    layoutState.satByAnchor[layoutState.sat[key].p] = key;
  });
  diagramLayoutSizes(layoutState);
  return layoutState;
}
function diagramLayoutSizes(layoutState) {
  const { G: graph, K: metrics, o: options, narrow } = layoutState;
  const inCount = {};
  const outCount = {};
  graph.seg.forEach((sgItem) => {
    outCount[sgItem.t] = (outCount[sgItem.t] || 0) + 1;
    inCount[sgItem.h] = (inCount[sgItem.h] || 0) + 1;
  });
  layoutState.thickness = narrow ? options.nh : options.labelBoxWidth || metrics.NW;
  layoutState.baseExtent = narrow ? options.nw : metrics.NH;
  Object.keys(layoutState.N).forEach((key) => {
    const portCount = Math.max(inCount[key] || 0, outCount[key] || 0);
    layoutState.ext[key] = narrow
      ? layoutState.baseExtent
      : Math.max(layoutState.baseExtent, (portCount - 1) * metrics.SPMIN + 2 * metrics.PAD);
  });
}
function diagramLayoutExtent(layoutState, key) {
  if (layoutState.V[key]) return 0;
  const satelliteOfAnchor = layoutState.satByAnchor[key];
  return satelliteOfAnchor
    ? layoutState.ext[key] + layoutState.K.SAT + layoutState.ext[satelliteOfAnchor]
    : layoutState.ext[key];
}
function diagramLayoutShift(layoutState, key) {
  const satelliteOfAnchor = layoutState.satByAnchor[key];
  if (!satelliteOfAnchor) return 0;
  const total = diagramLayoutExtent(layoutState, key);
  const above = layoutState.sat[satelliteOfAnchor].haut;
  return above ? -(total / 2 - layoutState.ext[key] / 2) : total / 2 - layoutState.ext[key] / 2;
}
function diagramLayoutSpacing(layoutState, anchorA, anchorB) {
  const virtualA = !!layoutState.V[anchorA];
  const virtualB = !!layoutState.V[anchorB];
  const metrics = layoutState.K;
  return virtualA && virtualB ? metrics.GVV : virtualA || virtualB ? metrics.GNV : metrics.GN;
}
function diagramLayoutStack(layoutState) {
  layoutState.L.forEach((col) => {
    let layerY = 0;
    col.forEach((key, i) => {
      if (i) {
        const previous = col[i - 1];
        layerY +=
          diagramLayoutExtent(layoutState, previous) / 2 +
          diagramLayoutSpacing(layoutState, previous, key) +
          diagramLayoutExtent(layoutState, key) / 2;
      }
      layoutState.centres[key] = layerY - diagramLayoutShift(layoutState, key);
    });
  });
}
function diagramLayoutLean(layoutState, key, other) {
  const limit = layoutState.ext[key] / 2 - layoutState.K.PAD;
  return Math.max(
    -limit,
    Math.min(limit, (layoutState.centres[other] - layoutState.centres[key]) / 2)
  );
}
function diagramLayoutPortSpacing(layoutState, key, count) {
  if (count < 2) return 0;
  return Math.min(
    layoutState.narrow ? layoutState.K.SPN : layoutState.K.SP,
    (layoutState.ext[key] - 2 * layoutState.K.PAD) / (count - 1)
  );
}
function diagramLayoutPortOf(layoutState, { key, other, entering }) {
  const list = entering ? layoutState.up[key] || [] : layoutState.dn[key] || [];
  const centres = layoutState.centres;
  if (layoutState.V[key]) return centres[key];
  if (list.length < 2) return centres[key] + diagramLayoutLean(layoutState, key, other);
  const sorted = list
    .slice()
    .sort((sortItemA, sortItemB) => centres[sortItemA] - centres[sortItemB]);
  const otherIndex = sorted.indexOf(other);
  const sortedCount = sorted.length;
  return (
    centres[key] +
    (otherIndex - (sortedCount - 1) / 2) * diagramLayoutPortSpacing(layoutState, key, sortedCount)
  );
}
function diagramLayoutFacedPorts(layoutState, { key, descending, both }) {
  const faced = [];
  const own = [];
  if (descending || both)
    (layoutState.up[key] || []).forEach((upNode) => {
      faced.push(diagramLayoutPortOf(layoutState, { key: upNode, other: key, entering: false }));
      own.push(
        diagramLayoutPortOf(layoutState, { key, other: upNode, entering: true }) -
          layoutState.centres[key]
      );
    });
  if (!descending || both)
    (layoutState.dn[key] || []).forEach((dnNode) => {
      faced.push(diagramLayoutPortOf(layoutState, { key: dnNode, other: key, entering: true }));
      own.push(
        diagramLayoutPortOf(layoutState, { key, other: dnNode, entering: false }) -
          layoutState.centres[key]
      );
    });
  return { faced, own };
}
function diagramLayoutSweep(layoutState, descending, both) {
  const { L: columns, V: virtuals, centres } = layoutState;
  for (let ri = 0; ri < columns.length; ri++) {
    const reversedRankIdx = descending ? ri : columns.length - 1 - ri;
    const col = columns[reversedRankIdx];
    if (!col.length) continue;
    const targets = [];
    const weights = [];
    const spacings = [];
    col.forEach((key, i) => {
      const { faced, own } = diagramLayoutFacedPorts(layoutState, { key, descending, both });
      const target = faced.length
        ? faced.reduce((sum, facedValue, j) => sum + facedValue - own[j], 0) / faced.length
        : centres[key];
      targets.push(target + diagramLayoutShift(layoutState, key));
      weights.push(
        virtuals[key] ? SCH_LAYOUT_WEIGHT_VIRTUAL : faced.length ? 1 : SCH_LAYOUT_WEIGHT_FREE
      );
      if (i) {
        spacings.push(
          diagramLayoutExtent(layoutState, col[i - 1]) / 2 +
            diagramLayoutSpacing(layoutState, col[i - 1], key) +
            diagramLayoutExtent(layoutState, key) / 2
        );
      }
    });
    const placed = diagramPoolAdjacentViolators(targets, weights, spacings);
    col.forEach((key, i) => {
      centres[key] = placed[i] - diagramLayoutShift(layoutState, key);
    });
  }
}
function diagramLayoutAssignGutter(layoutState, sides, item) {
  let best = null;
  ['left', 'right'].forEach((side) => {
    let cost = sides[side].length * SCH_LAYOUT_LANE_COUNT_COST;
    sides[side].forEach((other) => {
      if (other.r1 <= item.r0 || item.r1 <= other.r0) return;
      cost +=
        other.r0 >= item.r0 && other.r1 <= item.r1
          ? SCH_LAYOUT_LANE_NESTED_COST
          : SCH_LAYOUT_LANE_CROSSING_COST;
    });
    if (!best || cost < best.cost) best = { cost: cost, side: side };
  });
  const lane = sides[best.side];
  item.t = 0;
  lane.forEach((other) => {
    if (!(other.r1 <= item.r0 || item.r1 <= other.r0)) item.t = Math.max(item.t, other.t + 1);
  });
  lane.push(item);
  item.a.ch.slice(1, -1).forEach((key) => {
    layoutState.centres[key] =
      (best.side === 'left' ? -1 : 1) *
      (layoutState.baseExtent / 2 + layoutState.K.GNV + item.t * layoutState.K.GVV);
  });
}
function diagramLayoutSingleAxis(layoutState) {
  const { G: graph, V: virtuals, centres } = layoutState;
  const sides = { left: [], right: [] };
  Object.keys(centres).forEach((key) => {
    if (!virtuals[key]) centres[key] = 0;
  });
  graph.arcs
    .filter((arcFilterName) => arcFilterName.ch && arcFilterName.ch.length > 2)
    .map((arcMapResult) => ({
      a: arcMapResult,
      r0: graph.rg[arcMapResult.t],
      r1: graph.rg[arcMapResult.h],
    }))
    .sort(
      (arcSortA, arcSortB) =>
        arcSortA.r1 - arcSortA.r0 - (arcSortB.r1 - arcSortB.r0) || arcSortA.r0 - arcSortB.r0
    )
    .forEach((item) => {
      diagramLayoutAssignGutter(layoutState, sides, item);
    });
}
function diagramLayoutRefine(layoutState) {
  if (layoutState.narrow && layoutState.G.C === 1) {
    diagramLayoutSingleAxis(layoutState);
    return;
  }
  for (let it = 0; it < SCH_LAYOUT_SWEEP_ROUNDS; it++) {
    diagramLayoutSweep(layoutState, true, false);
    diagramLayoutSweep(layoutState, false, false);
  }
  diagramLayoutSweep(layoutState, true, true);
  diagramLayoutSweep(layoutState, false, true);
}
function diagramLayoutNodePorts(layoutState, key) {
  const { centres } = layoutState;
  ['in', 'out'].forEach((side) => {
    const list = side === 'in' ? layoutState.up[key] || [] : layoutState.dn[key] || [];
    const sorted = list
      .slice()
      .sort((sortEntryA, sortEntryB) => centres[sortEntryA] - centres[sortEntryB]);
    const sideCount = sorted.length;
    const spacing = diagramLayoutPortSpacing(layoutState, key, sideCount);
    sorted.forEach((sortedItem, i) => {
      layoutState.ports[key + (side === 'in' ? '<' : '>') + sortedItem] = layoutState.V[key]
        ? centres[key]
        : sideCount === 1
          ? centres[key] + diagramLayoutLean(layoutState, key, sortedItem)
          : centres[key] + (i - (sideCount - 1) / 2) * spacing;
    });
  });
}
function diagramLayoutNudgePair(layoutState, pairA, pairB) {
  const { G: graph, ports, V: virtuals, centres, ext, K: metrics } = layoutState;
  if (pairA.a === pairB.a || graph.rg2(pairA.t) !== graph.rg2(pairB.t)) return false;
  const valueA = ports[pairA.t + '>' + pairA.h];
  const valueB = ports[pairB.h + '<' + pairB.t];
  if (Math.abs(valueA - valueB) >= SCH_LAYOUT_PORT_CLASH_PX) return false;
  const sides = [
    {
      node: pairB.h,
      suffix: '<' + pairB.t,
      own: valueA,
      other: valueB,
      neighbours: layoutState.up,
    },
    {
      node: pairA.t,
      suffix: '>' + pairA.h,
      own: valueB,
      other: valueA,
      neighbours: layoutState.dn,
    },
  ];
  let moved = false;
  sides.some(({ node, suffix, own, other, neighbours }) => {
    if (virtuals[node] || (neighbours[node] || []).length !== 1) return false;
    const limit = ext[node] / 2 - metrics.PAD;
    const nudge = SCH_LAYOUT_PORT_NUDGE_PX;
    return [other >= own ? nudge : -nudge, other >= own ? -nudge : nudge].some((delta) => {
      const value = own + delta;
      if (Math.abs(value - centres[node]) > limit) return false;
      ports[node + suffix] = value;
      moved = true;
      return true;
    });
  });
  return moved;
}
function diagramLayoutPorts(layoutState) {
  Object.keys(layoutState.centres).forEach((key) => {
    diagramLayoutNodePorts(layoutState, key);
  });
  for (let round = 0; round < SCH_LAYOUT_NUDGE_ROUNDS; round++) {
    let moved = false;
    layoutState.G.seg.forEach((firstSegment) => {
      layoutState.G.seg.forEach((secondSegment) => {
        if (diagramLayoutNudgePair(layoutState, firstSegment, secondSegment)) moved = true;
      });
    });
    if (!moved) break;
  }
}
function diagramLayoutSegmentPort(layoutState, seg, tip) {
  return layoutState.ports[tip === 't' ? seg.t + '>' + seg.h : seg.h + '<' + seg.t];
}
function diagramLayoutArcText(arcText) {
  return arcText.es
    .map((arcProto) => diagramProtocol(arcProto))
    .filter((protocolName, i, protocolNames) => protocolNames.indexOf(protocolName) === i)
    .join(' · ');
}
function diagramLayoutOverlapsZone(taken, zoneV, zoneH) {
  const margin = SCH_LAYOUT_ZONE_MARGIN_PX;
  return (
    zoneV - zoneH / 2 < taken.v + taken.h / 2 + margin &&
    zoneV + zoneH / 2 > taken.v - taken.h / 2 - margin
  );
}
function diagramLayoutSegmentRows(layoutState) {
  const { rows } = layoutState;
  layoutState.G.seg.forEach((rowSegment) => {
    const rowRank = layoutState.G.rg2(rowSegment.t);
    const v1 = diagramLayoutSegmentPort(layoutState, rowSegment, 't');
    const v2 = diagramLayoutSegmentPort(layoutState, rowSegment, 'h');
    (rows['A' + rowRank] = rows['A' + rowRank] || []).push([v1, rowSegment.a]);
    (rows['C' + rowRank] = rows['C' + rowRank] || []).push([v2, rowSegment.a]);
    rowSegment.v1 = v1;
    rowSegment.v2 = v2;
    rowSegment.r = rowRank;
  });
}
function diagramLayoutLabelSizes(layoutState) {
  layoutState.arcsD = layoutState.G.arcs.filter((directArc) => !directArc.sat);
  layoutState.arcsD.forEach((arcItem) => {
    const text = diagramLayoutArcText(arcItem);
    const labelWidth = Math.ceil(layoutState.measure(text)) + SCH_LAYOUT_LABEL_PAD_PX;
    arcItem.txt = text;
    arcItem.labelBoxWidth = labelWidth;
    arcItem.labelExtentU = layoutState.narrow ? layoutState.K.LH : labelWidth;
    arcItem.labelExtentV = layoutState.narrow ? labelWidth : layoutState.K.LH;
  });
}
function diagramLayoutSlotFree(layoutState, { zoneKey, v: slotV, height, arc }) {
  const taken = layoutState.zone[zoneKey] || [];
  if (taken.some((takenSlot) => diagramLayoutOverlapsZone(takenSlot, slotV, height))) return false;
  return !(layoutState.rows[zoneKey] || []).some(
    (xFilter) =>
      xFilter[1] !== arc &&
      xFilter[0] > slotV - height / 2 - 2 &&
      xFilter[0] < slotV + height / 2 + 2
  );
}
function diagramLayoutColumnSlotFree(layoutState, { rank, v: slotRankV, height, arc }) {
  const { V: virtuals, centres } = layoutState;
  const blocked = layoutState.L[rank].some((key) => {
    if (virtuals[key])
      return virtuals[key].arc !== arc && Math.abs(centres[key] - slotRankV) < height / 2 + 3;
    const half = diagramLayoutExtent(layoutState, key) / 2;
    const centre = centres[key] + diagramLayoutShift(layoutState, key);
    return (
      slotRankV + height / 2 + 4 > centre - half - 11 && slotRankV - height / 2 - 4 < centre + half
    );
  });
  if (blocked) return false;
  return !(layoutState.zone['V' + rank] || []).some((takenZone) =>
    diagramLayoutOverlapsZone(takenZone, slotRankV, height)
  );
}
function diagramLayoutLabelCandidates(layoutState, labelArc) {
  const { G: graph, up, dn, centres } = layoutState;
  const segs = graph.seg.filter((arcSegs) => arcSegs.a === labelArc);
  const first = segs[0];
  const last = segs[segs.length - 1];
  const outCount = (dn[labelArc.t] || []).length;
  const inCount = (up[labelArc.h] || []).length;
  const candidates = [];
  candidates.push({ z: 'A' + first.r, v: first.v1, cost: outCount > 1 ? 2 + outCount : 0 });
  candidates.push({ z: 'C' + last.r, v: last.v2, cost: (inCount > 1 ? 2 + inCount : 0) + 0.5 });
  labelArc.ch.slice(1, -1).forEach((key, i) => {
    candidates.push({
      z: 'V' + graph.rg2(key),
      r: graph.rg2(key),
      v: centres[key],
      cost: 0.3 + i * 0.1,
    });
  });
  candidates.sort((cheaperSlot, otherSlot) => cheaperSlot.cost - otherSlot.cost);
  return candidates;
}
function diagramLayoutPlaceLabel(layoutState, placeArc) {
  const candidates = diagramLayoutLabelCandidates(layoutState, placeArc);
  let chosen = candidates.filter((chosenFilter) =>
    chosenFilter.z[0] === 'V'
      ? diagramLayoutColumnSlotFree(layoutState, {
          rank: chosenFilter.r,
          v: chosenFilter.v,
          height: placeArc.labelExtentV,
          arc: placeArc,
        })
      : diagramLayoutSlotFree(layoutState, {
          zoneKey: chosenFilter.z,
          v: chosenFilter.v,
          height: placeArc.labelExtentV,
          arc: placeArc,
        })
  )[0];
  const force = !chosen;
  if (!chosen)
    chosen =
      candidates.filter(
        (freeSlot) =>
          freeSlot.z[0] !== 'V' &&
          !(layoutState.zone[freeSlot.z] || []).some((takenZone) =>
            diagramLayoutOverlapsZone(takenZone, freeSlot.v, placeArc.labelExtentV)
          )
      )[0] || candidates[0];
  (layoutState.zone[chosen.z] = layoutState.zone[chosen.z] || []).push({
    v: chosen.v,
    h: placeArc.labelExtentV,
    a: placeArc,
  });
  placeArc.labelSlot = { z: chosen.z, v: chosen.v, force: force };
  layoutState.label.push(placeArc);
}
function diagramLayoutLabels(layoutState) {
  diagramLayoutSegmentRows(layoutState);
  diagramLayoutLabelSizes(layoutState);
  layoutState.arcsD
    .slice()
    .sort(
      (sortArcA, sortArcB) =>
        (sortArcB.ch.length > 2) - (sortArcA.ch.length > 2) ||
        sortArcB.labelBoxWidth - sortArcA.labelBoxWidth
    )
    .forEach((forEachArc) => {
      diagramLayoutPlaceLabel(layoutState, forEachArc);
    });
}
function diagramLayoutJogIsLeft(jogArcA, jogArcB) {
  const downA = jogArcA.v2 > jogArcA.v1;
  const downB = jogArcB.v2 > jogArcB.v1;
  if (downA && downB) return jogArcA.v1 > jogArcB.v1;
  if (!downA && !downB) return jogArcA.v1 < jogArcB.v1;
  return !downA;
}
function diagramLayoutGapTracks(segs) {
  const before = {};
  segs.forEach((seg, i) => {
    before[i] = [];
  });
  segs.forEach((segA, i) => {
    segs.forEach((segB, j) => {
      if (i === j) return;
      const spanA = [Math.min(segA.v1, segA.v2), Math.max(segA.v1, segA.v2)];
      const spanB = [Math.min(segB.v1, segB.v2), Math.max(segB.v1, segB.v2)];
      if (
        spanA[1] < spanB[0] - SCH_LAYOUT_JOG_LINK_PX ||
        spanB[1] < spanA[0] - SCH_LAYOUT_JOG_LINK_PX
      )
        return;
      if (diagramLayoutJogIsLeft(segA, segB)) before[j].push(i);
    });
  });
  const levels = {};
  const level = (segmentLevel) => {
    if (levels[segmentLevel] != null) return levels[segmentLevel];
    levels[segmentLevel] = 0;
    levels[segmentLevel] = before[segmentLevel].reduce(
      (maxLevel, beforeIndex) => Math.max(maxLevel, level(beforeIndex) + 1),
      0
    );
    return levels[segmentLevel];
  };
  segs.forEach((seg, i) => {
    seg.trackLevel = level(i);
  });
}
function diagramLayoutTracks(layoutState) {
  const byRank = {};
  layoutState.G.seg.forEach((sgItem) => {
    if (Math.abs(sgItem.v1 - sgItem.v2) < SCH_LAYOUT_STRAIGHT_PX) return;
    (byRank[sgItem.r] = byRank[sgItem.r] || []).push(sgItem);
  });
  Object.keys(byRank).forEach((rankKey) => {
    diagramLayoutGapTracks(byRank[rankKey]);
  });
}
function diagramLayoutColumnWidths(layoutState) {
  const { o: options, V: virtuals, N: nodes, satByAnchor } = layoutState;
  layoutState.T = layoutState.L.map((col) => {
    if (layoutState.narrow || !options.titre) return layoutState.thickness;
    let widest = 0;
    col.forEach((key) => {
      [key, satByAnchor[key]].forEach((ancPos) => {
        if (ancPos && !virtuals[ancPos]) widest = Math.max(widest, options.titre(nodes[ancPos].c));
      });
    });
    return Math.max(
      SCH_LAYOUT_COLUMN_MIN_PX,
      Math.min(SCH_LAYOUT_COLUMN_MAX_PX, Math.ceil(widest))
    );
  });
}
function diagramLayoutZoneBounds(zoneEntry) {
  const margin = SCH_LAYOUT_ZONE_MARGIN_PX;
  return [zoneEntry.v - zoneEntry.h / 2 - margin, zoneEntry.v + zoneEntry.h / 2 + margin];
}
function diagramLayoutInside(checkedPos, span) {
  return checkedPos > span[0] && checkedPos < span[1];
}
function diagramLayoutTrackOffsets(layoutState, segs, labelsAfter) {
  const metrics = layoutState.K;
  const levels = {};
  let labelU = 0;
  segs.forEach((labelSeg) => {
    labelSeg.trackOffset = null;
    if (Math.abs(labelSeg.v1 - labelSeg.v2) >= SCH_LAYOUT_STRAIGHT_PX)
      (levels[labelSeg.trackLevel] = levels[labelSeg.trackLevel] || []).push(labelSeg);
  });
  Object.keys(levels)
    .map(Number)
    .sort((lowerLevel, higherLevel) => lowerLevel - higherLevel)
    .forEach((levelKey) => {
      let offset = labelU ? labelU + metrics.TS : SCH_LAYOUT_FIRST_TRACK_PX;
      levels[levelKey].forEach((levelSeg) => {
        const lo = Math.min(levelSeg.v1, levelSeg.v2);
        const hi = Math.max(levelSeg.v1, levelSeg.v2);
        labelsAfter.forEach((gapLabel) => {
          const span = diagramLayoutZoneBounds(gapLabel);
          if (
            gapLabel.a === levelSeg.a ||
            (span[1] > lo - 1 && span[0] < hi + 1) ||
            diagramLayoutInside(levelSeg.v2, span)
          )
            offset = Math.max(offset, metrics.LM + gapLabel.a.labelExtentU + 5);
        });
      });
      levels[levelKey].forEach((trackedSegment) => {
        trackedSegment.trackOffset = offset;
      });
      labelU = offset;
    });
}
function diagramLayoutGapNeedForLabel(layoutState, { segs, labelsAfter, label, need }) {
  const metrics = layoutState.K;
  const span = diagramLayoutZoneBounds(label);
  let result = Math.max(need, 6 + label.a.labelExtentU + metrics.LMC);
  segs.forEach((gapSeg) => {
    if (gapSeg.trackOffset == null) return;
    const lo = Math.min(gapSeg.v1, gapSeg.v2);
    const hi = Math.max(gapSeg.v1, gapSeg.v2);
    if (
      label.a === gapSeg.a ||
      (span[1] > lo - 1 && span[0] < hi + 1) ||
      diagramLayoutInside(gapSeg.v1, span)
    )
      result = Math.max(result, gapSeg.trackOffset + 4 + label.a.labelExtentU + metrics.LMC);
  });
  labelsAfter.forEach((gapLabel) => {
    const other = diagramLayoutZoneBounds(gapLabel);
    if (other[1] > span[0] && other[0] < span[1])
      result = Math.max(
        result,
        metrics.LM + gapLabel.a.labelExtentU + 6 + label.a.labelExtentU + metrics.LMC
      );
  });
  return result;
}
function diagramLayoutGapNeed(layoutState, { segs, labelsAfter, labelsBefore }) {
  const metrics = layoutState.K;
  let need = layoutState.narrow ? SCH_LAYOUT_GAP_MIN_NARROW_PX : SCH_LAYOUT_GAP_MIN_WIDE_PX;
  segs.forEach((gapSegment) => {
    if (gapSegment.trackOffset != null)
      need = Math.max(need, gapSegment.trackOffset + (layoutState.G.V[gapSegment.h] ? 6 : 14));
  });
  labelsAfter.forEach((gapLabel) => {
    need = Math.max(need, metrics.LM + gapLabel.a.labelExtentU + 4 + (layoutState.narrow ? 8 : 12));
  });
  labelsBefore.forEach((beforeLabel) => {
    need = diagramLayoutGapNeedForLabel(layoutState, {
      segs,
      labelsAfter,
      label: beforeLabel,
      need,
    });
  });
  return need;
}
function diagramLayoutUnits(layoutState) {
  diagramLayoutColumnWidths(layoutState);
  const { L: columns, T: columnWidths } = layoutState;
  layoutState.U = [0];
  layoutState.gap = [];
  for (let gapRank = 0; gapRank < columns.length; gapRank++) {
    const labelsAfter = layoutState.zone['A' + gapRank] || [];
    const labelsBefore = layoutState.zone['C' + gapRank] || [];
    const segs = layoutState.G.seg.filter((rankSegs) => rankSegs.r === gapRank);
    diagramLayoutTrackOffsets(layoutState, segs, labelsAfter);
    layoutState.gap[gapRank] = Math.ceil(
      diagramLayoutGapNeed(layoutState, { segs, labelsAfter, labelsBefore })
    );
    if (gapRank < columns.length - 1)
      layoutState.U[gapRank + 1] =
        layoutState.U[gapRank] + columnWidths[gapRank] + layoutState.gap[gapRank];
  }
}
function diagramLayoutBoxes(layoutState) {
  const {
    G: graph,
    K: metrics,
    N: nodes,
    sat,
    satByAnchor,
    centres,
    ext,
    T: colWidths,
    U: colStarts,
  } = layoutState;
  layoutState.boxes = [];
  layoutState.boxByKey = {};
  Object.keys(nodes).forEach((key) => {
    if (sat[key]) return;
    if (!(key in centres)) return;
    const nodeRank = graph.rg[key];
    layoutState.boxes.push({
      k: key,
      n: nodes[key],
      u: colStarts[nodeRank],
      v: centres[key] - ext[key] / 2,
      t: colWidths[nodeRank],
      e: ext[key],
    });
    const satAnchor = satByAnchor[key];
    if (satAnchor) {
      const above = sat[satAnchor].haut;
      const vs = above
        ? centres[key] - ext[key] / 2 - metrics.SAT - ext[satAnchor]
        : centres[key] + ext[key] / 2 + metrics.SAT;
      layoutState.boxes.push({
        k: satAnchor,
        n: nodes[satAnchor],
        u: colStarts[nodeRank],
        v: vs,
        t: colWidths[nodeRank],
        e: ext[satAnchor],
      });
    }
  });
  layoutState.boxes.forEach((boxEntry) => {
    layoutState.boxByKey[boxEntry.k] = boxEntry;
  });
}
function diagramLayoutRoutes(layoutState) {
  const { G: graph, V: virtuals, T: colWidths, U: colStarts } = layoutState;
  layoutState.paths = [];
  layoutState.arcsD.forEach((routedArc) => {
    const segs = graph.seg.filter((sgItem) => sgItem.a === routedArc);
    const pts = [];
    segs.forEach((routeSegment, i) => {
      const segRank = routeSegment.r;
      const columnEnd = colStarts[segRank] + colWidths[segRank];
      const nextStart = colStarts[segRank + 1];
      if (i === 0)
        pts.push([virtuals[routeSegment.t] ? colStarts[segRank] : columnEnd, routeSegment.v1]);
      else pts.push([colStarts[segRank], routeSegment.v1]);
      if (virtuals[routeSegment.t]) pts.push([columnEnd, routeSegment.v1]);
      if (routeSegment.trackOffset != null) {
        const trackU = colStarts[segRank] + colWidths[segRank] + routeSegment.trackOffset;
        pts.push([trackU, routeSegment.v1]);
        pts.push([trackU, routeSegment.v2]);
      }
      pts.push([nextStart, routeSegment.v2]);
    });
    routedArc.pts = pts;
    layoutState.paths.push(routedArc);
  });
}
function diagramLayoutSatelliteArcs(layoutState) {
  const { K: metrics } = layoutState;
  layoutState.G.arcs
    .filter((arcSatFilter) => arcSatFilter.sat)
    .forEach((satelliteArc) => {
      const tail = layoutState.boxByKey[satelliteArc.t];
      const head = layoutState.boxByKey[satelliteArc.h];
      const tailU = tail.u + tail.t / 2;
      const tailFirst = tail.v < head.v;
      satelliteArc.pts = tailFirst
        ? [
            [tailU, tail.v + tail.e],
            [tailU, head.v],
          ]
        : [
            [tailU, tail.v],
            [tailU, head.v + head.e],
          ];
      satelliteArc.txt = diagramLayoutArcText(satelliteArc);
      satelliteArc.labelBoxWidth =
        Math.ceil(layoutState.measure(satelliteArc.txt)) + SCH_LAYOUT_LABEL_PAD_PX;
      satelliteArc.labelExtentU = satelliteArc.labelBoxWidth;
      satelliteArc.labelExtentV = metrics.LH;
      satelliteArc.labelSlot = {
        z: 'S',
        u: tailU,
        v: (satelliteArc.pts[0][1] + satelliteArc.pts[1][1]) / 2,
      };
      layoutState.paths.push(satelliteArc);
      layoutState.label.push(satelliteArc);
    });
}
function diagramLayoutLabelCentres(layoutState) {
  const { K: metrics, T: colWidths, U: colStarts } = layoutState;
  layoutState.label.forEach((placedLabel) => {
    const labelSlotZ = placedLabel.labelSlot.z;
    const slotRankNum = +labelSlotZ.slice(1);
    if (labelSlotZ === 'S') return;
    placedLabel.labelSlot.u =
      labelSlotZ[0] === 'A'
        ? colStarts[slotRankNum] +
          colWidths[slotRankNum] +
          metrics.LM +
          placedLabel.labelExtentU / 2
        : labelSlotZ[0] === 'C'
          ? colStarts[slotRankNum + 1] - metrics.LMC - placedLabel.labelExtentU / 2
          : colStarts[slotRankNum] + colWidths[slotRankNum] / 2;
  });
}
function diagramLayoutLabelSpotFree(layoutState, { obstacles, arc, u: spotU, v: spotV }) {
  const area = {
    left: spotU - arc.labelExtentU / 2 - 2,
    top: spotV - arc.labelExtentV / 2 - 2,
    right: spotU + arc.labelExtentU / 2 + 2,
    bottom: spotV + arc.labelExtentV / 2 + 2,
  };
  const hits = (hitRect) =>
    area.left < hitRect.right &&
    area.right > hitRect.left &&
    area.top < hitRect.bottom &&
    area.bottom > hitRect.top;
  if (obstacles.some(hits)) return false;
  const crowded = layoutState.label.some(
    (hitRect) =>
      hitRect !== arc &&
      !hitRect.labelSlot.force &&
      Math.abs(hitRect.labelSlot.u - spotU) < (hitRect.labelExtentU + arc.labelExtentU) / 2 + 3 &&
      Math.abs(hitRect.labelSlot.v - spotV) < (hitRect.labelExtentV + arc.labelExtentV) / 2 + 3
  );
  if (crowded) return false;
  return !layoutState.paths.some((obstaclePath) => {
    if (obstaclePath === arc) return false;
    for (let i = 0; i < obstaclePath.pts.length - 1; i++) {
      const pointI = obstaclePath.pts[i];
      const pointNext = obstaclePath.pts[i + 1];
      if (
        Math.min(pointI[0], pointNext[0]) < area.right &&
        Math.max(pointI[0], pointNext[0]) > area.left &&
        Math.min(pointI[1], pointNext[1]) < area.bottom &&
        Math.max(pointI[1], pointNext[1]) > area.top
      )
        return true;
    }
    return false;
  });
}
function diagramLayoutBestSpot(layoutState, obstacles, bestArc) {
  let best = null;
  for (let i = 0; i < bestArc.pts.length - 1; i++) {
    const arcPointI = bestArc.pts[i];
    const arcPointNext = bestArc.pts[i + 1];
    const axis = Math.abs(arcPointI[1] - arcPointNext[1]) < SCH_LAYOUT_STRAIGHT_PX ? 0 : 1;
    const lo = Math.min(arcPointI[axis], arcPointNext[axis]);
    const hi = Math.max(arcPointI[axis], arcPointNext[axis]);
    const length = axis ? bestArc.labelExtentV : bestArc.labelExtentU;
    const step = SCH_LAYOUT_FREE_LABEL_STEP_PX;
    for (
      let xScanPos = lo + length / 2 + step;
      xScanPos <= hi - length / 2 - step;
      xScanPos += step
    ) {
      const cu = axis ? arcPointI[0] : xScanPos;
      const cv = axis ? xScanPos : arcPointI[1];
      if (!diagramLayoutLabelSpotFree(layoutState, { obstacles, arc: bestArc, u: cu, v: cv }))
        continue;
      const distance =
        Math.abs(xScanPos - (lo + hi) / 2) +
        (axis && !layoutState.narrow ? SCH_LAYOUT_WIDE_VERTICAL_PENALTY_PX : 0);
      if (!best || distance < best.distance) best = { distance: distance, u: cu, v: cv };
    }
  }
  return best;
}
function diagramLayoutRelocateLabels(layoutState) {
  const lead = SCH_LAYOUT_OBSTACLE_LEAD_PX;
  const margin = SCH_LAYOUT_OBSTACLE_MARGIN_PX;
  const obstacles = layoutState.boxes.map((boxRect) =>
    layoutState.narrow
      ? {
          left: boxRect.u - lead,
          top: boxRect.v - margin,
          right: boxRect.u + boxRect.t + margin,
          bottom: boxRect.v + boxRect.e + margin,
        }
      : {
          left: boxRect.u - margin,
          top: boxRect.v - lead,
          right: boxRect.u + boxRect.t + margin,
          bottom: boxRect.v + boxRect.e + margin,
        }
  );
  layoutState.label
    .filter((forceLabelFilter) => forceLabelFilter.labelSlot.force)
    .forEach((forcedLabel) => {
      const best = diagramLayoutBestSpot(layoutState, obstacles, forcedLabel);
      if (!best) return;
      forcedLabel.labelSlot.u = best.u;
      forcedLabel.labelSlot.v = best.v;
      forcedLabel.labelSlot.force = false;
    });
}
function diagramLayoutToXy(narrow, alongPos, acrossPos) {
  return narrow ? [acrossPos, alongPos] : [alongPos, acrossPos];
}
function diagramLayoutOutput(layoutState) {
  const { K: metrics, narrow } = layoutState;
  const out = { nodes: [], edges: [], etroit: narrow };
  const xs = [];
  const ys = [];
  layoutState.boxes.forEach((placedBox) => {
    const toXyPoint = diagramLayoutToXy(narrow, placedBox.u, placedBox.v);
    const boxW = narrow ? placedBox.e : placedBox.t;
    const boxH = narrow ? placedBox.t : placedBox.e;
    out.nodes.push({
      k: placedBox.k,
      n: placedBox.n,
      x: toXyPoint[0],
      y: toXyPoint[1],
      w: boxW,
      h: boxH,
    });
    xs.push(toXyPoint[0], toXyPoint[0] + boxW);
    ys.push(toXyPoint[1] - 10, toXyPoint[1] + boxH);
  });
  layoutState.paths.forEach((routedPath) => {
    const pts = routedPath.pts.map((pathPoint) =>
      diagramLayoutToXy(narrow, pathPoint[0], pathPoint[1])
    );
    const centre = diagramLayoutToXy(narrow, routedPath.labelSlot.u, routedPath.labelSlot.v);
    let lw = narrow ? routedPath.labelExtentV : routedPath.labelExtentU;
    let lh = narrow ? routedPath.labelExtentU : routedPath.labelExtentV;
    if (routedPath.sat) {
      lw = routedPath.labelBoxWidth;
      lh = metrics.LH;
    }
    out.edges.push({
      a: routedPath,
      pts: pts,
      lab: {
        x: centre[0] - lw / 2,
        y: centre[1] - lh / 2,
        w: lw,
        h: lh,
        t: routedPath.txt,
        force: routedPath.labelSlot.force,
      },
    });
    pts.forEach((ptItem) => {
      xs.push(ptItem[0]);
      ys.push(ptItem[1]);
    });
    xs.push(centre[0] - lw / 2, centre[0] + lw / 2);
    ys.push(centre[1] - lh / 2, centre[1] + lh / 2);
  });
  const x0 = Math.min.apply(null, xs) - metrics.M;
  const y0 = Math.min.apply(null, ys) - metrics.M;
  out.nodes.forEach((nodeItem) => {
    nodeItem.x -= x0;
    nodeItem.y -= y0;
  });
  out.edges.forEach((drawnEdge) => {
    drawnEdge.pts.forEach((epItem) => {
      epItem[0] -= x0;
      epItem[1] -= y0;
    });
    drawnEdge.lab.x -= x0;
    drawnEdge.lab.y -= y0;
  });
  out.w = Math.max.apply(null, xs) - x0 + metrics.M;
  out.h = Math.max.apply(null, ys) - y0 + metrics.M;
  out.crossings = layoutState.G.crossings;
  return out;
}
function diagramComputeLayout(graph, options) {
  const layoutState = diagramLayoutContext(graph, options);
  diagramLayoutStack(layoutState);
  diagramLayoutRefine(layoutState);
  diagramLayoutPorts(layoutState);
  diagramLayoutLabels(layoutState);
  diagramLayoutTracks(layoutState);
  diagramLayoutUnits(layoutState);
  diagramLayoutBoxes(layoutState);
  diagramLayoutRoutes(layoutState);
  diagramLayoutSatelliteArcs(layoutState);
  diagramLayoutLabelCentres(layoutState);
  diagramLayoutRelocateLabels(layoutState);
  return diagramLayoutOutput(layoutState);
}
function diagramArrangeNodes(routine, options) {
  const graph = diagramBuildGraph(routine);
  diagramAssignRanks(graph, options);
  diagramOrderLayers(graph, options);
  if (options.etroit) {
    diagramIsNarrow(graph, options);
    diagramOrderLayers(graph, options);
  }
  return diagramComputeLayout(graph, options);
}
const SCH_FONTS = {
  t: '600 13.5px ',
  e: '500 11px ',
  p: '500 10px ',
  m: '400 11px ',
};
function diagramMeasureText(txt, measureFont) {
  const measureResult =
    diagramMeasureText.c ||
    (diagramMeasureText.c = document.createElement('canvas').getContext('2d'));
  if (!diagramMeasureText.fam)
    diagramMeasureText.fam =
      getComputedStyle(document.body).getPropertyValue('--police') || 'sans-serif';
  measureResult.font =
    SCH_FONTS[measureFont] +
    (measureFont === 'm' ? 'ui-monospace,SFMono-Regular,Menlo,monospace' : diagramMeasureText.fam);
  return measureResult.measureText(String(txt)).width * SCH_TEXT_WIDTH_SAFETY;
}
function diagramFitLabel(text, { font, maxWidth, isPath }) {
  text = String(text || '');
  if (diagramMeasureText(text, font) <= maxWidth) return text;
  let textResult;
  if (isPath) {
    const pathParts = text.split('/');
    while (pathParts.length > 2) {
      pathParts.shift();
      textResult = '…/' + pathParts.join('/');
      if (diagramMeasureText(textResult, font) <= maxWidth) return textResult;
    }
  }
  const wordParts = text.split(' ');
  while (wordParts.length > 1) {
    wordParts.pop();
    textResult = wordParts.join(' ').replace(/[\s,;:(·–-]+$/, '') + '…';
    if (diagramMeasureText(textResult, font) <= maxWidth) return textResult;
  }
  for (let txtLen = text.length - 1; txtLen > 1; txtLen--) {
    textResult = text.slice(0, txtLen) + '…';
    if (diagramMeasureText(textResult, font) <= maxWidth) return textResult;
  }
  return '…';
}
function diagramSplitTwoLines(txt, splitFont, splitWidth) {
  txt = String(txt || '');
  if (diagramMeasureText(txt, splitFont) <= splitWidth) return null;
  const spaceParts = txt.split(' ');
  let splitIndex = 1;
  while (
    splitIndex < spaceParts.length &&
    diagramMeasureText(spaceParts.slice(0, splitIndex + 1).join(' '), splitFont) <= splitWidth
  )
    splitIndex++;
  if (diagramMeasureText(spaceParts[0], splitFont) > splitWidth || splitIndex >= spaceParts.length)
    return null;
  return [
    spaceParts.slice(0, splitIndex).join(' '),
    diagramFitLabel(spaceParts.slice(splitIndex).join(' '), {
      font: splitFont,
      maxWidth: splitWidth,
    }),
  ];
}
function diagramTechBadge(component) {
  if (component.port) return [component.port, false];
  if (component.kind === 'file' && component.path) return [component.path, true];
  const detailPart = String(component.detail || '').split(' ; ')[0];
  return detailPart
    ? [detailPart, false]
    : [component.path || SCH_KIND[component.kind] || '', !!component.path];
}
const SCH_BULLET = {
  server: 'Serveur',
  mac: 'Mac',
  phone: 'iPhone',
  home: 'Maison',
  google: 'Google',
  apple: 'Apple',
  microsoft: 'Microsoft',
  anthropic: 'Anthropic',
  github: 'GitHub',
  ntfy: 'ntfy',
  vps: 'VPS',
  web: 'Internet',
};
function diagramDot(component, hosts) {
  const hostValue = component.host || 'web';
  const hostName = SCH_BULLET[hostValue] || ((hosts || {})[hostValue] || {}).label || hostValue;
  return hostValue === 'server' && component.account
    ? hostName + ' · ' + component.account
    : hostName;
}
const SCH_MODES = {
  read: ['Lecture', 'lit'],
  write: ['Écriture ou envoi', 'écrit dans'],
  call: ['Appel de modèle', 'appelle'],
  run: ['Lancement', 'lance'],
};
function diagramEdgePath(pts, rr) {
  const pathArray = [];
  let pathPoints;
  let pointIndex;
  let pathD;
  pts.forEach((rawPoint) => {
    const lastPoint = pathArray[pathArray.length - 1];
    if (
      !lastPoint ||
      Math.abs(lastPoint[0] - rawPoint[0]) > SCH_PATH_EPSILON_PX ||
      Math.abs(lastPoint[1] - rawPoint[1]) > SCH_PATH_EPSILON_PX
    )
      pathArray.push([
        Math.round(rawPoint[0] * SCH_PATH_ROUND_FACTOR) / SCH_PATH_ROUND_FACTOR,
        Math.round(rawPoint[1] * SCH_PATH_ROUND_FACTOR) / SCH_PATH_ROUND_FACTOR,
      ]);
  });
  pathPoints = [pathArray[0]];
  for (pointIndex = 1; pointIndex < pathArray.length - 1; pointIndex++) {
    const lastSeg = pathPoints[pathPoints.length - 1];
    const pointB = pathArray[pointIndex];
    const pointC = pathArray[pointIndex + 1];
    if (
      (Math.abs(lastSeg[0] - pointB[0]) < SCH_PATH_EPSILON_PX &&
        Math.abs(pointB[0] - pointC[0]) < SCH_PATH_EPSILON_PX) ||
      (Math.abs(lastSeg[1] - pointB[1]) < SCH_PATH_EPSILON_PX &&
        Math.abs(pointB[1] - pointC[1]) < SCH_PATH_EPSILON_PX)
    )
      continue;
    pathPoints.push(pointB);
  }
  if (pathArray.length > 1) pathPoints.push(pathArray[pathArray.length - 1]);
  pathD = 'M' + pathPoints[0][0] + ' ' + pathPoints[0][1];
  for (pointIndex = 1; pointIndex < pathPoints.length - 1; pointIndex++) {
    const segAPrior = pathPoints[pointIndex - 1];
    const segBNext = pathPoints[pointIndex];
    const segC = pathPoints[pointIndex + 1];
    const l1 = Math.hypot(segBNext[0] - segAPrior[0], segBNext[1] - segAPrior[1]);
    const l2 = Math.hypot(segC[0] - segBNext[0], segC[1] - segBNext[1]);
    const radiusMin = Math.min(rr, l1 / 2, l2 / 2);
    if (radiusMin < 1) {
      pathD += ' L' + segBNext[0] + ' ' + segBNext[1];
      continue;
    }
    pathD +=
      ' L' +
      (segBNext[0] - ((segBNext[0] - segAPrior[0]) / l1) * radiusMin).toFixed(1) +
      ' ' +
      (segBNext[1] - ((segBNext[1] - segAPrior[1]) / l1) * radiusMin).toFixed(1) +
      ' Q' +
      segBNext[0] +
      ' ' +
      segBNext[1] +
      ' ' +
      (segBNext[0] + ((segC[0] - segBNext[0]) / l2) * radiusMin).toFixed(1) +
      ' ' +
      (segBNext[1] + ((segC[1] - segBNext[1]) / l2) * radiusMin).toFixed(1);
  }
  const endPoint = pathPoints[pathPoints.length - 1];
  return pathD + ' L' + endPoint[0] + ' ' + endPoint[1];
}
const SCH_NODE_TEXT_X_PX = 44;
const SCH_PROTOCOL_MAX_CHARS = 24;
const SCH_TEXT_WIDTH_SAFETY = 1.04;
const SCH_PATH_EPSILON_PX = 0.1;
const SCH_PATH_ROUND_FACTOR = 10;
const SCH_MARKER_REF_X_PX = 9.5;
const SCH_MARKER_REF_Y_PX = 5;
const SCH_MARKER_SIZE_PX = 8;
const SCH_EDGE_LABEL_BASELINE_PX = 3.9;
const SCH_NODE_RADIUS_PX = 10;
const SCH_NODE_ICON_X_PX = 9;
const SCH_NODE_ICON_Y_PX = 10;
const SCH_NODE_ICON_SIZE_PX = 26;
const SCH_NODE_ICON_RADIUS_PX = 8;
const SCH_NODE_PICTURE_X_PX = 14;
const SCH_NODE_PICTURE_Y_PX = 15;
const SCH_NODE_PICTURE_SIZE_PX = 16;
const SCH_NODE_TITLE_PAD_PX = 10;
const SCH_NODE_TITLE_PAD_ENTRY_PX = 24;
const SCH_NODE_TITLE_Y_PX = 23;
const SCH_NODE_SUBTITLE_Y_PX = 40;
const SCH_NODE_PILL_Y_PX = 47;
const SCH_NODE_PILL_HEIGHT_PX = 15;
const SCH_NODE_PILL_RADIUS_PX = 7.5;
const SCH_NODE_PILL_DOT_X_PX = 6.5;
const SCH_NODE_PILL_DOT_Y_PX = 54.5;
const SCH_NODE_PILL_DOT_RADIUS_PX = 3;
const SCH_NODE_PILL_TEXT_X_PX = 14;
const SCH_NODE_PILL_TEXT_Y_PX = 58;
const SCH_NODE_PILL_TEXT_PAD_PX = 20;
const SCH_NODE_PILL_MARGIN_PX = 8;
const SCH_NODE_PILL_EXTRA_WIDTH_PX = 22;
const SCH_NODE_ENTRY_DOT_OFFSET_PX = 12;
const SCH_NODE_ENTRY_DOT_RADIUS_PX = 4.5;
const SCH_BADGE_OFFSET_X_PX = 14;
const SCH_BADGE_SPACING_PX = 19;
const SCH_BADGE_RADIUS_PX = 8.5;
const SCH_BADGE_TEXT_Y_PX = 3.5;
const SCH_LEGEND_VIEWBOX = '0 0 28 8';
const SCH_LEGEND_LINE_START_X_PX = 1;
const SCH_LEGEND_LINE_END_X_PX = 27;
const SCH_LEGEND_LINE_Y_PX = 4;
const SCH_NARROW_NODE_MIN_PX = 200;
const SCH_NARROW_NODE_MAX_PX = 260;
const SCH_NARROW_NODE_MARGIN_PX = 92;
const SCH_MS_PER_SECOND = 1000;
const SCH_EDGE_CORNER_PX = 6;
function diagramEdgeHost(comps, arc) {
  const component = comps[arc.es[0].to];
  return (component && component.host) || 'web';
}
function diagramSvgMarkers(defs, id, hostsSeen) {
  Object.keys(hostsSeen)
    .map((hostMap) => 'h-' + hostMap)
    .concat(['r'])
    .forEach((markerId) => {
      const groupModel = diagramSvgEl(
        'marker',
        {
          id: id + markerId,
          viewBox: '0 0 10 10',
          refX: SCH_MARKER_REF_X_PX,
          refY: SCH_MARKER_REF_Y_PX,
          markerWidth: SCH_MARKER_SIZE_PX,
          markerHeight: SCH_MARKER_SIZE_PX,
          markerUnits: 'userSpaceOnUse',
          orient: 'auto-start-reverse',
        },
        { parent: defs }
      );
      diagramSvgEl(
        'path',
        {
          d: 'M0 1 10 5 0 9z',
          class: markerId === 'r' ? 'fl-r' : 'fl-h',
          'data-h': markerId === 'r' ? null : markerId.slice(2),
        },
        { parent: groupModel }
      );
    });
}
function diagramSvgEdge(ctx, svgEdge, edgeIndex) {
  const { id, par, st, gE, gL } = ctx;
  const edgeArc = svgEdge.a;
  const edgeHost = diagramEdgeHost(par, edgeArc);
  const from = par[edgeArc.es[0].from] || {};
  const toward = par[edgeArc.es[0].to] || {};
  const mode = SCH_MODES[edgeArc.m] || SCH_MODES.write;
  const path = diagramEdgePath(svgEdge.pts, SCH_EDGE_CORNER_PX);
  const edgeGroup = diagramSvgEl(
    'g',
    {
      class: 'sc-e',
      'data-m': edgeArc.m,
      'data-h': edgeHost,
      'data-i': edgeIndex,
      'data-rev': edgeArc.rev ? '1' : null,
      tabindex: 0,
      role: 'button',
      'aria-label':
        svgEdge.lab.t + ' : ' + (from.label || '') + ' ' + mode[1] + ' ' + (toward.label || ''),
    },
    { parent: gE }
  );
  diagramSvgEl('path', { d: path, class: 'sc-h' }, { parent: edgeGroup });
  const line = diagramSvgEl('path', { d: path, class: 'sc-l' }, { parent: edgeGroup });
  diagramSvgEl('path', { d: path, class: 'sc-f' }, { parent: edgeGroup });
  line.setAttribute(
    edgeArc.rev ? 'marker-start' : 'marker-end',
    'url(#' + id + 'h-' + edgeHost + ')'
  );
  diagramSvgEl(
    'title',
    {},
    { parent: edgeGroup, text: edgeArc.es.map((eventLabel) => eventLabel.label).join('\n') }
  );
  const lb = svgEdge.lab;
  const pill = diagramSvgEl(
    'g',
    { class: 'sc-et', 'data-i': edgeIndex, 'data-h': edgeHost },
    { parent: gL }
  );
  diagramSvgEl(
    'rect',
    {
      x: lb.x.toFixed(1),
      y: lb.y.toFixed(1),
      width: lb.w.toFixed(1),
      height: lb.h,
      rx: lb.h / 2,
    },
    { parent: pill }
  );
  diagramSvgEl(
    'text',
    {
      x: (lb.x + lb.w / 2).toFixed(1),
      y: (lb.y + lb.h / 2 + SCH_EDGE_LABEL_BASELINE_PX).toFixed(1),
      'text-anchor': 'middle',
    },
    { parent: pill, text: lb.t }
  );
  st.e.push({ g: edgeGroup, tr: line, pill: pill, a: edgeArc, h: edgeHost });
}
function diagramSvgNodeTitle(titleGroup, component, titleWidth) {
  const x0 = SCH_NODE_TEXT_X_PX;
  const textWidth =
    titleWidth - x0 - (component.entry ? SCH_NODE_TITLE_PAD_ENTRY_PX : SCH_NODE_TITLE_PAD_PX);
  const twoLines = diagramSplitTwoLines(component.label, 't', textWidth);
  if (twoLines) {
    diagramSvgEl(
      'text',
      { x: x0, y: SCH_NODE_TITLE_Y_PX, class: 'sc-t' },
      { parent: titleGroup, text: twoLines[0] }
    );
    diagramSvgEl(
      'text',
      { x: x0, y: SCH_NODE_SUBTITLE_Y_PX, class: 'sc-t' },
      { parent: titleGroup, text: twoLines[1] }
    );
    return;
  }
  const badge = diagramTechBadge(component);
  diagramSvgEl(
    'text',
    { x: x0, y: SCH_NODE_TITLE_Y_PX, class: 'sc-t' },
    {
      parent: titleGroup,
      text: diagramFitLabel(component.label, { font: 't', maxWidth: textWidth }),
    }
  );
  diagramSvgEl(
    'text',
    { x: x0, y: SCH_NODE_SUBTITLE_Y_PX, class: 'sc-s' },
    {
      parent: titleGroup,
      text: diagramFitLabel(badge[0], {
        font: 'm',
        maxWidth: titleWidth - x0 - SCH_NODE_TITLE_PAD_PX,
        isPath: badge[1],
      }),
    }
  );
}
function diagramSvgNodeIcon(nodeGroup, component) {
  diagramSvgEl(
    'rect',
    {
      class: 'sc-ic',
      x: SCH_NODE_ICON_X_PX,
      y: SCH_NODE_ICON_Y_PX,
      width: SCH_NODE_ICON_SIZE_PX,
      height: SCH_NODE_ICON_SIZE_PX,
      rx: SCH_NODE_ICON_RADIUS_PX,
    },
    { parent: nodeGroup }
  );
  diagramImage(nodeGroup, {
    x: SCH_NODE_PICTURE_X_PX,
    y: SCH_NODE_PICTURE_Y_PX,
    size: SCH_NODE_PICTURE_SIZE_PX,
    icon: diagramIcon(component),
    logo: diagramLogo(component),
  });
}
function diagramSvgNodeOwnerPill(pillGroup, owner, ownerPillWidth) {
  const x0 = SCH_NODE_TEXT_X_PX;
  const pillWidth = Math.min(
    ownerPillWidth - x0 - SCH_NODE_PILL_MARGIN_PX,
    Math.ceil(diagramMeasureText(owner, 'p')) + SCH_NODE_PILL_EXTRA_WIDTH_PX
  );
  const pill = diagramSvgEl('g', { class: 'sc-pu' }, { parent: pillGroup });
  diagramSvgEl(
    'rect',
    {
      x: x0 - 1,
      y: SCH_NODE_PILL_Y_PX,
      width: pillWidth,
      height: SCH_NODE_PILL_HEIGHT_PX,
      rx: SCH_NODE_PILL_RADIUS_PX,
    },
    { parent: pill }
  );
  diagramSvgEl(
    'circle',
    {
      cx: x0 + SCH_NODE_PILL_DOT_X_PX,
      cy: SCH_NODE_PILL_DOT_Y_PX,
      r: SCH_NODE_PILL_DOT_RADIUS_PX,
    },
    { parent: pill }
  );
  diagramSvgEl(
    'text',
    { x: x0 + SCH_NODE_PILL_TEXT_X_PX, y: SCH_NODE_PILL_TEXT_Y_PX },
    {
      parent: pill,
      text: diagramFitLabel(owner, { font: 'p', maxWidth: pillWidth - SCH_NODE_PILL_TEXT_PAD_PX }),
    }
  );
}
function diagramSvgNode(ctx, nd) {
  const { hosts, st, gN } = ctx;
  const component = nd.n.c;
  const nodeWidth = nd.w;
  const owner = diagramDot(component, hosts);
  const iconGroupEl = diagramSvgEl(
    'g',
    {
      class: 'sc-n',
      'data-id': component.id,
      'data-k': nd.k,
      'data-h': component.host || 'web',
      transform: 'translate(' + nd.x.toFixed(1) + ' ' + nd.y.toFixed(1) + ')',
      tabindex: 0,
      role: 'button',
      'aria-label': component.label + ' (' + owner + ')',
    },
    { parent: gN }
  );
  diagramSvgEl(
    'rect',
    { class: 'sc-c', width: nodeWidth, height: nd.h, rx: SCH_NODE_RADIUS_PX },
    { parent: iconGroupEl }
  );
  diagramSvgNodeIcon(iconGroupEl, component);
  diagramSvgNodeTitle(iconGroupEl, component, nodeWidth);
  diagramSvgNodeOwnerPill(iconGroupEl, owner, nodeWidth);
  if (component.entry)
    diagramSvgEl(
      'circle',
      {
        class: 'sc-pt',
        cx: nodeWidth - SCH_NODE_ENTRY_DOT_OFFSET_PX,
        cy: SCH_NODE_ENTRY_DOT_OFFSET_PX,
        r: SCH_NODE_ENTRY_DOT_RADIUS_PX,
      },
      { parent: iconGroupEl }
    );
  diagramSvgEl(
    'title',
    {},
    {
      parent: iconGroupEl,
      text: [component.label, component.detail, component.port, component.path]
        .filter(Boolean)
        .join(' · '),
    }
  );
  st.n[nd.k] = iconGroupEl;
  st.c[nd.k] = component;
}
function diagramStepNode(layoutEdges, step, sides) {
  if (sides.length === 1) return sides[0];
  const touching = layoutEdges.filter(
    (edgeFilter) =>
      edgeFilter.a.es.some((flowStep) => flowStep.step === step.id) &&
      sides.some((sideNode) => edgeFilter.a.t === sideNode.k || edgeFilter.a.h === sideNode.k)
  )[0];
  return (
    sides.filter(
      (sideItem) => touching && (touching.a.t === sideItem.k || touching.a.h === sideItem.k)
    )[0] ||
    sides.filter((sideItem) => sideItem.n.src)[0] ||
    sides[0]
  );
}
function diagramSvgStepBadges(ctx) {
  const { L: layoutObj, r: badgeRoutine, gL } = ctx;
  const byComponent = {};
  layoutObj.nodes.forEach((nd) => {
    (byComponent[nd.n.id] = byComponent[nd.n.id] || []).push(nd);
  });
  (badgeRoutine.steps || []).forEach((badgeStep, i) => {
    const sides = byComponent[badgeStep.at];
    if (!sides) return;
    const nd = diagramStepNode(layoutObj.edges, badgeStep, sides);
    const rank = (nd.nb = (nd.nb || 0) + 1);
    const badge = diagramSvgEl(
      'g',
      {
        class: 'sc-b',
        transform:
          'translate(' +
          (nd.x + SCH_BADGE_OFFSET_X_PX + (rank - 1) * SCH_BADGE_SPACING_PX).toFixed(1) +
          ' ' +
          nd.y.toFixed(1) +
          ')',
        'data-step': badgeStep.id,
      },
      { parent: gL }
    );
    diagramSvgEl('circle', { r: SCH_BADGE_RADIUS_PX }, { parent: badge });
    diagramSvgEl(
      'text',
      { 'text-anchor': 'middle', y: SCH_BADGE_TEXT_Y_PX },
      { parent: badge, text: String(i + 1) }
    );
    badgeStep.__b = badge;
  });
}
function diagramNewDrawingState({ svg, id, routine, layout, options, par }) {
  const st = {
    svg: svg,
    n: {},
    c: {},
    e: [],
    id: id,
    w: Math.ceil(layout.w),
    h: Math.ceil(layout.h),
    steps: routine.steps,
    modes: {},
    usedHosts: {},
    etroit: !!options.etroit,
    nodeRects: layout.nodes.map((nodeEntry) => ({
      x: nodeEntry.x,
      y: nodeEntry.y,
      w: nodeEntry.w,
      h: nodeEntry.h,
    })),
  };
  layout.nodes.forEach((nodeEntry) => {
    st.usedHosts[nodeEntry.n.c.host || 'web'] = 1;
  });
  layout.edges.forEach((edgeItem) => {
    st.modes[edgeItem.a.m] = 1;
    st.usedHosts[diagramEdgeHost(par, edgeItem.a)] = 1;
  });
  return st;
}
function diagramRenderSvg({ routine, registry, service, options }) {
  const id = 'sch' + ++SCH_N;
  const par = {};
  const hosts = {};
  routine.comps.forEach((routineComponent) => {
    par[routineComponent.id] = routineComponent;
  });
  (registry.hosts || []).forEach((hostEntry) => {
    hosts[hostEntry.id] = hostEntry;
  });
  const layout = diagramArrangeNodes(routine, {
    etroit: options.etroit,
    F: options.F,
    nw: options.nw,
    nh: SCH_K.NH,
    mesure: (measuredText) => diagramMeasureText(measuredText, 'e'),
    titre: (titledComponent) =>
      diagramMeasureText(titledComponent.label, 't') +
      SCH_NODE_TEXT_X_PX +
      (titledComponent.entry ? SCH_NODE_TITLE_PAD_ENTRY_PX : SCH_NODE_TITLE_PAD_PX),
  });
  const svg = diagramSvgEl('svg', {
    class: 'sy-sch' + (options.etroit ? ' etroit' : ''),
    viewBox: '0 0 ' + Math.ceil(layout.w) + ' ' + Math.ceil(layout.h),
    role: 'group',
    'aria-label': 'Schéma d’architecture : ' + service.label,
  });
  const defs = diagramSvgEl('defs', {}, { parent: svg });
  const st = diagramNewDrawingState({ svg, id, routine, layout, options, par });
  diagramSvgMarkers(defs, id, st.usedHosts);
  const ctx = {
    id,
    r: routine,
    L: layout,
    par,
    hosts,
    st,
    gE: diagramSvgEl('g', { class: 'sc-liens' }, { parent: svg }),
    gN: diagramSvgEl('g', { class: 'sc-noeuds' }, { parent: svg }),
    gL: diagramSvgEl('g', { class: 'sc-etiq' }, { parent: svg }),
  };
  layout.edges.forEach((edgeItem, i) => {
    diagramSvgEdge(ctx, edgeItem, i);
  });
  layout.nodes.forEach((nd) => {
    diagramSvgNode(ctx, nd);
  });
  diagramSvgStepBadges(ctx);
  return st;
}
function diagramNodeState(st, registry) {
  const par = {};
  (registry.services || []).forEach((serviceItem) => {
    par[serviceItem.id] = serviceItem;
  });
  Object.keys(st.n).forEach((key) => {
    const component = st.c[key];
    const parComponent = par[component.entry || component.id];
    st.n[key].setAttribute('data-etat', parComponent ? diagramTone(parComponent) : '');
  });
  st.e.forEach((options) => {
    const own = par[options.a.es[0].__owner];
    const run = (own && own.run && own.run.steps) || {};
    const echec = options.a.es.some(
      (isFailed) => isFailed.step && run[isFailed.step] && run[isFailed.step].state === 'failed'
    );
    const flux = !echec && !!own && own.status === 'running';
    options.g.classList.toggle('echec', echec);
    options.g.classList.toggle('flux', flux);
    options.pill.classList.toggle('echec', echec);
    options.tr.setAttribute(
      options.a.rev ? 'marker-start' : 'marker-end',
      'url(#' + st.id + (echec ? 'r' : 'h-' + options.h) + ')'
    );
  });
  (st.steps || []).forEach((liveStep) => {
    if (!liveStep.__b) return;
    const own = par[liveStep.__owner];
    const stepRunResult = own && own.run && own.run.steps && own.run.steps[liveStep.id];
    liveStep.__b.setAttribute(
      'class',
      'sc-b' +
        (stepRunResult && stepRunResult.state === 'failed'
          ? ' echec'
          : stepRunResult && stepRunResult.state === 'running'
            ? ' cours'
            : '')
    );
  });
}
const SCH_HOSTS = [
  'server',
  'mac',
  'phone',
  'home',
  'google',
  'apple',
  'microsoft',
  'anthropic',
  'github',
  'ntfy',
  'vps',
  'web',
];
function diagramRenderLegend(st) {
  const box = el('div', 'sy-sch-leg');
  ['read', 'write', 'call', 'run'].forEach((modeKey) => {
    if (!st.modes[modeKey]) return;
    const spanEl = el('span');
    const sv = document.createElementNS(SCH_NS, 'svg');
    sv.setAttribute('viewBox', SCH_LEGEND_VIEWBOX);
    sv.setAttribute('aria-hidden', 'true');
    diagramSvgEl(
      'line',
      {
        x1: SCH_LEGEND_LINE_START_X_PX,
        y1: SCH_LEGEND_LINE_Y_PX,
        x2: SCH_LEGEND_LINE_END_X_PX,
        y2: SCH_LEGEND_LINE_Y_PX,
        class: 'm-' + modeKey,
      },
      { parent: sv }
    );
    spanEl.appendChild(sv);
    spanEl.appendChild(document.createTextNode(SCH_MODES[modeKey][0].toLowerCase()));
    box.appendChild(spanEl);
  });
  SCH_HOSTS.concat(Object.keys(st.usedHosts))
    .filter((hostId, i, hostIds) => st.usedHosts[hostId] && hostIds.indexOf(hostId) === i)
    .forEach((legendHost) => {
      const spanHostEl = el('span', 'sy-leg-h');
      spanHostEl.dataset.h = legendHost;
      spanHostEl.appendChild(el('i'));
      spanHostEl.appendChild(document.createTextNode(SCH_BULLET[legendHost] || legendHost));
      box.appendChild(spanHostEl);
    });
  return box;
}
const FULLSCREEN_IPHONE_PATTERN = /iPhone|iPod/;
function fullscreenIsFull(fullscreen) {
  const { box, overlaid } = fullscreen;
  return overlaid || document.fullscreenElement === box || document.webkitFullscreenElement === box;
}
function fullscreenPlace(box, parent, before) {
  if (parent.moveBefore) {
    try {
      parent.moveBefore(box, before);
      return;
    } catch (error) {}
  }
  parent.insertBefore(box, before);
}
function fullscreenCover(fullscreen, on) {
  const { box } = fullscreen;
  if (on === fullscreen.overlaid) return;
  fullscreen.overlaid = on;
  if (on) {
    fullscreen.marker = document.createComment('plein écran');
    box.parentNode.insertBefore(fullscreen.marker, box);
    fullscreenPlace(box, document.body, null);
    document.addEventListener('keydown', fullscreen.onEscape, true);
  } else {
    document.removeEventListener('keydown', fullscreen.onEscape, true);
    const { marker } = fullscreen;
    if (marker && marker.parentNode) {
      fullscreenPlace(box, marker.parentNode, marker);
      marker.remove();
    }
    fullscreen.marker = null;
  }
  box.classList.toggle('sur', on);
  document.documentElement.classList.toggle('rk-plein-fixe', on);
  fullscreenApply(fullscreen);
}
function fullscreenEnter(fullscreen) {
  const { box } = fullscreen;
  const request = box.requestFullscreen || box.webkitRequestFullscreen;
  if (!request || FULLSCREEN_IPHONE_PATTERN.test(navigator.userAgent)) {
    fullscreenCover(fullscreen, true);
    return;
  }
  try {
    const result = request.call(box);
    if (result && result.catch)
      result.catch(() => {
        fullscreenCover(fullscreen, true);
      });
  } catch (error) {
    fullscreenCover(fullscreen, true);
  }
}
function fullscreenLeave(fullscreen) {
  const { box } = fullscreen;
  if (document.fullscreenElement === box) document.exitFullscreen();
  else if (document.webkitFullscreenElement === box) document.webkitExitFullscreen();
  else fullscreenCover(fullscreen, false);
}
function fullscreenApply(fullscreen) {
  const { box, enterButton, leaveButton, onChange } = fullscreen;
  const isFull = fullscreenIsFull(fullscreen);
  box.classList.toggle('plein', isFull);
  enterButton.hidden = isFull;
  leaveButton.hidden = !isFull;
  if (onChange) onChange(isFull);
  if (isFull) leaveButton.focus();
}
function fullscreenOnBrowserChange(fullscreen, listener) {
  const { box } = fullscreen;
  if (!document.contains(box) && !fullscreen.overlaid) {
    document.removeEventListener('fullscreenchange', listener);
    document.removeEventListener('webkitfullscreenchange', listener);
    return;
  }
  if (fullscreenIsFull(fullscreen) !== box.classList.contains('plein')) fullscreenApply(fullscreen);
}
function rkToggleFullscreen(box, onChange) {
  const fullscreen = {
    box,
    onChange,
    overlaid: false,
    marker: null,
    enterButton: null,
    leaveButton: null,
    onEscape: (event) => {
      if (event.key !== 'Escape' || !fullscreen.overlaid) return;
      event.preventDefault();
      event.stopPropagation();
      fullscreenCover(fullscreen, false);
    },
  };
  fullscreen.enterButton = rkButton('Plein écran', {
    onClick: () => {
      fullscreenEnter(fullscreen);
    },
  });
  fullscreen.leaveButton = rkButton('Fermer', {
    onClick: () => {
      fullscreenLeave(fullscreen);
    },
  });
  fullscreen.leaveButton.hidden = true;
  const onBrowserChange = () => fullscreenOnBrowserChange(fullscreen, onBrowserChange);
  document.addEventListener('fullscreenchange', onBrowserChange);
  document.addEventListener('webkitfullscreenchange', onBrowserChange);
  return {
    plein: () => fullscreenIsFull(fullscreen),
    sortir: () => fullscreenLeave(fullscreen),
    bPlein: fullscreen.enterButton,
    bFermer: fullscreen.leaveButton,
  };
}
const DIAGRAM_NARROW_MAX_PX = 520;
const DIAGRAM_RELAYOUT_WIDTH_DELTA_PX = 30;
const DIAGRAM_FRAME_MIN_HEIGHT_PX = 360;
const DIAGRAM_FRAME_HEIGHT_RATIO = 0.72;
const DIAGRAM_FULL_MIN_HEIGHT_PX = 160;
const DIAGRAM_FRAME_BORDER_PX = 2;
const DIAGRAM_FIT_MAX_NARROW = 1.25;
const DIAGRAM_FIT_MAX_FULL = 2.5;
const DIAGRAM_FIT_MAX_NORMAL = 2;
const DIAGRAM_ZOOM_MIN_FLOOR = 0.3;
const DIAGRAM_ZOOM_MAX = 4;
const DIAGRAM_ZOOM_STEP = 1.25;
const DIAGRAM_WHEEL_ZOOM_RATE = 0.0022;
const DIAGRAM_ZOOM_TOUCHED_EPSILON = 1e-3;
const DIAGRAM_SCROLL_EPSILON_PX = 1;
const DIAGRAM_MINIMAP_NODE_RADIUS_PX = 10;
const DIAGRAM_MINIMAP_SIZE = {
  full: { width: 260, height: 180 },
  narrow: { width: 120, height: 100 },
  normal: { width: 200, height: 140 },
};
function diagramFrameIsFull(view) {
  return view.fullscreen.plein();
}
function diagramFrameMaxHeight() {
  return Math.max(
    DIAGRAM_FRAME_MIN_HEIGHT_PX,
    Math.round(window.innerHeight * DIAGRAM_FRAME_HEIGHT_RATIO)
  );
}
function diagramFrameApplySize(view) {
  const { layout, frame } = view;
  const width = Math.round(layout.w * view.zoom);
  const height = Math.round(layout.h * view.zoom);
  layout.svg.setAttribute('width', width);
  layout.svg.setAttribute('height', height);
  frame.style.height =
    diagramFrameIsFull(view) || view.narrow
      ? ''
      : Math.round(Math.min(height, Math.max(layout.h * view.fitZoom, diagramFrameMaxHeight()))) +
        'px';
  diagramFrameMinimapUpdate(view);
}
function diagramFrameFit(view) {
  const { frame, layout } = view;
  const frameWidth = frame.clientWidth;
  if (!frameWidth || !layout) return;
  view.width = frameWidth;
  view.top = view.zone.clientHeight;
  const isFull = diagramFrameIsFull(view);
  const maxHeight = isFull
    ? Math.max(DIAGRAM_FULL_MIN_HEIGHT_PX, view.zone.clientHeight - DIAGRAM_FRAME_BORDER_PX)
    : diagramFrameMaxHeight();
  const fitWidth = (frameWidth - DIAGRAM_FRAME_BORDER_PX) / layout.w;
  view.fitZoom = view.narrow
    ? Math.min(DIAGRAM_FIT_MAX_NARROW, fitWidth)
    : Math.min(
        isFull ? DIAGRAM_FIT_MAX_FULL : DIAGRAM_FIT_MAX_NORMAL,
        fitWidth,
        maxHeight / layout.h
      );
  view.zoom = view.fitZoom;
  diagramFrameApplySize(view);
  frame.scrollLeft = 0;
  frame.scrollTop = 0;
}
function diagramFrameZoomTo(view, nextZoom, pointX, pointY) {
  const { frame, layout } = view;
  if (!layout) return;
  const zoom = Math.max(
    Math.min(DIAGRAM_ZOOM_MIN_FLOOR, view.fitZoom),
    Math.min(DIAGRAM_ZOOM_MAX, nextZoom)
  );
  const frameRect = frame.getBoundingClientRect();
  const svgRect = layout.svg.getBoundingClientRect();
  const px = pointX == null ? frameRect.width / 2 : pointX;
  const py = pointY == null ? frameRect.height / 2 : pointY;
  const anchorX = (frameRect.left + px - svgRect.left) / view.zoom;
  const anchorY = (frameRect.top + py - svgRect.top) / view.zoom;
  view.zoom = zoom;
  diagramFrameApplySize(view);
  const movedRect = layout.svg.getBoundingClientRect();
  frame.scrollLeft += movedRect.left + anchorX * view.zoom - (frameRect.left + px);
  frame.scrollTop += movedRect.top + anchorY * view.zoom - (frameRect.top + py);
  view.touched = Math.abs(view.zoom - view.fitZoom) > DIAGRAM_ZOOM_TOUCHED_EPSILON;
  diagramFrameMinimapUpdate(view);
}
function diagramFrameMinimapBuild(view) {
  const { card, layout } = view;
  card.textContent = '';
  view.minimapView = null;
  if (!layout) return;
  const size =
    DIAGRAM_MINIMAP_SIZE[diagramFrameIsFull(view) ? 'full' : view.narrow ? 'narrow' : 'normal'];
  const scale = Math.min(size.width / layout.w, size.height / layout.h);
  const svg = document.createElementNS(SCH_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 ' + layout.w + ' ' + layout.h);
  svg.setAttribute('width', Math.max(1, Math.round(layout.w * scale)));
  svg.setAttribute('height', Math.max(1, Math.round(layout.h * scale)));
  layout.e.forEach((edge) => {
    diagramSvgEl('path', { d: edge.tr.getAttribute('d'), class: 'mc-e' }, { parent: svg });
  });
  (layout.nodeRects || []).forEach((node) => {
    diagramSvgEl(
      'rect',
      {
        x: node.x,
        y: node.y,
        width: node.w,
        height: node.h,
        rx: DIAGRAM_MINIMAP_NODE_RADIUS_PX,
        class: 'mc-n',
      },
      { parent: svg }
    );
  });
  view.minimapView = diagramSvgEl(
    'rect',
    { class: 'mc-v', x: 0, y: 0, width: 0, height: 0 },
    { parent: svg }
  );
  card.appendChild(svg);
  diagramFrameMinimapUpdate(view);
}
function diagramFrameMinimapUpdate(view) {
  const { frame, card, layout, minimapView } = view;
  if (!layout || !minimapView) return;
  const overflows =
    frame.scrollWidth > frame.clientWidth + DIAGRAM_SCROLL_EPSILON_PX ||
    (!view.narrow && frame.scrollHeight > frame.clientHeight + DIAGRAM_SCROLL_EPSILON_PX);
  card.hidden = !overflows;
  if (!overflows) return;
  const svgRect = layout.svg.getBoundingClientRect();
  const frameRect = frame.getBoundingClientRect();
  const frameX = Math.max(0, (frameRect.left - svgRect.left) / view.zoom);
  const frameY = Math.max(0, (frameRect.top - svgRect.top) / view.zoom);
  minimapView.setAttribute('x', frameX);
  minimapView.setAttribute('y', frameY);
  minimapView.setAttribute(
    'width',
    Math.max(0, Math.min(layout.w - frameX, frame.clientWidth / view.zoom))
  );
  minimapView.setAttribute(
    'height',
    Math.max(0, Math.min(layout.h - frameY, frame.clientHeight / view.zoom))
  );
}
function diagramFrameMinimapAim(view, event) {
  const { frame, layout } = view;
  const rect = view.card.firstChild.getBoundingClientRect();
  const px = ((event.clientX - rect.left) / rect.width) * layout.w;
  const py = ((event.clientY - rect.top) / rect.height) * layout.h;
  const svgRect = layout.svg.getBoundingClientRect();
  const frameRect = frame.getBoundingClientRect();
  frame.scrollLeft += svgRect.left + px * view.zoom - (frameRect.left + frame.clientWidth / 2);
  frame.scrollTop += svgRect.top + py * view.zoom - (frameRect.top + frame.clientHeight / 2);
}
function diagramFrameRelayout(view) {
  const { frame } = view;
  const frameWidth = frame.clientWidth;
  if (!frameWidth) return;
  view.narrow = frameWidth <= DIAGRAM_NARROW_MAX_PX;
  view.layout = view.build(view.narrow, frameWidth);
  view.box.st = view.layout;
  frame.textContent = '';
  frame.appendChild(view.layout.svg);
  view.leg.textContent = '';
  view.leg.appendChild(diagramRenderLegend(view.layout));
  diagramFrameMinimapBuild(view);
  view.touched = false;
  diagramFrameFit(view);
  if (view.onMount) view.onMount(view.layout);
}
function diagramFrameCreate(build, onMount) {
  const view = {
    build,
    onMount,
    box: el('div', 'sy-sch-b'),
    zone: el('div', 'sy-sch-zone'),
    frame: el('div', 'sy-sch-cadre'),
    card: el('div', 'sy-sch-carte'),
    foot: el('div', 'sy-sch-pied'),
    leg: el('div', 'sy-sch-legende'),
    tools: el('div', 'sy-sch-outils'),
    zoom: 1,
    fitZoom: 1,
    panStart: null,
    touched: false,
    width: 0,
    top: 0,
    narrow: null,
    layout: null,
    minimapView: null,
    touchPoints: {},
    pinch: null,
    minimapDragging: false,
    fullscreen: null,
  };
  view.zone.appendChild(view.frame);
  view.zone.appendChild(view.card);
  view.box.appendChild(view.zone);
  view.foot.appendChild(view.leg);
  view.foot.appendChild(view.tools);
  view.box.appendChild(view.foot);
  view.card.hidden = true;
  view.card.setAttribute('aria-hidden', 'true');
  view.fullscreen = rkToggleFullscreen(view.box, () => {
    view.touched = false;
    diagramFrameMinimapBuild(view);
    requestAnimationFrame(() => {
      if (view.layout) diagramFrameFit(view);
    });
  });
  return view;
}
function diagramFrameBindMinimap(view) {
  const { card, frame } = view;
  card.addEventListener('pointerdown', (event) => {
    if (!view.layout) return;
    event.preventDefault();
    event.stopPropagation();
    card.setPointerCapture(event.pointerId);
    view.minimapDragging = true;
    diagramFrameMinimapAim(view, event);
  });
  card.addEventListener('pointermove', (event) => {
    if (view.minimapDragging) diagramFrameMinimapAim(view, event);
  });
  card.addEventListener('pointerup', () => {
    view.minimapDragging = false;
  });
  frame.addEventListener('scroll', () => diagramFrameMinimapUpdate(view), { passive: true });
}
function diagramFrameAddTools(view) {
  const buttons = [
    {
      label: '−',
      ariaLabel: 'Réduire',
      onClick: () => diagramFrameZoomTo(view, view.zoom / DIAGRAM_ZOOM_STEP),
    },
    {
      label: '+',
      ariaLabel: 'Agrandir',
      onClick: () => diagramFrameZoomTo(view, view.zoom * DIAGRAM_ZOOM_STEP),
    },
    {
      label: 'Ajuster',
      ariaLabel: 'Tout voir',
      onClick: () => {
        view.touched = false;
        diagramFrameFit(view);
      },
    },
  ];
  view.tools.appendChild(view.fullscreen.bPlein);
  buttons.forEach(({ label, ariaLabel, onClick }) => {
    const button = rkButton(label, { onClick: onClick });
    button.setAttribute('aria-label', ariaLabel);
    view.tools.appendChild(button);
  });
  view.tools.appendChild(view.fullscreen.bFermer);
}
function diagramFramePoint(view, event) {
  const rect = view.frame.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}
function diagramFrameBindZoomGestures(view) {
  const { frame } = view;
  frame.addEventListener(
    'wheel',
    (event) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const point = diagramFramePoint(view, event);
      diagramFrameZoomTo(
        view,
        view.zoom * Math.exp(-event.deltaY * DIAGRAM_WHEEL_ZOOM_RATE),
        point.x,
        point.y
      );
    },
    { passive: false }
  );
  if (!view.safari) return;
  let gestureStartZoom = 1;
  frame.addEventListener('gesturestart', (event) => {
    event.preventDefault();
    gestureStartZoom = view.zoom;
  });
  frame.addEventListener('gesturechange', (event) => {
    event.preventDefault();
    const point = diagramFramePoint(view, event);
    diagramFrameZoomTo(view, gestureStartZoom * event.scale, point.x, point.y);
  });
  frame.addEventListener('gestureend', (event) => {
    event.preventDefault();
  });
}
function diagramFramePointerDown(view, event) {
  const { frame, touchPoints } = view;
  if (event.pointerType === 'touch') {
    if (view.safari) return;
    touchPoints[event.pointerId] = { x: event.clientX, y: event.clientY };
    const ids = Object.keys(touchPoints);
    if (ids.length === 2) {
      const first = touchPoints[ids[0]];
      const second = touchPoints[ids[1]];
      view.pinch = {
        distance: Math.hypot(first.x - second.x, first.y - second.y) || 1,
        zoom: view.zoom,
      };
    }
    return;
  }
  if (
    event.pointerType !== 'mouse' ||
    event.button !== 0 ||
    event.target.closest('.sc-n,.sc-e,.sc-et')
  )
    return;
  view.panStart = {
    x: event.clientX,
    y: event.clientY,
    scrollLeft: frame.scrollLeft,
    scrollTop: frame.scrollTop,
  };
  frame.setPointerCapture(event.pointerId);
  frame.classList.add('glisse');
}
function diagramFramePointerMove(view, event) {
  const { frame, touchPoints, panStart } = view;
  if (touchPoints[event.pointerId]) {
    touchPoints[event.pointerId] = { x: event.clientX, y: event.clientY };
    const ids = Object.keys(touchPoints);
    if (view.pinch && ids.length === 2) {
      const first = touchPoints[ids[0]];
      const second = touchPoints[ids[1]];
      const rect = frame.getBoundingClientRect();
      diagramFrameZoomTo(
        view,
        (view.pinch.zoom * Math.hypot(first.x - second.x, first.y - second.y)) /
          view.pinch.distance,
        (first.x + second.x) / 2 - rect.left,
        (first.y + second.y) / 2 - rect.top
      );
    }
    return;
  }
  if (!panStart) return;
  frame.scrollLeft = panStart.scrollLeft - (event.clientX - panStart.x);
  frame.scrollTop = panStart.scrollTop - (event.clientY - panStart.y);
}
function diagramFrameBindPointers(view) {
  const { frame } = view;
  frame.addEventListener('pointerdown', (event) => diagramFramePointerDown(view, event));
  frame.addEventListener('pointermove', (event) => diagramFramePointerMove(view, event));
  ['pointerup', 'pointercancel'].forEach((type) => {
    frame.addEventListener(type, (event) => {
      delete view.touchPoints[event.pointerId];
      if (Object.keys(view.touchPoints).length < 2) view.pinch = null;
      view.panStart = null;
      frame.classList.remove('glisse');
    });
  });
}
function diagramFrameObserve(view) {
  const { frame } = view;
  if (window.ResizeObserver)
    new ResizeObserver(() => {
      const frameWidth = frame.clientWidth;
      if (!frameWidth) return;
      const crossed = frameWidth <= DIAGRAM_NARROW_MAX_PX !== view.narrow;
      const turned =
        view.narrow && Math.abs(frameWidth - view.width) >= DIAGRAM_RELAYOUT_WIDTH_DELTA_PX;
      if (!view.layout || crossed || turned) diagramFrameRelayout(view);
      else if (
        !view.touched &&
        (frameWidth !== view.width ||
          (diagramFrameIsFull(view) && view.zone.clientHeight !== view.top))
      )
        diagramFrameFit(view);
      else diagramFrameMinimapUpdate(view);
    }).observe(frame);
  else requestAnimationFrame(() => diagramFrameRelayout(view));
  if (document.fonts && document.fonts.status !== 'loaded')
    document.fonts.ready.then(() => {
      if (view.layout) diagramFrameRelayout(view);
    });
}
function diagramRenderFrame(build, onMount) {
  const view = diagramFrameCreate(build, onMount);
  view.safari = 'ongesturestart' in window;
  diagramFrameBindMinimap(view);
  diagramFrameAddTools(view);
  diagramFrameBindZoomGestures(view);
  diagramFrameBindPointers(view);
  diagramFrameObserve(view);
  return view.box;
}
function diagramRenderRoutine(service, registry) {
  const comps = {};
  const all = {};
  (registry.components || []).forEach((component) => {
    all[component.id] = component;
  });
  const edges = (service.flow || []).map((flowMap) => {
    const edgeObj = {};
    for (const key in flowMap) edgeObj[key] = flowMap[key];
    edgeObj.__owner = service.id;
    return edgeObj;
  });
  edges.forEach((routineEdge) => {
    [routineEdge.from, routineEdge.to].forEach((id) => {
      if (all[id]) comps[id] = all[id];
    });
  });
  if (all[service.id]) comps[service.id] = all[service.id];
  const steps = (service.workflow || []).map((workflowMap) => ({
    id: workflowMap.id,
    at: workflowMap.at,
    label: workflowMap.label,
    where: workflowMap.where,
    __owner: service.id,
  }));
  return {
    comps: Object.keys(comps).map((key) => comps[key]),
    edges: edges,
    steps: steps,
  };
}
function diagramRenderSteps(service, registry) {
  const rs = (service.run || {}).steps || {};
  const ol = el('ol', 'sy-sch-et');
  const comps = {};
  (registry.components || []).forEach((component) => {
    comps[component.id] = component;
  });
  (service.workflow || []).forEach((workflowStep, i) => {
    const rr = rs[workflowStep.id] || {};
    const li = el('li');
    const component = comps[workflowStep.at];
    const tx = el('span');
    if (rr.state) li.dataset.etat = rr.state;
    li.appendChild(el('i', 'sy-sch-num', String(i + 1)));
    tx.appendChild(el('b', null, workflowStep.label));
    tx.appendChild(
      el(
        'small',
        null,
        [
          (registry.places || {})[workflowStep.where] || workflowStep.where,
          component ? component.label : '',
        ]
          .filter(Boolean)
          .join(' · ')
      )
    );
    (service.flow || [])
      .filter((stepFilter) => stepFilter.step === workflowStep.id)
      .forEach((flowEdge) => {
        tx.appendChild(el('small', 'sy-sch-lien', flowEdge.label));
      });
    li.appendChild(tx);
    if (rr.state === 'failed') {
      li.appendChild(rkStatusBadge('Échec', 'rouge'));
      if (rr.detail) tx.appendChild(el('small', 'sy-et-x', rr.detail));
    }
    ol.appendChild(li);
  });
  return ol;
}
function diagramRunInfo(service, registry) {
  const run = service.run || {};
  const stepRuns = run.steps || {};
  const failed = (service.workflow || []).some(
    (failedStep) => (stepRuns[failedStep.id] || {}).state === 'failed'
  );
  const running = (service.workflow || []).some(
    (runningStep) => (stepRuns[runningStep.id] || {}).state === 'running'
  );
  let info = '';
  if (running && run.time)
    info =
      'en cours depuis ' + rkDuration((registry.now || Date.now() / SCH_MS_PER_SECOND) - run.time);
  else if (run.time)
    info =
      (run.source === 'deploy' ? 'dernière mise en production ' : 'dernier passage ') +
      rkWhen(run.time);
  if (service.status === 'failed' && !failed) info = 'dernier passage en échec, étape inconnue';
  return info;
}
function diagramBindInteractions(st, service, registry) {
  diagramNodeState(st, SYS_STATE.data || registry);
  const open = (target) => {
    const node = target.closest && target.closest('.sc-n');
    if (node) {
      openDiagramComponentModal(st.c[node.getAttribute('data-k')], SYS_STATE.data || registry);
      return true;
    }
    const edgeEl = target.closest && target.closest('.sc-e,.sc-et');
    const edge = edgeEl && st.e[+edgeEl.getAttribute('data-i')];
    if (edge) {
      openDiagramEdgeModal(edge.a, SYS_STATE.data || registry, service);
      return true;
    }
    return false;
  };
  st.svg.addEventListener('click', (clickEvent) => {
    open(clickEvent.target);
  });
  st.svg.addEventListener('keydown', (keydownEvent) => {
    if ((keydownEvent.key === 'Enter' || keydownEvent.key === ' ') && open(keydownEvent.target))
      keydownEvent.preventDefault();
  });
  ['mouseover', 'mouseout'].forEach((type) => {
    st.svg.addEventListener(type, (svgEvent) => {
      const pill = svgEvent.target.closest && svgEvent.target.closest('.sc-et');
      const edge = pill && st.e[+pill.getAttribute('data-i')];
      if (edge) edge.g.classList.toggle('survol', type === 'mouseover');
    });
  });
}
const DIAGRAM_DRAWN_EVENT = 'schema-dessine';
function openDiagramModal(service, registry) {
  if (!(service.flow || []).length || !(registry.components || []).length)
    return sysRenderFlow(service, registry);
  const routine = diagramRenderRoutine(service, registry);
  const box = el('div', 'sy-flux-b');
  const head = el('div', 'rk-jr-t');
  const info = diagramRunInfo(service, registry);
  head.appendChild(el('h3', null, 'Schéma'));
  if (info) head.appendChild(el('small', null, info));
  box.appendChild(head);
  const frame = diagramRenderFrame(
    (narrow, width) =>
      diagramRenderSvg({
        routine,
        registry,
        service,
        options: {
          etroit: narrow,
          F: width,
          nw: narrow
            ? Math.max(
                SCH_NARROW_NODE_MIN_PX,
                Math.min(SCH_NARROW_NODE_MAX_PX, width - SCH_NARROW_NODE_MARGIN_PX)
              )
            : 0,
        },
      }),
    (st) => {
      diagramBindInteractions(st, service, registry);
      box.dispatchEvent(new Event(DIAGRAM_DRAWN_EVENT));
    }
  );
  box.appendChild(frame);
  sysSubscribe(frame, (dd) => {
    if (frame.st) diagramNodeState(frame.st, dd);
  });
  if ((service.workflow || []).length) box.appendChild(diagramRenderSteps(service, registry));
  return box;
}
function openDiagramComponentModal(component, registry) {
  const par = {};
  (registry.services || []).forEach((serviceItem) => {
    par[serviceItem.id] = serviceItem;
  });
  const parEntry = par[component.entry || component.id];
  const hostFilter =
    (registry.hosts || []).filter((hostEntry) => hostEntry.id === component.host)[0] || {};
  const qui = (registry.services || []).filter((serviceFilter) =>
    (serviceFilter.flow || []).some(
      (flowSome) => flowSome.from === component.id || flowSome.to === component.id
    )
  );
  const layer = (registry.layers || []).filter(
    (layerFilter) => layerFilter.id === component.layer
  )[0];
  rkOpenSheetModal({
    title: component.label,
    subtitle: hostFilter.label || component.host,
    footer: parEntry
      ? rkButton('Ouvrir la routine', {
          onClick: () => {
            openSystemModal(parEntry, registry);
          },
        })
      : null,
    fill: (sheetBody) => {
      sheetBody.classList.add('sy-fiche');
      rkSheetRows(sheetBody, [
        { label: 'Type', value: SCH_KIND[component.kind] || component.kind },
        { label: 'État', value: parEntry ? sysLabelBadge(parEntry).label : '' },
        { label: 'Compte', value: component.account || '' },
        { label: 'Couche', value: layer ? layer.label : '' },
        { label: 'Détail', value: component.detail || '' },
        { label: 'Port', value: component.port || '' },
        { label: 'Chemin', value: component.path || '' },
        {
          label: 'Unité',
          value:
            parEntry && parEntry.where === 'server' && parEntry.kind !== 'on-demand'
              ? parEntry.id + (parEntry.timer ? ' · ' + parEntry.timer : '')
              : '',
        },
        { label: 'Installé par', value: parEntry ? parEntry.installer : '' },
        { label: 'Journal', value: parEntry ? parEntry.logs : '' },
        { label: 'Retour arrière', value: parEntry ? parEntry.rollback : '' },
        { label: 'Routines', value: qui.map((labelMap) => labelMap.label).join(' · ') },
      ]);
    },
  });
}
function openDiagramEdgeModal(modalArc, registry, service) {
  const comps = {};
  const hh = {};
  const wf = service.workflow || [];
  (registry.components || []).forEach((componentEntry) => {
    comps[componentEntry.id] = componentEntry;
  });
  (registry.hosts || []).forEach((hostEntry) => {
    hh[hostEntry.id] = hostEntry;
  });
  rkOpenSheetModal({
    title: modalArc.txt,
    subtitle: service.label,
    footer: rkButton('Ouvrir la routine', {
      onClick: () => {
        openSystemModal(service, SYS_STATE.data || registry);
      },
    }),
    fill: (sheetBody) => {
      sheetBody.classList.add('sy-fiche');
      modalArc.es.forEach((modalEdge) => {
        const fromComp = comps[modalEdge.from] || { label: modalEdge.from };
        const toComp = comps[modalEdge.to] || { label: modalEdge.to };
        const modeSelect = SCH_MODES[diagramMode(modalEdge, fromComp, toComp)] || SCH_MODES.write;
        const stepPosition = wf.map((workflowStep) => workflowStep.id).indexOf(modalEdge.step);
        rkSheetRows(sheetBody, [
          { label: 'Lien', value: modalArc.es.length > 1 ? diagramProtocol(modalEdge) : '' },
          {
            label: 'Sens',
            value:
              modeSelect[0] + ' : ' + fromComp.label + ' ' + modeSelect[1] + ' ' + toComp.label,
          },
          { label: 'De', value: fromComp.label + ' · ' + diagramDot(fromComp, hh) },
          { label: 'Vers', value: toComp.label + ' · ' + diagramDot(toComp, hh) },
          { label: 'Détail', value: modalEdge.label },
          {
            label: 'Étape',
            value: stepPosition >= 0 ? stepPosition + 1 + '. ' + wf[stepPosition].label : '',
          },
        ]);
      });
    },
  });
}
