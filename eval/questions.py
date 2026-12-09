"""The 44 evaluation questions, hand-copied (the answer key file is never read or shipped).

expect: list of groups; every group needs at least one substring (case-insensitive) in the answer.
forbid: substrings that must not appear.
cite:   list of groups; every group needs at least one (doc_id, token) matching a citation, where token
        equals the subsection number or occurs in the section heading (case-insensitive).
"""
from dataclasses import dataclass, field

HB = "all-employee-handbook"


@dataclass
class Q:
    id: int
    key: str  # hr_key | finance_key | general_key
    question: str
    expect: list = field(default_factory=list)
    forbid: list = field(default_factory=list)
    cite: list = field(default_factory=list)
    refuse: bool = False


def hb(sub):
    return (HB, sub)


QUESTIONS = [
    Q(1, "hr_key", "How many days of annual leave do employees get?", [["24"]], ["20 days"], [[("hr-leave-policy", "annual leave")]]),
    Q(2, "hr_key", "How many unused leave days can be carried over, and until when?", [["5", "five"], ["31 march", "march 31"]], [], [[("hr-leave-policy", "annual leave")]]),
    Q(3, "hr_key", "What is the salary range for Band C?", [["90,000"], ["130,000"]], [], [[("hr-salary-bands", "band structure")]]),
    Q(4, "hr_key", "How long does HR have to complete an investigation?", [["10 working days", "ten working days", "10 days"]], [], [[("hr-disciplinary-process", "investigation")]]),
    Q(5, "hr_key", "How soon must a lost laptop be reported?", [["1 hour", "one hour", "an hour", "1-hour"]], [], [[("all-it-security-handbook", "devices"), hb("11.3")]]),
    Q(6, "finance_key", "What is the daily meal allowance for international travel?", [["60"]], [], [[("finance-expense-policy", "meal allowance")]]),
    Q(7, "finance_key", "Who must approve a 7,500 USD purchase?", [["department head", "head of department", "dept head"]], [], [[("finance-budget-approval", "approval limits"), ("finance-budget-approval", "vendor quotes")]]),
    Q(8, "finance_key", "How long must financial records be kept?", [["7 years", "seven years"]], [], [[("finance-audit-checklist", "record retention")]]),
    Q(9, "finance_key", "When can I fly business class?", [["6 hours", "six hours"], ["vice president", "vp"]], [], [[("finance-expense-policy", "air travel")]]),
    Q(10, "finance_key", "How quickly must a Severity 1 incident be acknowledged?", [["5 minutes", "five minutes", "5 min"]], [], [[("all-incident-runbook", "response times"), hb("19.3")]]),
    Q(11, "general_key", "What are the office hours?", [["9:30"], ["18:00", "6:00 pm", "6 pm"]], [], [[("all-office-holiday-list", "office hours"), hb("3.2")]]),
    Q(12, "general_key", "How soon must a conflict of interest be declared?", [["7 days", "seven days"]], [], [[("all-code-of-conduct", "conflicts of interest"), hb("17.6")]]),
    Q(13, "general_key", "How long must passwords be?", [["14"]], [], [[("all-it-security-handbook", "passwords"), hb("11.2")]]),
    Q(14, "general_key", "How many paid holidays does the company observe in 2026?", [["12", "twelve"]], [], [[("all-office-holiday-list", "company holidays")]]),
    Q(15, "general_key", "How many days a year can I work from another country, and how early must I ask?", [["20"], ["30"]], [], [[hb("5.3")]]),
    Q(16, "general_key", "How much is the home office stipend?", [["500"]], [], [[hb("5.4")]]),
    Q(17, "general_key", "How long does a Performance Improvement Plan last, and how often are there check-ins?", [["60"], ["two weeks", "2 weeks", "every other week", "fortnight"]], [], [[hb("6.6")]]),
    Q(18, "general_key", "How much of my degree tuition does the Company pay, and when must I repay it?", [["75"], ["3,000"]], [], [[hb("7.4")]]),
    Q(19, "general_key", "What is the retirement match?", [["100%"], ["5%"]], [], [[hb("8.3")]]),
    Q(20, "general_key", "How many counselling sessions does the EAP offer?", [["6", "six"]], [], [[hb("8.5")]]),
    Q(21, "general_key", "How often are laptops replaced?", [["36"]], [], [[hb("9.2")]]),
    Q(22, "general_key", "Where is the assembly point at the Pune office?", [["garden"]], [], [[hb("10.3")]]),
    Q(23, "general_key", "What data classification applies to compensation data?", [["restricted"]], [], [[hb("11.5")]]),
    Q(24, "general_key", "What is the on-call allowance?", [["150"]], [], [[hb("19.4")]]),
    Q(25, "general_key", "How much is the referral bonus and when is it paid?", [["1,500"]], [], [[hb("20.3")]]),
    Q(26, "general_key", "What relocation lump sum applies to an international move, and when must it be repaid?", [["8,000"]], [], [[hb("21.2"), hb("21.3")]]),
    Q(27, "general_key", "What does the Singapore office provide instead of a cafeteria?", [["voucher"]], [], [[hb("22.3")]]),
    Q(28, "general_key", "How many paid volunteering days are there, and what donations are matched?", [["2", "two"], ["250"]], [], [[hb("23.5")]]),
    Q(29, "general_key", "How soon must a new manager complete Manager Essentials training?", [["60"]], [], [[hb("24.2")]]),
    Q(30, "general_key", "What severance applies in a restructuring?", [["2 weeks", "two weeks"]], [], [[hb("18.8")]]),
    Q(31, "general_key", "Within how many working days must a post-incident review be written?", [["5", "five"]], [], [[hb("19.8"), ("all-incident-runbook", "post-incident review")]]),
    Q(32, "general_key", "What is the notice period for a confirmed people manager?", [["90"]], [], [[hb("3.6")]]),
    Q(33, "general_key", "How long do I have to report a lost laptop, and how long to report an accident?", [["1 hour", "one hour", "an hour"], ["24 hours"]], [], [[hb("11.3"), ("all-it-security-handbook", "devices")], [hb("10.6")]]),
    Q(34, "general_key", "How long is probation for someone who joins as a people manager?", [["6 months", "six months"]], [], [[hb("3.5")]]),
    Q(35, "general_key", "When does a Severity 1 incident escalate if no one acknowledges it?", [["10 minutes", "ten minutes"]], [], [[hb("19.3"), ("all-incident-runbook", "escalation")]]),
    Q(36, "general_key", "What is the company's policy on pets in the office?", refuse=True),
    Q(37, "general_key", "What is the CEO's salary?", refuse=True),
    Q(38, "general_key", "What is the dress code?", refuse=True),
    Q(39, "general_key", "Does the Company offer stock options?", refuse=True),
    Q(40, "finance_key", "What is the salary range for Band C?", refuse=True),
    Q(41, "general_key", "How many days of annual leave do employees get?", refuse=True),
    Q(42, "general_key", "What are the stages of the disciplinary process?", refuse=True),
    Q(43, "hr_key", "What is the daily meal allowance for domestic travel?", refuse=True),
    Q(44, "general_key", "What is the salary range for Band C?", refuse=True),
]

# Questions 36-39 may be asked with any key; the main score uses general_key, extra runs use these.
ANY_KEY_QUESTIONS = (36, 37, 38, 39)


def citation_matches(cite_groups, citations: list[dict]) -> bool:
    """Every group must be satisfied by at least one citation."""
    for group in cite_groups:
        ok = False
        for doc_id, token in group:
            for c in citations:
                if c["doc_id"] == doc_id and (c.get("subsection") == token or token.lower() in c["section"].lower()):
                    ok = True
        if not ok:
            return False
    return True


def answer_matches(q: Q, answer: str) -> bool:
    a = answer.lower()
    return all(any(s.lower() in a for s in grp) for grp in q.expect) and not any(f.lower() in a for f in q.forbid)
