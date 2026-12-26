const PROGRAM_SESSION_KEYS = ['seance', 'cat', 'teinte', 'adapte'];
function programDayTargets(ctx) {
  return ctx.week.map((day) => ({
    date: day.date,
    day: day.jour,
    num: String(day.num),
    today: Boolean(day.auj),
    disabled: Boolean(day.passe || day.seance || day.fait),
  }));
}
function programDayMovable(day) {
  return Boolean(SYNC_ENABLED && day.seance && !day.passe && !day.fait && !day.agenda);
}
function programSend(body) {
  return fetch('/weekly-workout', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).then(
    (response) =>
      response.json().then((reply) => {
        if (!reply.ok) throw new Error(reply.erreur || 'refusé par le serveur');
        return reply;
      }),
    () => {
      throw new Error('serveur injoignable');
    }
  );
}
function programRedraw(ctx, name) {
  const shown = ctx.programBlock.cardShown;
  if (shown?.isConnected) shown.replaceWith(rkWorkoutProgram(ctx.programBlock, name));
}
function programLift(week, name) {
  const day = week.find((entry) => entry.seance === name && !entry.agenda);
  const session = {};
  if (!day) return session;
  PROGRAM_SESSION_KEYS.forEach((key) => {
    session[key] = day[key];
    day[key] = null;
  });
  return session;
}
function programApply(ctx, { body, change, done, undo, name }) {
  const { programBlock } = ctx;
  const before = programBlock.semaine.map((day) => ({ ...day }));
  change(programBlock.semaine);
  programRedraw(ctx, name);
  return programSend(body)
    .then(() => rkUndoBar(done, undo))
    .catch((error) => {
      programBlock.semaine = before;
      programRedraw(ctx, body.nom);
      rkUndoBar('« ' + body.nom + ' » : ' + error.message + '.');
    });
}
function programMove(ctx, name, date, session) {
  const from = ctx.programBlock.semaine.find((day) => day.seance === name && !day.agenda);
  return programApply(ctx, {
    body: { action: 'deplacer', nom: name, vers: date },
    change: (week) => {
      const moved = session || programLift(week, name);
      Object.assign(
        week.find((day) => day.date === date),
        moved,
        { adapte: null }
      );
    },
    name,
    done: name + ' : ' + rkShortDate(date),
    undo: () => (from ? programMove(ctx, name, from.date) : programCancel(ctx, name)),
  });
}
function programCancel(ctx, name) {
  const { date } = ctx.programBlock.semaine.find((day) => day.seance === name && !day.agenda);
  let lifted = {};
  return programApply(ctx, {
    body: { action: 'retirer', nom: name },
    change: (week) => {
      lifted = programLift(week, name);
    },
    done: name + ' annulée',
    undo: () => programMove(ctx, name, date, lifted),
  });
}
function programPlan(ctx, choice, date) {
  const { programBlock } = ctx;
  return programSend({ action: 'planifier', nom: choice.nom, vers: date }).then(({ nom }) => {
    if (!programBlock.seances.some((session) => session.nom === nom)) {
      const known = programBlock.seances.find((session) => session.nom === choice.nom);
      programBlock.seances.push({ exercices: [], ...known, nom, cat: choice.cat });
    }
    programLift(programBlock.semaine, nom);
    const day = programBlock.semaine.find((entry) => entry.date === date);
    Object.assign(day, { seance: nom, cat: choice.cat });
    programRedraw(ctx, nom);
    rkUndoBar(nom + ' : ' + rkShortDate(date), () => programCancel(ctx, nom));
  });
}
function programOpenPlanning(ctx) {
  const days = programDayTargets(ctx);
  let date = days.find((day) => !day.disabled).date;
  rkOpenSheetModal({
    title: 'Planifier une séance',
    fill(area, dismiss) {
      const status = el('div', 'note');
      status.setAttribute('role', 'status');
      const choose = (choice) =>
        programPlan(ctx, choice, date).then(dismiss, (error) => {
          status.textContent = 'Pas planifiée : ' + error.message + '.';
        });
      area.appendChild(
        rkDayChoices(days, date, (chosen) => {
          date = chosen;
        })
      );
      area.appendChild(status);
      [
        ['Ton programme', (choice) => choice.programme],
        ['Déjà faites', (choice) => !choice.programme],
      ].forEach(([title, isListed]) => {
        const choices = (ctx.programBlock.choix || []).filter(isListed);
        if (choices.length) area.appendChild(programChoiceList(title, choices, choose));
      });
    },
  });
}
function programChoiceList(title, choices, onChoose) {
  const part = el('div', 'rk-program-choices');
  part.appendChild(el('h5', null, title));
  const list = part.appendChild(el('ul', 'rk-liste'));
  choices.forEach((choice) => {
    list.appendChild(
      rkListRow({
        picture: rkSportIcon(choice.cat, choice.nom),
        title: choice.nom.replace(/^Séance /, ''),
        subtitle: choice.cat === 'cardio' ? 'Cardio' : 'Musculation',
        onOpen: () => onChoose(choice),
      })
    );
  });
  return part;
}
function programBindDrag(ctx) {
  const nodes = [...ctx.strip.children];
  nodes.forEach((node, index) => {
    node.classList.toggle('rk-day-source', programDayMovable(ctx.week[index]));
  });
  rkBindDayDrag(ctx.strip, {
    pick(target) {
      const day = ctx.week[nodes.findIndex((node) => node.contains(target))];
      if (!day || !programDayMovable(day)) return null;
      const days = programDayTargets(ctx).map((entry, index) => ({ ...entry, node: nodes[index] }));
      return {
        label: day.seance.replace(/^Séance /, ''),
        days,
        onDrop: (date) => programMove(ctx, day.seance, date),
      };
    },
  });
}
function programAppendActions(ctx, actions) {
  if (!SYNC_ENABLED) return;
  const free = programDayTargets(ctx).filter((day) => !day.disabled);
  const day = ctx.week.find((entry) => entry.seance === ctx.selectedName && !entry.agenda);
  if (free.length && ctx.programBlock.choix?.length)
    actions.appendChild(rkButton('Planifier', { onClick: () => programOpenPlanning(ctx) }));
  if (!day || !programDayMovable(day)) return;
  if (free.length)
    actions.appendChild(rkButton('Déplacer', { onClick: () => programOpenMove(ctx, day) }));
  actions.appendChild(
    rkButton('Annuler', {
      ariaLabel: 'Annuler la séance ' + day.seance,
      onClick: () => programCancel(ctx, day.seance),
    })
  );
}
function programOpenMove(ctx, day) {
  rkOpenSheetModal({
    title: day.seance,
    subtitle: rkShortDate(day.date),
    fill(area, dismiss) {
      area.appendChild(
        rkDayChoices(programDayTargets(ctx), day.date, (date) => {
          dismiss();
          programMove(ctx, day.seance, date);
        })
      );
    },
  });
}
