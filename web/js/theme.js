// Applies the light or the dark theme: the one the visitor chose, or else the one of the system.
// This is the only script that isn't a module. Modules run after the page is first drawn, so a saved
// choice would show for a moment in the wrong colors.

{
  const SAVED_THEME = "theme";
  const systemIsDark = matchMedia("(prefers-color-scheme: dark)");
  let chosenTheme = readSavedTheme();
  let button;

  showTheme();
  systemIsDark.addEventListener("change", showTheme);
  document.addEventListener("DOMContentLoaded", () => {
    button = document.querySelector("#switch-theme");
    button.addEventListener("click", switchTheme);
    button.hidden = false;
    showTheme();
  });

  function switchTheme() {
    chosenTheme = otherTheme();
    showTheme();
    try {
      localStorage.setItem(SAVED_THEME, chosenTheme);
    } catch {
      // The browser blocks storage, so the choice only lasts for this visit.
    }
  }

  function showTheme() {
    document.documentElement.dataset.theme = currentTheme();
    if (button) button.textContent = `Use ${otherTheme()} theme`;
  }

  function currentTheme() {
    return chosenTheme ?? (systemIsDark.matches ? "dark" : "light");
  }

  function otherTheme() {
    return currentTheme() === "dark" ? "light" : "dark";
  }

  function readSavedTheme() {
    try {
      const saved = localStorage.getItem(SAVED_THEME);
      return ["light", "dark"].includes(saved) ? saved : undefined;
    } catch {
      return undefined;
    }
  }
}
