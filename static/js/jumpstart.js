// OCS JumpStart progress, kept in this browser only. Where it cannot be kept (a private window, blocked storage) it
// still works until the page is left.
//
// Docs mode: tick a day done when you like; nothing is graded or locked.
// Interactive mode: each chapter has a quiz (jumpstart-quiz.js); a day's mission opens when the quizzes it needs are
// at 100%, and ticking every task completes the day. The two modes keep their own progress.
(function () {
    const KEY = "jumpstart-done-7-sprints";   // Docs: days ticked done
    const GAME = "jumpstart-game-2";          // Interactive: quiz scores, tasks ticked, missions completed
    const RANKS = [[1400, "Captain"], [900, "Keeper"], [450, "Operator"], [150, "Explorer"], [0, "Newcomer"]];

    function read(key, fallback) {
        try { return JSON.parse(localStorage.getItem(key)) || fallback; } catch (e) { return fallback; }
    }
    function write(key, value) {
        try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
    }

    const done = new Set(read(KEY, []));
    const saved = read(GAME, {});
    const score = saved.score || {};                   // chapter -> right answers
    const passed = new Set(saved.passed || []);        // chapters whose quiz reached 100%
    const ticked = new Set(saved.ticked || []);        // "day:task"
    const missions = new Set(saved.missions || []);    // days completed

    function keep() {
        write(KEY, Array.from(done));
        write(GAME, { score, passed: Array.from(passed), ticked: Array.from(ticked), missions: Array.from(missions) });
    }

    const each = (selector, act) => document.querySelectorAll(selector).forEach(act);
    const words = (text) => (text || "").split(" ").filter(Boolean);

    // --- Docs mode ---------------------------------------------------------------------------------------------------
    function showDocs() {
        each("input[data-done]", (box) => {
            box.checked = done.has(Number(box.dataset.done));
            box.closest(".js-check").hidden = false;
        });
        each("[data-tick]", (tick) => { tick.hidden = !done.has(Number(tick.dataset.tick)); });

        // the contents page: each sprint's progress, and the day to work on now (the first one not done)
        const days = Array.from(document.querySelectorAll(".js-day[data-day]"));
        if (!days.length) return;
        days.forEach((day) => day.classList.toggle("js-day-done", done.has(Number(day.dataset.day))));
        each("[data-count]", (line) => {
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

    // --- Interactive mode ----------------------------------------------------------------------------------------------
    const unlocked = (mission) => words(mission.dataset.requires).every((slug) => passed.has(slug));

    function showGame() {
        const right = Object.values(score).reduce((sum, n) => sum + n, 0);
        const points = 10 * right + 25 * missions.size;
        const set = (name, value) => each('[data-hud="' + name + '"]', (el) => { el.textContent = value; });
        set("points", points);
        set("rank", RANKS.find((rank) => points >= rank[0])[1]);
        set("passed", passed.size);
        set("missions", missions.size);
        each("[data-star], [data-pass]", (el) => { el.hidden = !passed.has(el.dataset.star || el.dataset.pass); });
        each("[data-passed-for]", (el) => { el.hidden = !passed.has(el.dataset.passedFor); });

        each("[data-mission]", (mission) => {
            const day = Number(mission.dataset.mission);
            const open = unlocked(mission);
            mission.querySelector(".js-locked").hidden = open;
            mission.querySelector(".js-open").hidden = !open;
            mission.querySelectorAll("[data-task]").forEach((box) => { box.checked = ticked.has(box.dataset.task); box.disabled = !open; });
            mission.querySelector(".js-won").hidden = !missions.has(day);
        });

        each("[data-sprint-stats]", (stats) => {
            const chapters = words(stats.dataset.chapters);
            const days = words(stats.dataset.days).map(Number);
            const quizzes = chapters.filter((slug) => passed.has(slug)).length;
            const finished = days.filter((day) => missions.has(day)).length;
            stats.querySelector("[data-quizzes]").textContent = quizzes;
            stats.querySelector("[data-missions]").textContent = finished;
            stats.querySelector("[data-bar]").style.width = (100 * (quizzes + finished) / (chapters.length + days.length)) + "%";
            const complete = finished === days.length;
            each('[data-badge="' + stats.dataset.sprintStats + '"]', (badge) => { badge.textContent = complete ? "\u{1F3C6}" : ""; });
        });

        const nodes = Array.from(document.querySelectorAll("[data-node]"));
        const next = nodes.find((n) => !missions.has(Number(n.dataset.node)));
        nodes.forEach((n) => {
            n.classList.toggle("js-node-done", missions.has(Number(n.dataset.node)));
            n.classList.toggle("js-node-now", n === next);
        });
    }

    function show() { showDocs(); showGame(); }

    function showSprint(number) {
        each("[data-sprint-panel]", (panel) => { panel.hidden = panel.dataset.sprintPanel !== number; });
        each("[data-sprint-tab]", (tab) => tab.setAttribute("aria-selected", String(tab.dataset.sprintTab === number)));
    }

    function setMode(mode) {
        if (mode === "play") document.documentElement.setAttribute("data-jsmode", "play");
        else document.documentElement.removeAttribute("data-jsmode");
        each(".js-mode [data-mode]", (b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
        try { localStorage.setItem("jumpstart-mode", mode); } catch (e) {}
    }

    // the quiz on this page, after each checked answer (and once when it loads)
    document.addEventListener("jumpstart:score", (event) => {
        const { slug, correct, total } = event.detail;
        if (correct) score[slug] = correct;
        if (correct === total) passed.add(slug);        // total 0: the quiz cannot run here, so it does not lock anyone out
        keep();
        showGame();
    });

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
        if (level.dataset.rank === "") return verdict(widget, "⛔ 403: not listed, so refused for everyone.", false);
        if (Number(caller.dataset.rank) >= Number(level.dataset.rank)) return verdict(widget, "✅ In. The route runs.", true);
        if (caller.dataset.signed === "0") return verdict(widget, "\u{1F6AA} 401: sign in first.", false);
        verdict(widget, "⛔ 403: signed in, but the rank is too low.", false);
    }

    const MEANING = { 200: "OK, here you go.", 401: "Sign in first.", 403: "Signed in, but not allowed.",
                      404: "Nothing here, or the feature is off.", 503: "Settings cannot be read right now." };

    function send(button) {
        const widget = button.closest(".js-widget");
        verdict(widget, "Sending…");
        fetch(button.dataset.get, { credentials: "same-origin" })
            .then((answered) => verdict(widget, "GET " + button.dataset.get + " answered " + answered.status + ". " +
                                        (MEANING[answered.status] || ""), answered.ok))
            .catch(() => verdict(widget, "The backend could not be reached.", false));
    }

    function startOver() {
        if (!window.confirm("Clear all Interactive mode quizzes, missions and points in this browser?")) return;
        passed.clear(); ticked.clear(); missions.clear();
        Object.keys(score).forEach((slug) => delete score[slug]);
        keep();
        try {
            Object.keys(localStorage).filter((key) => key.startsWith("jumpstart-mcq-")).forEach((key) => localStorage.removeItem(key));
        } catch (e) {}
        window.location.reload();     // the quiz on the page starts again too
    }

    document.addEventListener("click", (event) => {
        const button = event.target.closest("button");
        if (!button || button.closest(".mcq-runner-container")) return;     // the quiz handles its own buttons
        if (button.dataset.mode) setMode(button.dataset.mode);
        else if (button.matches(".js-card-flip")) button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"));
        else if (button.matches("[data-rank]")) {
            button.parentElement.querySelectorAll(".js-chip").forEach((c) => c.setAttribute("aria-pressed", String(c === button)));
            gate(button.closest(".js-widget"));
        } else if (button.dataset.get) send(button);
        else if (button.dataset.sprintTab) showSprint(button.dataset.sprintTab);
        else if (button.dataset.node) {
            const stop = document.getElementById("stop-" + button.dataset.node);
            const opening = stop.hidden;
            each("[data-stop]", (s) => { s.hidden = true; });
            each("[data-node]", (n) => n.setAttribute("aria-expanded", "false"));
            stop.hidden = !opening;
            button.setAttribute("aria-expanded", String(opening));
        } else if (button.matches(".js-reset")) startOver();
    });

    document.addEventListener("change", (event) => {
        const box = event.target;
        if (box.dataset.done) {                       // Docs: "Day N done"
            const day = Number(box.dataset.done);
            if (box.checked) done.add(day); else done.delete(day);
        } else if (box.dataset.task) {                // Interactive: a mission's task
            const mission = box.closest("[data-mission]");
            if (!unlocked(mission)) return;
            const day = Number(mission.dataset.mission);
            if (box.checked) ticked.add(box.dataset.task); else ticked.delete(box.dataset.task);
            const all = Array.from(mission.querySelectorAll("[data-task]")).every((b) => ticked.has(b.dataset.task));
            if (all) missions.add(day); else missions.delete(day);
        } else return;
        keep();
        show();
    });

    each(".js-mode", (control) => { control.hidden = false; });
    setMode(document.documentElement.getAttribute("data-jsmode") === "play" ? "play" : "docs");
    show();
    // open the first sprint with a mission still to do
    const tabs = Array.from(document.querySelectorAll("[data-sprint-tab]"));
    if (tabs.length) {
        const unfinished = tabs.find((tab) => !tab.querySelector("[data-badge]").textContent);
        showSprint((unfinished || tabs[0]).dataset.sprintTab);
    }
})();
