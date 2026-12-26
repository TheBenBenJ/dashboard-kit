const WORKFLOW_STORAGE_KEY = 'sy:workflow';
function workflowServices(data) {
  if (!(data.components || []).length) return [];
  return (data.services || []).filter((service) => (service.flow || []).length);
}
function workflowSubtitle(service) {
  const steps = (service.workflow || []).length;
  return [
    routineSchedule(service.schedule),
    steps ? steps + (steps > 1 ? '\u00a0étapes' : '\u00a0étape') : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
function workflowOpenChooser(shownId, onChoose) {
  rkOpenSheetModal({
    title: 'Choisir un workflow',
    className: 'wf-chooser',
    fill: (panel, close) => {
      const list = el('div', 'rt-cards');
      const row = (service) =>
        rkChoiceRow({
          picture: routinePicture(service),
          title: rkFormatNbsp(sysFormatRoutineLabel(service.label)),
          subtitle: workflowSubtitle(service),
          selected: service.id === shownId,
          className: 'rt-li',
          onSelect: () => {
            close();
            onChoose(service.id);
          },
        });
      const draw = () => {
        const groups = routineGroups(workflowServices(SYS_STATE.data), search.value);
        const card = ({ title, content }) => rkColumn(title, content);
        const makeList = (group) => rkChoiceList([], { label: group.subject.title });
        list.replaceChildren(
          ...routineColumns(groups, { row, card, makeList, empty: 'Aucun workflow à ce nom.' })
        );
      };
      const search = rkSearchField({ label: 'Chercher un workflow', onInput: draw });
      draw();
      panel.append(search, list);
    },
  });
}
function workflowDiagramCard(service, diagram, onChoose) {
  return rkCard({
    title: rkFormatNbsp(sysFormatRoutineLabel(service.label)),
    mark: routinePicture(service),
    sky: routineSubject(service).sky,
    description: sysFormatRoutineLabel(service.description),
    side: [
      workflowSubtitle(service),
      rkButton('Choisir un workflow', {
        primary: true,
        onClick: () => workflowOpenChooser(service.id, onChoose),
      }),
    ],
    content: diagram,
  });
}
function workflowShow(screen, id) {
  const data = SYS_STATE.data;
  const service = workflowServices(data).find((candidate) => candidate.id === id);
  if (!service) return false;
  const diagram = openDiagramModal(service, data);
  diagram.classList.add('wf-diagram');
  const onChoose = (chosenId) => {
    workflowShow(screen, chosenId);
    window.scrollTo(0, 0);
  };
  const cards = [workflowDiagramCard(service, diagram, onChoose)];
  const steps = diagram.querySelector('.sy-sch-et');
  if (steps) cards.push(rkCard({ title: 'Étapes', sky: 'rk-sky-horizon', content: steps }));
  const settle = rkHoldLoading(diagram, { key: 'schema:' + id, guess: [{ rows: 12 }] });
  diagram.addEventListener(DIAGRAM_DRAWN_EVENT, () => settle(true), { once: true });
  screen.replaceChildren(...cards);
  writeStorage(WORKFLOW_STORAGE_KEY, id);
  return true;
}
function workflowShowFirst(screen, data) {
  const [firstGroup] = routineGroups(workflowServices(data), '');
  [SYS_STATE.pendingWorkflow, readStorage(WORKFLOW_STORAGE_KEY), firstGroup.services[0].id].some(
    (id) => id && workflowShow(screen, id)
  );
  SYS_STATE.pendingWorkflow = '';
}
function renderWorkflowsScreen() {
  const root = sysCreateBlock(
    'rt wf',
    (screen, data) => {
      const isEmpty = !workflowServices(data).length;
      hideEnclosingBlock(screen, isEmpty);
      if (isEmpty || screen.firstChild) return;
      SYS_STATE.goToWorkflow = (id) => workflowShow(screen, id);
      workflowShowFirst(screen, data);
    },
    { key: 'workflows', guess: [{ cards: [[12]] }, { cards: [[4]] }] }
  );
  root.classList.remove('carte');
  return root;
}
