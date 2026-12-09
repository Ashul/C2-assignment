"""Print the best vector similarity / BM25 score per question to calibrate MIN_VECTOR_SIM and MIN_BM25."""
from app.auth.resolver import resolve_team
from app.config import get_settings
from app.retrieval.hybrid import search
from eval.questions import QUESTIONS


def main() -> None:
    s = get_settings()
    ans, ref = [], []
    for q in QUESTIONS:
        hits = search(resolve_team(getattr(s, q.key)).team, q.question, k=5, threshold=False)
        row = (q.id, max(h.vector_sim for h in hits), max(h.bm25 for h in hits))
        (ref if q.id >= 36 else ans).append(row)
    print("answerable: min best-sim %.3f  min best-bm25 %.2f" % (min(r[1] for r in ans), min(r[2] for r in ans)))
    print("refusal:    max best-sim %.3f  max best-bm25 %.2f" % (max(r[1] for r in ref), max(r[2] for r in ref)))
    for r in ref:
        print("  Q%d sim %.3f bm25 %.2f" % r)


if __name__ == "__main__":
    main()
