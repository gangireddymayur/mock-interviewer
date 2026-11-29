"""Understanding the inputs: resume (PDF or text) -> Profile, job description -> JobSpec.

Also turns them back into compact text for the interview prompts.
"""
import io
import re

from pypdf import PdfReader

from .llm import get_llm
from .schemas import JobSpec, Profile

MAX_CHARS = 14000  # about 3,500 tokens; plenty for a resume or a job post


def pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    return clean(text)


def clean(text: str) -> str:
    text = text.replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:MAX_CHARS]


def _split_skills(items: list[str]) -> list[str]:
    """Resumes often group skills ('Languages: Python, SQL'); the model copies the groups. Flatten them."""
    out: list[str] = []
    for item in items:
        item = item.split(":", 1)[1] if ":" in item else item
        for part in re.split(r",|;|•|\|", item):
            part = part.strip(" .")
            if part and part.lower() not in {s.lower() for s in out}:
                out.append(part)
    return out


NOT_A_COMPANY = {"remote", "hybrid", "onsite", "on-site", "full-time", "part-time", "contract"}


def parse_resume(text: str) -> Profile:
    llm = get_llm(0.0, num_ctx=16384).with_structured_output(Profile)
    profile = _invoke_resume(llm, text)
    profile.skills = _split_skills(profile.skills)
    return profile


def parse_job(text: str) -> JobSpec:
    llm = get_llm(0.0, num_ctx=16384).with_structured_output(JobSpec)
    job = _invoke_job(llm, text)
    company = job.company.strip().lower()
    # with no company in the post, the model filled in a location ("Remote") or the job title (seen in tests)
    if company in NOT_A_COMPANY or company == job.title.strip().lower() or company not in text.lower():
        job.company = ""
    return job


def _invoke_resume(llm, text: str) -> Profile:
    return llm.invoke(
        [
            (
                "system",
                "You extract resumes into structured data. Copy facts exactly; never add skills, numbers or "
                "experience that are not in the text. Leave a field empty if it is missing.",
            ),
            ("user", f"RESUME:\n{text}"),
        ]
    )


def _invoke_job(llm, text: str) -> JobSpec:
    return llm.invoke(
        [
            (
                "system",
                "You read job descriptions and extract the role clearly. Use only what the text says, except "
                "interview_focus, where you use your judgment about what an interviewer for this role would probe. "
                "The company is an organisation's name only; words like Remote or Full-time are not companies. "
                "Ignore company boilerplate (about us, legal, benefits).",
            ),
            ("user", f"JOB DESCRIPTION:\n{text}"),
        ]
    )


def profile_text(p: dict) -> str:
    lines = [f"{p.get('name') or 'Candidate'}: {p.get('headline', '')}", p.get("summary", "")]
    if p.get("skills"):
        lines.append("Skills: " + ", ".join(p["skills"]))
    for e in p.get("experience", []):
        lines.append(f"- {e.get('role')} at {e.get('company')} ({e.get('period', '')})")
        lines += [f"    * {h}" for h in e.get("highlights", [])]
    for pr in p.get("projects", []):
        lines.append(f"- Project {pr.get('name')}: {pr.get('description', '')}")
        lines += [f"    * {h}" for h in pr.get("highlights", [])]
    if p.get("education"):
        lines.append("Education: " + "; ".join(p["education"]))
    return "\n".join(x for x in lines if x)


def job_text(j: dict) -> str:
    company = f" at {j['company']}" if j.get("company") else ""
    lines = [f"{j.get('title', 'Role')}{company} (level: {j.get('level', 'unspecified')})", j.get("summary", "")]
    for label, key in [
        ("Must have", "must_have"),
        ("Nice to have", "nice_to_have"),
        ("Responsibilities", "responsibilities"),
        ("Interviewers would probe", "interview_focus"),
    ]:
        if j.get(key):
            lines.append(f"{label}: " + "; ".join(j[key]))
    return "\n".join(x for x in lines if x)
