/** The components of the page (`/page.js`), for the modules: the screens of the kit are made of the same ones. */

const page = () => window.DashboardPage;

export const kit = () => page().kit;
export const ui = () => page().ui;
export const startPage = (data) => page().start(data);
export const openScreen = (id) => page().open(id);
