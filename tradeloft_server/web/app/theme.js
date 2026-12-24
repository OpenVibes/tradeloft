// The colours and the look are set before anything is drawn. Both are kept on this device only.
(() => {
  const root = document.documentElement, light = matchMedia("(prefers-color-scheme: light)"), BAR = { loft: "#14343b", white: "#ffffff", black: "#000000" };
  const kept = (k) => { try { return localStorage[k]; } catch { return undefined; } };
  const apply = () => {
    const was = root.dataset.theme + root.dataset.look, t = kept("theme") || "loft", now = t === "device" ? (light.matches ? "white" : "black") : t;
    root.dataset.theme = now in BAR ? now : "loft"; root.dataset.look = kept("simple") === "1" ? "simple" : "full";
    document.querySelector("meta[name=theme-color]").content = BAR[root.dataset.theme];
    return was !== root.dataset.theme + root.dataset.look;
  };
  const again = () => { if (apply()) dispatchEvent(new Event("theme")); };
  apply(); addEventListener("retheme", again); addEventListener("storage", again); light.addEventListener("change", again);
})();
