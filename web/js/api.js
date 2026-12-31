/** Talks to the server and holds the last state it sent. */

/** Everything the page draws, as `GET /api/state` gives it. */
export const store = { state: null };

/** Raised when the session is closed: the application goes back to the password. */
export class SignedOut extends Error {}

async function read(response) {
  const body = await response.json().catch(() => ({}));
  if (response.status === 401) throw new SignedOut('session fermée');
  if (!response.ok) throw new Error(body.error || body.erreur || 'le Dashboard ne répond pas');
  return body;
}

async function call(address, options) {
  let response;
  try {
    response = await fetch(address, options);
  } catch {
    throw new Error('le Dashboard est injoignable');
  }
  return read(response);
}

export const get = (path) => call(window.KIT_BASE + path);

const sent = (body, guard) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json', [guard]: '1' },
  body: JSON.stringify(body),
});

export const post = (path, body = {}) =>
  call(window.KIT_BASE + path, sent(body, 'X-Dashboard-Kit'));

/** The program that shows the day (`engine/`), at its own addresses: reads without a `body`, else changes. */
export const askProgram = (path, body) => call(path, body && sent(body, 'X-Dashboard'));

let asked = 0;
let shown = 0;

/** Reads the state again. Two readings may cross each other: an older answer never replaces a newer one. */
export async function reload() {
  asked += 1;
  const turn = asked;
  const state = await get('/api/state');
  if (turn > shown) {
    shown = turn;
    store.state = state;
  }
  return store.state;
}

/** Tells that something was plugged in, changed or taken away: the page then reads its data again. */
export const changes = new EventTarget();
export const announce = () => changes.dispatchEvent(new Event('change'));

/** Runs an action, then reads the state it left, failed or not: a service that refuses is a change too. */
export async function change(path, body) {
  try {
    return await post(path, body);
  } finally {
    await reload();
    announce();
  }
}

export const capability = (id) => store.state.capabilities.find((item) => item.id === id);
export const provider = (id) => store.state.providers.find((item) => item.id === id);
export const connectionsOf = (id) => store.state.connections.filter((c) => c.capability === id);

/** What the program that shows the day has without the kit (`kit/engine_sources.py`), and how it is said. */
export const engineSources = () => store.state.engineSources;
export const IN_ENGINE = 'Actif dans le moteur';

/** The brands that already serve a capability there. */
export function engineBrandsOf(id) {
  const { brands, used } = engineSources();
  const { label } = capability(id);
  return store.state.brands.filter(
    (item) => brands[item.id]?.includes(label) || used[item.id]?.includes(id),
  );
}
