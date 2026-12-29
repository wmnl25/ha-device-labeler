// Adds "Print label" and "Preview" to Home Assistant device pages.
(() => {
  if (window.__deviceLabeler) return;
  window.__deviceLabeler = true;

  const ID = "device-labeler";
  const STORAGE_KEY = "device-labeler-printer";
  const DEFAULT_PRINTER = new URL(import.meta.url).searchParams.get("printer");
  const PRINTER_PLATFORMS = ["niimbot", "escpos_printer"];
  const DEVICE_PATH = /^\/config\/devices\/device\/([^/?#]+)/;
  const TEXT = {
    en: {
      printer: "Printer", print: "Print label", preview: "Preview", printing: "Printing…", loading: "Loading…",
      done: "Label sent", failed: "Failed", close: "Close",
      shortener_failed: "The short link failed. The QR code contains the full URL.",
      no_url: "No QR code: Home Assistant has no URL configured.",
      qr_too_big: "No QR code: it does not fit on this label. A short link needs less space.",
      roll: "size of the roll in the printer", settings: "size from the settings",
    },
    nl: {
      printer: "Printer", print: "Label printen", preview: "Voorbeeld", printing: "Printen…", loading: "Laden…",
      done: "Label verstuurd", failed: "Mislukt", close: "Sluiten",
      shortener_failed: "De korte link is mislukt. De QR-code bevat de volledige URL.",
      no_url: "Geen QR-code: Home Assistant heeft geen URL ingesteld.",
      qr_too_big: "Geen QR-code: hij past niet op dit label. Een korte link heeft minder ruimte nodig.",
      roll: "formaat van de rol in de printer", settings: "formaat uit de instellingen",
    },
  };

  const getHass = () => document.querySelector("home-assistant")?.hass;
  const t = (key) => (TEXT[getHass()?.language?.split("-")[0]] || TEXT.en)[key];
  const deviceId = () => location.pathname.match(DEVICE_PATH)?.[1];

  const style = `
    :host { position: fixed; z-index: 5; display: flex; gap: 8px;
      right: calc(16px + env(safe-area-inset-right));
      bottom: calc(16px + env(safe-area-inset-bottom)); font-family: var(--ha-font-family-body, Roboto, sans-serif); }
    :host(.raised) { bottom: calc(80px + env(safe-area-inset-bottom)); }
    select { max-width: 260px; min-height: 40px; padding: 8px 12px; border-radius: 20px; font: 14px/20px inherit;
      font-family: inherit; border: 1px solid var(--primary-color); cursor: pointer; text-overflow: ellipsis;
      background: var(--card-background-color, #fff); color: var(--primary-text-color); }
    select:focus-visible { outline: 2px solid var(--primary-text-color); outline-offset: 2px; }
    @media (max-width: 600px) { :host { left: 16px; flex-wrap: wrap; justify-content: flex-end; } }
    button { font: 500 14px/20px inherit; font-family: inherit; min-height: 40px; padding: 8px 16px; border-radius: 20px;
      border: 1px solid var(--primary-color); cursor: pointer;
      background: var(--card-background-color, #fff); color: var(--primary-color); }
    button.main { background: var(--primary-color); color: var(--text-primary-color, #fff); }
    button:disabled { cursor: default; opacity: .7; }
    button:focus-visible { outline: 2px solid var(--primary-text-color); outline-offset: 2px; }
    dialog { border: 0; border-radius: 12px; padding: 24px; max-width: min(520px, calc(100vw - 32px)); box-sizing: border-box;
      background: var(--card-background-color, #fff); color: var(--primary-text-color); }
    dialog::backdrop { background: rgba(0, 0, 0, .5); }
    img { display: block; box-sizing: border-box; width: 472px; max-width: 100%; image-rendering: pixelated; border: 1px solid var(--divider-color, #ccc); }
    .actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }`;

  function printers() {
    const hass = getHass();
    const ids = new Set(Object.values(hass.entities || {})
      .filter((entity) => PRINTER_PLATFORMS.includes(entity.platform) && entity.device_id)
      .map((entity) => entity.device_id));
    return [...ids].map((id) => hass.devices?.[id]).filter(Boolean)
      .map((item) => ({ id: item.id, name: item.name_by_user || item.name || item.id }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  // The last choice in this browser, as long as that printer still exists.
  function currentPrinter() {
    let stored = null;
    try { stored = localStorage.getItem(STORAGE_KEY); } catch { /* storage is blocked */ }
    return printers().some((item) => item.id === stored) ? stored : DEFAULT_PRINTER;
  }

  function makePrinterSelect() {
    const list = printers();
    if (list.length < 2) return null;
    const select = document.createElement("select");
    select.setAttribute("aria-label", t("printer"));
    for (const item of list) select.append(new Option(item.name, item.id));
    select.value = currentPrinter();
    select.addEventListener("change", () => {
      try { localStorage.setItem(STORAGE_KEY, select.value); } catch { /* storage is blocked */ }
    });
    return select;
  }

  async function callPrint(device, printer, preview) {
    const result = await getHass().callService(
      "device_labeler", "print", { device_id: [device], printer, preview }, undefined, false, true);
    return result.response.labels[0];
  }

  // Errors such as "printer not reachable" need more room than a button has.
  function notify(message) {
    document.querySelector("home-assistant").dispatchEvent(new CustomEvent("hass-notification", {
      detail: { message, duration: 8000 }, bubbles: true, composed: true,
    }));
  }

  function makeButton(label, main, onClick) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    if (main) button.className = "main";
    button.addEventListener("click", onClick);
    return button;
  }

  async function run(root, button, busyText, task) {
    const buttons = [...root.querySelectorAll("button")].filter((item) => item.dataset.close === undefined);
    const label = button.textContent;
    buttons.forEach((item) => { item.disabled = true; });
    button.textContent = busyText;
    let result = label;
    try {
      result = (await task()) || label;
    } catch (error) {
      result = t("failed");
      notify(error?.message || t("failed"));
    }
    button.textContent = result;
    buttons.forEach((item) => { item.disabled = false; });
    if (result !== label) setTimeout(() => { button.textContent = label; }, 2500);
  }

  async function print(device, printer) {
    const label = await callPrint(device, printer, false);
    if (label.warning) notify(t(label.warning));
    return t("done");
  }

  function showPreview(root, device, printer, label) {
    const dialog = document.createElement("dialog");
    dialog.setAttribute("aria-label", t("preview"));
    const image = document.createElement("img");
    image.src = label.image;
    image.alt = label.name;
    const size = document.createElement("p");
    const mm = (value) => value.toLocaleString(getHass()?.language);
    size.textContent = `${mm(label.width_mm)} × ${mm(label.height_mm)} mm, ${t(label.size_source)}`;
    dialog.append(image, size);
    if (label.warning) {
      const warning = document.createElement("p");
      warning.textContent = t(label.warning);
      dialog.append(warning);
    }
    const actions = document.createElement("div");
    actions.className = "actions";
    const close = makeButton(t("close"), false, () => dialog.close());
    close.dataset.close = "";
    const printButton = makeButton(t("print"), true, () =>
      run(root, printButton, t("printing"), () => print(device, printer)));
    actions.append(close, printButton);
    dialog.append(actions);
    dialog.addEventListener("close", () => dialog.remove());
    root.append(dialog);
    dialog.showModal();
  }

  function update() {
    const device = deviceId();
    const existing = document.getElementById(ID);
    // The button of the Chrome extension uses the same corner: stay above it.
    existing?.classList.toggle("raised", !!document.getElementById("niimbot-ha-labeler-button"));
    if (existing && existing.dataset.device === device) return;
    existing?.remove();
    if (!device || !getHass()?.services?.device_labeler) return;

    const host = document.createElement("div");
    host.id = ID;
    host.dataset.device = device;
    const root = host.attachShadow({ mode: "open" });
    const css = document.createElement("style");
    css.textContent = style;
    const select = makePrinterSelect();
    const chosen = () => select?.value || DEFAULT_PRINTER;
    const previewButton = makeButton(t("preview"), false, () =>
      run(root, previewButton, t("loading"), async () => {
        const printer = chosen();
        showPreview(root, device, printer, await callPrint(device, printer, true));
      }));
    const printButton = makeButton(t("print"), true, () =>
      run(root, printButton, t("printing"), () => print(device, chosen())));
    root.append(css, ...(select ? [select] : []), previewButton, printButton);
    document.body.append(host);
  }

  window.addEventListener("location-changed", update);
  window.addEventListener("popstate", update);
  setInterval(update, 1000); // also waits for Home Assistant to finish loading
  update();
})();
