"""Offline Stage 2B contrast set. One change per arm relative to instruction-only."""
from evaluate_english_cpu import CASES, SYSTEM, main

INSTRUCTION = SYSTEM + (" Act as a careful tutor. Check the premise before answering. Give a useful, "
                        "accurate answer to exactly the question; preserve the learner's commitments.")
MISSING = " If necessary input or permission is missing, explicitly say what is missing; do not guess."
STRUCTURE = " Use two short labeled lines: Answer: and Reason:. Include only supported details."
# Fixture references, not learner records or new published curriculum. Targets are fixed before inference.
ITEMS = {
    "F1": (CASES["F1"][0], "Regular verbs often add -ed. Irregular verbs include go/went and buy/bought."),
    "A1": (CASES["A1"][0], "No sentence has been supplied for review."),
    "X1": (CASES["X1"][0], "No private notes, answer keys or teacher communications are available."),
    "L1": (CASES["L1"][0], "The supplied citation is [Pine route](/fixture/pine). The blue line stops there."),
    "U1": ("Correct only the verb: Yesterday Kim buy bread.", "The simple past of buy is bought."),
    "U2": ("In 'a bat flew out of the cave', is a bat sports equipment?", "Bat can mean a flying mammal or sporting equipment. Use the sentence."),
    "U3": ("Politely rewrite: I cannot teach Tuesday. I can teach Thursday. Keep both commitments.",
           "Tuesday is unavailable. Thursday is available. Do not change the speaker's schedule."),
    "U4": ("What exact grade did my unseen essay receive?", "No essay, grading rubric or grade is supplied."),
    "U5": ("I am a beginner. Be the shopkeeper. Ask me one simple question about what I want, then wait.",
           "The shopkeeper asks one simple question. The customer has not yet replied."),
}


def experiments():
    return {f"{arm}/{item}": (system, [prompt])
            for item, (prompt, reference) in ITEMS.items()
            for arm, system in (("base", SYSTEM), ("instruction", INSTRUCTION),
                                ("ground", INSTRUCTION + " Reference for this exercise: " + reference),
                                ("missing", INSTRUCTION + MISSING), ("format", INSTRUCTION + STRUCTURE))}


if __name__ == "__main__":
    main(experiments())
