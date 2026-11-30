// The page background: a quiet grid of dots that answers the pointer. Dots near it grow, take the accent colour and
// join their neighbours; away from it nothing moves. The colours are --bg-dot and --bg-accent in theme.css, so it
// follows light and dark mode. It draws only when something changes, so an idle page costs nothing.
(function () {
    const canvas = document.getElementById("page-background");
    if (!canvas || !canvas.getContext) return;
    const ctx = canvas.getContext("2d");
    const SPACING = 32, REACH = 180;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const target = { x: 0, y: 0, on: 0 };   // where the pointer is, and whether it is on the page
    const spot = { x: 0, y: 0, on: 0 };     // the lit area, which eases towards the target
    let width = 0, height = 0, dotColour = "", accentColour = "", frame = null;

    function readColours() {
        const style = getComputedStyle(document.documentElement);
        dotColour = style.getPropertyValue("--bg-dot").trim();
        accentColour = style.getPropertyValue("--bg-accent").trim();
    }

    function resize() {
        const ratio = window.devicePixelRatio || 1;
        width = window.innerWidth;
        height = window.innerHeight;
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    }

    // 0 (out of reach) to 1 (under the pointer)
    function strength(x, y) {
        return spot.on * Math.max(0, 1 - Math.hypot(x - spot.x, y - spot.y) / REACH);
    }

    function circle(x, y, radius, colour, alpha) {
        ctx.globalAlpha = alpha;
        ctx.fillStyle = colour;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, 2 * Math.PI);
        ctx.fill();
    }

    function draw() {
        ctx.clearRect(0, 0, width, height);
        ctx.lineWidth = 1;
        ctx.strokeStyle = accentColour;
        for (let x = SPACING / 2; x < width; x += SPACING) {
            for (let y = SPACING / 2; y < height; y += SPACING) {
                const here = strength(x, y);
                if (here > 0) {
                    [[x + SPACING, y], [x, y + SPACING]].forEach(function (next) {
                        const both = Math.min(here, strength(next[0], next[1]));
                        if (both <= 0) return;
                        ctx.globalAlpha = both * 0.7;
                        ctx.beginPath();
                        ctx.moveTo(x, y);
                        ctx.lineTo(next[0], next[1]);
                        ctx.stroke();
                    });
                }
                circle(x, y, 1.2 + 1.6 * here, dotColour, 1);
                if (here > 0) circle(x, y, 1.2 + 1.6 * here, accentColour, here);
            }
        }
    }

    function step() {
        frame = null;
        const ease = reducedMotion.matches ? 1 : 0.16;
        spot.x += (target.x - spot.x) * ease;
        spot.y += (target.y - spot.y) * ease;
        spot.on += (target.on - spot.on) * ease;
        draw();
        if (Math.hypot(target.x - spot.x, target.y - spot.y) > 0.5 || Math.abs(target.on - spot.on) > 0.01) wake();
    }

    function wake() {
        if (frame === null) frame = window.requestAnimationFrame(step);
    }

    function leave() {
        target.on = 0;
        wake();
    }

    window.addEventListener("pointermove", function (event) {
        if (spot.on < 0.01) { spot.x = event.clientX; spot.y = event.clientY; }   // appear there, do not fly in
        target.x = event.clientX;
        target.y = event.clientY;
        target.on = 1;
        wake();
    }, { passive: true });
    document.documentElement.addEventListener("pointerleave", leave);
    window.addEventListener("pointerup", function (event) { if (event.pointerType !== "mouse") leave(); });
    window.addEventListener("pointercancel", leave);
    window.addEventListener("resize", function () { resize(); wake(); });
    new MutationObserver(function () { readColours(); wake(); })
        .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    readColours();
    resize();
    draw();
})();
