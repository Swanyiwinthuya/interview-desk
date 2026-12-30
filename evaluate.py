"""Compare two intent classifiers on the same synthetic subjects, offline by default."""

import argparse

from extract import subject_role

# These labels describe the subject only. Candidate and time extraction is tested separately.
POSITIVES = (
    "Candidate interview timetable",
    "Interview times",
    "Technical interview schedule",
    "Interview appointments",
    "Final interview invitation",
    "Interview booking",
    "Interview slots",
    "Panel interview schedule",
    "Onsite interview appointment",
    "Interview invite",
    "Interview scheduling",
    "First round interview",
)
NEGATIVES = (
    "Lunch reservation",
    "Meeting schedule",
    "Sales report",
    "Training invitation",
    "Interview coaching",
    "Interview preparation guide",
    "Interview feedback form",
    "Interview outcome",
    "Interview questions",
    "Interview tips",
    "Interview rubric",
    "Application received",
)


def measure(classifier=None):
    counts = dict(TP=0, FP=0, FN=0, TN=0)
    misses = []
    for expected, cases in [(True, POSITIVES), (False, NEGATIVES)]:
        for phrase in cases:
            subject = f"{phrase} for AI Engineer on 30 Jul 2026"
            detected = subject_role(subject, classifier) is not None
            outcome = ("T" if expected == detected else "F") + (
                "P" if detected else "N"
            )
            counts[outcome] += 1
            if detected != expected:
                misses.append(f"{outcome} • {phrase}")
    tp, fp, fn = counts["TP"], counts["FP"], counts["FN"]
    return counts, tp / max(tp + fp, 1), tp / max(tp + fn, 1), misses


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--semantic", action="store_true", help="Also run local all-minilm"
    )
    args = parser.parse_args()
    methods = {"Character trigrams": None}
    if args.semantic:
        from intent import SemanticIntent

        methods["Ollama all-minilm"] = SemanticIntent()
    for name, classifier in methods.items():
        counts, precision, recall, errors = measure(classifier)
        print(name, counts, f"precision {precision:.1%}, recall {recall:.1%}")
        for error in errors:
            print(" ", error)
