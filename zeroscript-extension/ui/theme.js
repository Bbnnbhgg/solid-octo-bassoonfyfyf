/* Shared by popup and content scripts. No access to the host's settings. */
(() => {
  "use strict";
  const picker = location.protocol === "chrome-extension:" ? document.getElementById("zs-theme") : null;
  const normalize = value => value === "classic" ? "classic" : "doomsday";
  let saved = "doomsday";
  let changed = false;
  function apply(value) {
    saved = normalize(value);
    document.documentElement.dataset.zsTheme = saved;
    if (picker) picker.value = saved;
  }
  apply(saved);
  if (!globalThis.chrome?.storage?.local) return;
  chrome.storage.onChanged?.addListener((changes, area) => {
    if (area !== "local" || !changes.zsTheme) return;
    changed = true;
    apply(changes.zsTheme.newValue);
  });
  chrome.storage.local.get("zsTheme", data => {
    if (!chrome.runtime.lastError && !changed) apply(data?.zsTheme);
    if (picker) picker.disabled = false;
  });
  picker?.addEventListener("change", () => {
    const value = normalize(picker.value);
    picker.disabled = true;
    chrome.storage.local.set({ zsTheme: value }, () => {
      picker.disabled = false;
      const failed = Boolean(chrome.runtime.lastError);
      apply(failed ? saved : value);
      document.getElementById("zs-theme-error").hidden = !failed;
    });
  });
})();
