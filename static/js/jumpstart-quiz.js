// Mounts the MCQ runner on a JumpStart chapter and tells jumpstart.js the score after each checked answer. The runner
// itself is the Pages one, unchanged; everything about JumpStart is here.
import { mountMcqRunner, parseMcqPicks, scoreMcq } from "./mcq-runner.js";

const container = document.querySelector(".mcq-runner-container");
if (container) {
    const questions = JSON.parse(container.querySelector("[data-mcq-questions]").textContent);
    const report = () => {
        const picks = parseMcqPicks(localStorage.getItem(`${container.dataset.storageKey}_picks`), questions);
        const { correct } = scoreMcq(questions, picks);
        document.dispatchEvent(new CustomEvent("jumpstart:score", { detail: { slug: container.dataset.slug, correct, total: questions.length } }));
    };
    try {
        mountMcqRunner(container, questions);
        container.addEventListener("submit", report);   // runs after the runner has saved the answer
        report();                                       // answers saved on an earlier visit
    } catch (error) {
        // The runner needs this browser's storage. Without it there is no score to wait for, so do not keep anyone out.
        console.warn("JumpStart quiz: answers cannot be saved here", error);
        container.querySelector("[data-mcq-root]").textContent = "This browser blocks saving, so the quiz cannot run. The mission is open.";
        document.dispatchEvent(new CustomEvent("jumpstart:score", { detail: { slug: container.dataset.slug, correct: 0, total: 0 } }));
    }
}
