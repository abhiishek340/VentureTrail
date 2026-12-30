"use strict";
/* Light, dark or whatever the system uses. This runs before the page is drawn, so the wrong colours never show.
   The choice is kept in a cookie because the address has a new port each time, and other storage belongs to one port. */
const theme = (() => {
  const night = matchMedia("(prefers-color-scheme: dark)"), saved = document.cookie.match(/(?:^|; )vt-theme=(light|dark)/);
  let choice = saved ? saved[1] : "system";
  const apply = () => {
    document.documentElement.dataset.theme = choice === "system" ? (night.matches ? "dark" : "light") : choice;
    dispatchEvent(new Event("themechange"));
  };
  night.addEventListener("change", apply);
  apply();
  return {
    get choice() { return choice; },
    set choice(name) {
      choice = name;
      document.cookie = `vt-theme=${name}; path=/; SameSite=Strict; max-age=${name === "system" ? 0 : 31536000}`;
      apply();
    },
  };
})();
