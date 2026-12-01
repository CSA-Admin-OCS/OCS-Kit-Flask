// OCS JumpStart progress: which days of the plan this reader has marked done. Kept in this browser only; where it cannot
// be kept (a private window, blocked storage) the marks still work until the page is left.
(function () {
    const KEY = "jumpstart-done-7-sprints";   // days are numbered by the plan: a new plan keeps new marks
    let done = new Set();
    try { done = new Set(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch (e) {}

    function save() {
        try { localStorage.setItem(KEY, JSON.stringify(Array.from(done))); } catch (e) {}
    }

    function show() {
        if (window.jumpstartPlay) window.jumpstartPlay();
        document.querySelectorAll("input[data-done]").forEach((box) => {
            box.checked = done.has(Number(box.dataset.done));
            box.closest(".js-check").hidden = false;
        });
        document.querySelectorAll("[data-tick]").forEach((tick) => { tick.hidden = !done.has(Number(tick.dataset.tick)); });

        // the contents page: each sprint's progress, and the day to work on now (the first one not done)
        const days = Array.from(document.querySelectorAll(".js-day[data-day]"));
        if (!days.length) return;
        days.forEach((day) => day.classList.toggle("js-day-done", done.has(Number(day.dataset.day))));
        document.querySelectorAll("[data-count]").forEach((line) => {
            const sprint = line.dataset.count;
            const mine = days.filter((day) => day.dataset.inSprint === sprint);
            const finished = mine.filter((day) => done.has(Number(day.dataset.day))).length;
            line.textContent = finished + " of " + mine.length + " days done";
            line.hidden = false;
            const bar = document.querySelector('.progress-bar[data-sprint="' + sprint + '"]');
            bar.style.width = (100 * finished / mine.length) + "%";
            bar.parentElement.hidden = false;
        });
        const next = days.find((day) => !done.has(Number(day.dataset.day)));
        days.forEach((day) => day.classList.toggle("js-day-now", day === next));
        const today = document.getElementById("js-today");
        const start = document.getElementById("js-start");
        today.hidden = false;
        if (next) {
            today.textContent = "Current day: Day " + next.dataset.day + " of " + days.length + ", " + next.dataset.focus + ".";
            start.textContent = (done.size ? "Continue with Day " : "Begin Day ") + next.dataset.day;
            start.href = next.dataset.href;
        } else {
            today.textContent = "All " + days.length + " days are done.";
            start.textContent = "Review Day 1";
            start.href = days[0].dataset.href;
        }
    }

    // --- interactive mode ------------------------------------------------------------------------------------------
    const GAME = "jumpstart-game";
    const RANKS = [[1400, "Captain"], [900, "Keeper"], [450, "Operator"], [150, "Explorer"], [0, "Newcomer"]];
    let solved = new Set(), ticked = new Set();
    try {
        const saved = JSON.parse(localStorage.getItem(GAME) || "{}");
        solved = new Set(saved.solved || []);
        ticked = new Set(saved.ticked || []);
    } catch (e) {}

    function keep() {
        try { localStorage.setItem(GAME, JSON.stringify({ solved: Array.from(solved), ticked: Array.from(ticked) })); } catch (e) {}
        save();
    }

    function cleared(slug) {
        return [0, 1, 2].every((round) => solved.has(slug + ":" + round));
    }

    function setMode(mode) {
        if (mode === "play") document.documentElement.setAttribute("data-jsmode", "play");
        else document.documentElement.removeAttribute("data-jsmode");
        document.querySelectorAll(".js-mode [data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
        try { localStorage.setItem("jumpstart-mode", mode); } catch (e) {}
    }

    // the first round of this chapter not yet solved, or the trophy
    function showRound() {
        const quiz = document.querySelector(".js-quiz");
        if (!quiz) return;
        const rounds = Array.from(quiz.querySelectorAll(".js-round"));
        const open = rounds.find((r) => r.classList.contains("js-answered")) ||
            rounds.find((r) => !solved.has(quiz.dataset.slug + ":" + r.dataset.round));
        rounds.forEach((r) => { r.hidden = r !== open; });
        quiz.querySelector(".js-cleared").hidden = Boolean(open);
    }

    function shuffle(box) {
        const items = Array.from(box.children);
        for (let i = items.length - 1; i > 0; i--) {
            const k = Math.floor(Math.random() * (i + 1));
            [items[i], items[k]] = [items[k], items[i]];
        }
        items.forEach((item) => box.appendChild(item));
    }

    function freshRounds() {
        document.querySelectorAll(".js-round").forEach((round) => {
            round.classList.remove("js-answered");
            round.querySelectorAll(".js-option").forEach((o) => { o.disabled = false; o.classList.remove("js-right", "js-wrong"); });
            round.querySelector(".js-feedback").textContent = "";
            round.querySelector(".js-why").hidden = true;
            round.querySelector(".js-next").hidden = true;
            shuffle(round.querySelector(".js-options"));
        });
    }

    window.jumpstartPlay = function () {
        const points = 10 * solved.size + 25 * done.size;
        const slugs = new Set(Array.from(solved, (key) => key.split(":")[0]));
        const stars = Array.from(slugs).filter(cleared);
        const set = (name, value) => document.querySelectorAll('[data-hud="' + name + '"]').forEach((el) => { el.textContent = value; });
        set("points", points);
        set("rank", RANKS.find((rank) => points >= rank[0])[1]);
        set("cleared", stars.length);
        set("days", done.size);
        const hud = document.querySelector(".js-hud");
        const bar = document.querySelector('[data-hud="bar"]');
        if (hud && bar) bar.style.width = (100 * done.size / Number(hud.dataset.days)) + "%";
        document.querySelectorAll("[data-star]").forEach((el) => { el.hidden = !cleared(el.dataset.star); });

        document.querySelectorAll("[data-mission]").forEach((mission) => {
            const day = Number(mission.dataset.mission);
            mission.querySelectorAll("[data-task]").forEach((box) => { box.checked = done.has(day) || ticked.has(box.dataset.task); });
            mission.querySelector(".js-won").hidden = !done.has(day);
        });
        const nodes = Array.from(document.querySelectorAll("[data-node]"));
        const next = nodes.find((n) => !done.has(Number(n.dataset.node)));
        nodes.forEach((n) => {
            n.classList.toggle("js-node-done", done.has(Number(n.dataset.node)));
            n.classList.toggle("js-node-now", n === next);
        });
        document.querySelectorAll(".js-level").forEach((level) => {
            const all = Array.from(level.querySelectorAll("[data-node]")).every((n) => done.has(Number(n.dataset.node)));
            level.querySelector("[data-badge]").textContent = all ? "\u{1F3C6}" : "\u{1F512}";
        });
        showRound();
    };

    function answer(option) {
        const round = option.closest(".js-round");
        const quiz = option.closest(".js-quiz");
        const feedback = round.querySelector(".js-feedback");
        if (!option.hasAttribute("data-right")) {
            option.classList.add("js-wrong");
            option.disabled = true;
            feedback.textContent = "Not that one. Try again.";
            return;
        }
        option.classList.add("js-right");
        round.querySelectorAll(".js-option").forEach((o) => { o.disabled = true; });
        round.classList.add("js-answered");    // stays on screen until Next
        feedback.textContent = "\u2705 Correct! +10 points";
        round.querySelector(".js-why").hidden = false;
        round.querySelector(".js-next").hidden = false;
        solved.add(quiz.dataset.slug + ":" + round.dataset.round);
        keep();
        show();
    }

    function verdict(widget, text, good) {
        const line = widget.querySelector(".js-verdict");
        line.textContent = text;
        line.classList.toggle("js-good", good === true);
        line.classList.toggle("js-bad", good === false);
    }

    function gate(widget) {
        const caller = widget.querySelector('[data-pick="caller"] [aria-pressed="true"]');
        const level = widget.querySelector('[data-pick="level"] [aria-pressed="true"]');
        if (!caller || !level) return;
        if (level.dataset.rank === "") return verdict(widget, "\u26D4 403: not listed, so refused for everyone.", false);
        const need = Number(level.dataset.rank);
        if (Number(caller.dataset.rank) >= need) return verdict(widget, "\u2705 In. The route runs.", true);
        if (caller.dataset.signed === "0") return verdict(widget, "\u{1F6AA} 401: sign in first.", false);
        verdict(widget, "\u26D4 403: signed in, but the rank is too low.", false);
    }

    const MEANING = { 200: "OK, here you go.", 401: "Sign in first.", 403: "Signed in, but not allowed.",
                      404: "Nothing here, or the feature is off.", 503: "Settings cannot be read right now." };

    function send(button) {
        const widget = button.closest(".js-widget");
        verdict(widget, "Sending\u2026");
        fetch(button.dataset.get, { credentials: "same-origin" })
            .then((answered) => verdict(widget, "GET " + button.dataset.get + " answered " + answered.status + ". " +
                                        (MEANING[answered.status] || ""), answered.ok))
            .catch(() => verdict(widget, "The backend could not be reached.", false));
    }

    document.addEventListener("click", (event) => {
        const button = event.target.closest("button");
        if (!button) return;
        if (button.dataset.mode) { setMode(button.dataset.mode); return; }
        if (button.matches(".js-card-flip")) button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"));
        if (button.matches(".js-option")) answer(button);
        if (button.matches(".js-next")) { button.closest(".js-round").classList.remove("js-answered"); showRound(); }
        if (button.matches(".js-replay")) {
            const slug = button.closest(".js-quiz").dataset.slug;
            Array.from(solved).filter((key) => key.startsWith(slug + ":")).forEach((key) => solved.delete(key));
            freshRounds(); keep(); show();
        }
        if (button.matches("[data-rank]")) {
            button.parentElement.querySelectorAll(".js-chip").forEach((c) => c.setAttribute("aria-pressed", String(c === button)));
            gate(button.closest(".js-widget"));
        }
        if (button.dataset.get) send(button);
        if (button.dataset.node) {
            const stop = document.getElementById("stop-" + button.dataset.node);
            const opening = stop.hidden;
            document.querySelectorAll("[data-stop]").forEach((s) => { s.hidden = true; });
            document.querySelectorAll("[data-node]").forEach((n) => n.setAttribute("aria-expanded", "false"));
            stop.hidden = !opening;
            button.setAttribute("aria-expanded", String(opening));
        }
        if (button.matches(".js-reset") && window.confirm("Clear all JumpStart points, stars and days done in this browser?")) {
            done.clear(); solved.clear(); ticked.clear();
            freshRounds(); keep(); show();
        }
    });

    // a mission's ticks: all of them ticked is the day done
    document.addEventListener("change", (event) => {
        const box = event.target;
        if (!box.dataset.task) return;
        const mission = box.closest("[data-mission]");
        const day = Number(mission.dataset.mission);
        const boxes = Array.from(mission.querySelectorAll("[data-task]"));
        boxes.forEach((b) => { if (b.checked) ticked.add(b.dataset.task); else ticked.delete(b.dataset.task); });
        if (boxes.every((b) => b.checked)) done.add(day); else done.delete(day);
        keep();
        show();
    });

    document.querySelectorAll(".js-mode").forEach((control) => { control.hidden = false; });
    setMode(document.documentElement.getAttribute("data-jsmode") === "play" ? "play" : "docs");
    freshRounds();

    document.addEventListener("change", (event) => {
        const day = Number(event.target.dataset.done);
        if (!day) return;
        if (event.target.checked) done.add(day); else done.delete(day);
        if (!event.target.checked) Array.from(ticked).filter((key) => key.startsWith(day + ":")).forEach((key) => ticked.delete(key));
        keep();
        show();
    });
    show();
})();
