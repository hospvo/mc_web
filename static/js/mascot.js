// Měďák – maskot webu. Ostatní skripty ho ovládají přes window.mascot.
(() => {
  const HIDDEN_KEY = "mascot-hidden";
  const GREETED_KEY = "mascot-greeted";

  const SERVER_TEXTS = {
    starting: "Zahajuji start. Chvilku strpení...",
    online: "Server je připravený, můžete hrát!",
    offline: "Server je vypnutý. Přecházím do spánku.",
  };

  const POKE_TEXTS = {
    idle: [
      "Senzor dotyku funguje.",
      "Bzz! To lechtá.",
      "Ještě chvíli a začnu zelenat.",
      "Kdo potřebuje diamanty, když je tu měď?",
    ],
    starting: ["Ještě načítám svět...", "Zahřívám obvody, vydržte."],
    online: ["Všechny systémy v pořádku.", "Server běží. Pozvěte kamarády!"],
    offline: ["Zzz... server spí a já taky.", "Režim spánku. Zzz..."],
  };

  const root = document.createElement("div");
  root.className = "mascot";
  root.dataset.server = "idle";
  root.innerHTML = `
    <div class="mascot-bubble" aria-live="polite"></div>
    <button type="button" class="mascot-hide" aria-label="Skrýt Měďáka" title="Skrýt Měďáka">&times;</button>
    <button type="button" class="mascot-body" aria-label="Měďák, maskot webu">
      <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
        <rect x="5" y="13" width="2" height="2" fill="#7d4025"/>
        <rect x="9" y="13" width="2" height="2" fill="#7d4025"/>
        <g class="mascot-figure">
          <rect x="7.5" y="1" width="1" height="2" fill="#7d4025"/>
          <rect class="mascot-led" x="7" y="0" width="2" height="1"/>
          <rect x="3" y="3" width="10" height="6" fill="#d17a4c"/>
          <rect x="3" y="3" width="10" height="1" fill="#eda279"/>
          <rect x="11" y="7" width="2" height="2" fill="#5fae93"/>
          <rect x="4" y="9" width="8" height="4" fill="#b5623a"/>
          <rect x="2" y="9" width="2" height="3" fill="#d17a4c"/>
          <rect x="12" y="9" width="2" height="3" fill="#d17a4c"/>
          <rect x="6" y="10" width="4" height="2" fill="#29333f"/>
          <rect class="mascot-led" x="7" y="10.5" width="2" height="1"/>
          <g class="mascot-eyes-open">
            <rect x="4" y="5" width="3" height="2" fill="#fff"/>
            <rect x="9" y="5" width="3" height="2" fill="#fff"/>
            <g class="mascot-pupils">
              <rect x="4.8" y="5.3" width="1.4" height="1.4" fill="#29150b"/>
              <rect x="9.8" y="5.3" width="1.4" height="1.4" fill="#29150b"/>
            </g>
          </g>
          <g class="mascot-eyes-shut">
            <rect x="4" y="6" width="3" height="1" fill="#4f2512"/>
            <rect x="9" y="6" width="3" height="1" fill="#4f2512"/>
          </g>
          <rect class="mascot-smile" x="7" y="8" width="2" height="0.6" fill="#4f2512"/>
          <rect class="mascot-gasp" x="7" y="7.4" width="2" height="1.4" fill="#4f2512"/>
        </g>
      </svg>
    </button>
    <button type="button" class="mascot-show" aria-label="Zobrazit Měďáka" title="Zobrazit Měďáka"></button>
  `;
  document.body.appendChild(root);

  const bubble = root.querySelector(".mascot-bubble");
  const body = root.querySelector(".mascot-body");
  const pupils = root.querySelector(".mascot-pupils");
  const hideButton = root.querySelector(".mascot-hide");
  const showButton = root.querySelector(".mascot-show");

  let bubbleTimer = null;
  let moodTimer = null;

  function say(text, duration = 5000) {
    clearTimeout(bubbleTimer);
    bubble.textContent = text;
    root.classList.add("is-talking");
    bubbleTimer = setTimeout(() => root.classList.remove("is-talking"), duration);
  }

  /** Krátkodobá nálada ("happy", "error"), po ní se vrátí stav serveru. */
  function setMood(mood, duration) {
    clearTimeout(moodTimer);
    delete root.dataset.mood;
    void root.offsetWidth; // restart animace při opakovaném kliknutí
    root.dataset.mood = mood;
    moodTimer = setTimeout(() => delete root.dataset.mood, duration);
  }

  /** Stav serveru: "starting", "online" nebo "offline". */
  function setServer(state) {
    const previous = root.dataset.server;
    if (previous === state) return;

    root.dataset.server = state;
    clearTimeout(moodTimer);
    delete root.dataset.mood;

    // První zjištění stavu po načtení stránky není událost, nekomentuje se
    if (previous === "idle" && state !== "starting") return;

    say(SERVER_TEXTS[state]);
    if (state === "online") setMood("happy", 2400);
  }

  function showError(text) {
    say(text, 7000);
    setMood("error", 7000);
  }

  function setDancing(isDancing) {
    root.classList.toggle("is-dancing", isDancing);
  }

  function setHidden(isHidden) {
    root.classList.toggle("is-hidden", isHidden);
    localStorage.setItem(HIDDEN_KEY, isHidden ? "1" : "0");
  }

  body.addEventListener("click", () => {
    const texts = POKE_TEXTS[root.dataset.server];
    const others = texts.filter((text) => text !== bubble.textContent);
    say(others[Math.floor(Math.random() * others.length)]);
    if (root.dataset.server !== "offline") setMood("happy", 800);
  });

  hideButton.addEventListener("click", () => {
    setHidden(true);
    showButton.focus();
  });

  showButton.addEventListener("click", () => {
    setHidden(false);
    body.focus();
  });

  // Oči sledují kurzor
  let pointer = null;

  function lookAtPointer() {
    const rect = body.getBoundingClientRect();
    const x = pointer.x - (rect.left + rect.width / 2);
    const y = pointer.y - (rect.top + rect.height / 3);
    const distance = Math.max(Math.hypot(x, y), 40);
    pointer = null;
    pupils.setAttribute(
      "transform",
      `translate(${((x / distance) * 0.8).toFixed(2)} ${((y / distance) * 0.3).toFixed(2)})`
    );
  }

  document.addEventListener("pointermove", (event) => {
    if (root.classList.contains("is-hidden")) return;
    if (!pointer) requestAnimationFrame(lookAtPointer);
    pointer = { x: event.clientX, y: event.clientY };
  }, { passive: true });

  root.classList.toggle("is-hidden", localStorage.getItem(HIDDEN_KEY) === "1");

  if (!localStorage.getItem(GREETED_KEY) && !root.classList.contains("is-hidden")) {
    localStorage.setItem(GREETED_KEY, "1");
    setTimeout(() => say("Ahoj! Jsem Měďák a hlídám tu servery.", 7000), 1000);
  }

  window.mascot = { say, setServer, showError, setDancing };
})();
