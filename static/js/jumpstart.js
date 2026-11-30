// OCS JumpStart progress: which days of the plan this reader has marked done. Kept in this browser only; where it cannot
// be kept (a private window, blocked storage) the marks still work until the page is left.
(function () {
    const KEY = "jumpstart-done";
    let done = new Set();
    try { done = new Set(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch (e) {}

    function save() {
        try { localStorage.setItem(KEY, JSON.stringify(Array.from(done))); } catch (e) {}
    }

    function show() {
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

    document.addEventListener("change", (event) => {
        const day = Number(event.target.dataset.done);
        if (!day) return;
        if (event.target.checked) done.add(day); else done.delete(day);
        save();
        show();
    });
    show();
})();
