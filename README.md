# Mock Interviewer

An AI agent that runs a technical interview: it reads a job description and a resume, picks the topics,
asks one question at a time, follows up when an answer is vague, and moves on when it's complete.
It runs locally on Ollama (qwen3:8b by default).

**Status: step 1 of 5** (the interview flow and the API). Coming next: question selection with
LlamaIndex, answer scoring, an evaluation of how well the scoring agrees with a human, and deployment
with Docker on AWS.

## How it works

The interview is a [LangGraph](https://github.com/langchain-ai/langgraph) state machine:

```
START -> plan_topics -> write_question -> wait_for_answer -> decide --+--> write_question  (next topic)
                                             ^                        +--> wait_for_answer (follow-up)
                                             +------------------------+--> finish -> END
```

- **plan_topics** picks 4 topics: 2 job requirements the resume doesn't clearly prove, and 2 about the
  candidate's own relevant work.
- **write_question** writes one short question for the topic. If the resume doesn't show the topic, it
  asks how the candidate *would* do it, never assuming they did.
- **wait_for_answer** pauses the graph with `interrupt()` until the answer arrives. A checkpointer saves
  the state per interview, so it can wait as long as needed.
- **decide** asks the model to follow up or move on, using structured output (a Pydantic schema).
- **Rules live in code, not in the prompt:** at most one follow-up per topic, and very short answers
  ("I don't know") move on without asking the model.

## Run it

Needs Python 3.11+ and [Ollama](https://ollama.com) with `ollama pull qwen3:8b`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python scripts/interview.py                 # take an interview in the terminal
.venv/bin/uvicorn app.api:app --reload                 # or run the API on http://127.0.0.1:8000/docs
.venv/bin/python scripts/smoke_test.py                 # end-to-end check with prepared answers
```

API: `POST /interviews` (job + resume, returns the first question), `POST /interviews/{id}/answer`
(returns the next question or the end), `GET /interviews/{id}` (transcript).

## What the first test runs found

- The model chose "follow up" but left the follow-up question empty, because the schema field had a
  default. Making the field required fixed it.
- Questions came out as two or three questions in one; a one-question rule plus a code check fixed it.
- It asked "how did you use LangGraph" about a resume that never mentions LangGraph; it now asks
  "how would you" for topics the resume doesn't show.
