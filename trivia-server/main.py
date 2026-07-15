import os
import random
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from supabase import create_client, Client

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

load_dotenv()  # reads variables from a local .env file

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError(
        "Missing SUPABASE_URL or SUPABASE_KEY. Make sure they are set in your .env file."
    )

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

app = FastAPI(title="Trivia Game API")

# ---------------------------------------------------------------------------
# In-memory store of "pending" correct answers.
#
# There is no user/session identification in this design — the server just
# remembers, for each question id it has recently served, what the correct
# answer index is. When the client later posts back an answer for that same
# question id, the server checks it against this in-memory record instead of
# querying Supabase again.
#
# NOTE: this dict lives only in RAM. If you restart the server, or run
# multiple server instances/workers, this will NOT be shared between them.
# For a simple local single-process game server, this is fine.
# ---------------------------------------------------------------------------

pending_answers: dict[str, int] = {}

POINTS_PER_CORRECT_ANSWER = 10


# ---------------------------------------------------------------------------
# Request/Response models
# ---------------------------------------------------------------------------

class AnswerRequest(BaseModel):
    id: str
    selected_index: int


class AnswerResponse(BaseModel):
    is_correct: bool
    correct_answers: int
    wrong_answers: int
    total_score: int


class QuestionResponse(BaseModel):
    id: str
    question_text: str
    answers: list[str]
    # NOTE: correct_answer_index is intentionally NOT included here.
    # The server keeps it in `pending_answers` until the client answers.


class ScoreResponse(BaseModel):
    correct_answers: int
    wrong_answers: int
    total_score: int


# ---------------------------------------------------------------------------
# Small helper so we only fetch + validate the single score row in one place.
# Explicitly casting every field to str/int here is what satisfies Pylance:
# the supabase client types row values loosely (Any/JSON), so without an
# explicit cast, type checkers can't confirm they're the str/int our Pydantic
# models expect.
# ---------------------------------------------------------------------------

def _get_score_row() -> dict[str, Any]:
    response = supabase.table("score").select("*").eq("id", 1).execute()
    rows = response.data  # local variable -> Pylance can narrow this reliably

    if not rows:
        raise HTTPException(
            status_code=500,
            detail="Score row not found. Make sure you ran the score_table.sql seed insert.",
        )

    return rows[0]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/api/question", response_model=QuestionResponse)
def get_question():
    """
    Fetches a random question from Supabase, remembers its correct answer
    in memory (pending_answers), and returns the question + 4 choices to
    the client WITHOUT the correct answer index.
    """
    response = supabase.table("questions").select("*").execute()
    rows = response.data  # local variable -> Pylance can narrow this reliably

    if not rows:
        raise HTTPException(status_code=404, detail="No questions found in the database.")

    question = random.choice(rows)

    question_id = str(question["id"])
    correct_index = int(question["correct_answer_index"])

    # Remember the correct answer server-side, keyed by question id.
    pending_answers[question_id] = correct_index

    return QuestionResponse(
        id=question_id,
        question_text=str(question["question_text"]),
        answers=list(question["answers"]),
    )


@app.post("/api/answer", response_model=AnswerResponse)
def submit_answer(payload: AnswerRequest):
    """
    Checks the submitted answer against the correct answer the server
    remembered in memory, updates the single `score` row in Supabase
    accordingly, and returns whether the answer was correct + the
    updated score totals.
    """
    if payload.id not in pending_answers:
        raise HTTPException(
            status_code=404,
            detail="No pending question found with this id. Did you request a question first?",
        )

    correct_answer_index = pending_answers.pop(payload.id)  # remove after checking (one-time use)
    is_correct = payload.selected_index == correct_answer_index

    score_row = _get_score_row()

    current_correct = int(score_row["correct_answers"])
    current_wrong = int(score_row["wrong_answers"])
    current_total = int(score_row["total_score"])

    if is_correct:
        updated_correct = current_correct + 1
        updated_wrong = current_wrong
        updated_total = current_total + POINTS_PER_CORRECT_ANSWER
    else:
        updated_correct = current_correct
        updated_wrong = current_wrong + 1
        updated_total = current_total

    update_response = (
        supabase.table("score")
        .update(
            {
                "correct_answers": updated_correct,
                "wrong_answers": updated_wrong,
                "total_score": updated_total,
            }
        )
        .eq("id", 1)
        .execute()
    )

    updated_rows = update_response.data

    if not updated_rows:
        raise HTTPException(status_code=500, detail="Failed to update score.")

    updated_score = updated_rows[0]

    return AnswerResponse(
        is_correct=is_correct,
        correct_answers=int(updated_score["correct_answers"]),
        wrong_answers=int(updated_score["wrong_answers"]),
        total_score=int(updated_score["total_score"]),
    )


@app.get("/api/score", response_model=ScoreResponse)
def get_score():
    """
    Returns the current accumulated score. The client is expected to call
    this at the END of the game (after the last POST /api/answer), to get
    the final tally: how many correct, how many wrong, and total points.
    """
    score_row = _get_score_row()

    return ScoreResponse(
        correct_answers=int(score_row["correct_answers"]),
        wrong_answers=int(score_row["wrong_answers"]),
        total_score=int(score_row["total_score"]),
    )


# ---------------------------------------------------------------------------
# Root route (just a friendly check that the server is running)
# ---------------------------------------------------------------------------

@app.get("/")
def root():
    return {"message": "Trivia Game API is running. Try /api/question"}