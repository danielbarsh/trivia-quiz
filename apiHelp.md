# Trivia Game API — Client Integration Guide

Base URL (local): `http://127.0.0.1:8000`

---

## 1. `GET /api/question`

Fetches a random question from the database.

**Request:** No body — plain GET request.

```
GET http://127.0.0.1:8000/api/question
```

**Response (200 OK):**

```json
{
  "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "question_text": "What is the capital of France?",
  "answers": ["Berlin", "Madrid", "Paris", "Rome"]
}
```

- `id` — unique identifier of the question. Must be sent back with the answer.
- `question_text` — the question itself.
- `answers` — array of exactly 4 possible answers (index 0-3).
- Note: the correct answer index is **not** included here on purpose.

---

## 2. `POST /api/answer`

Submits the user's selected answer for a given question.

**Request Body:**

```json
{
  "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "selected_index": 2
}
```

- `id` — must match the `id` received from `/api/question`.
- `selected_index` — integer 0-3, the index the user picked from the `answers` array.

**Response (200 OK):**

```json
{
  "is_correct": true,
  "correct_answers": 5,
  "wrong_answers": 2,
  "total_score": 50
}
```

- `is_correct` — whether the submitted answer was correct.
- `correct_answers` / `wrong_answers` / `total_score` — the updated cumulative score, right after this answer was processed.

---

## 3. `GET /api/score`

Fetches the current cumulative score. Intended to be called at the end of the game.

**Request:** No body — plain GET request.

```
GET http://127.0.0.1:8000/api/score
```

**Response (200 OK):**

```json
{
  "correct_answers": 5,
  "wrong_answers": 2,
  "total_score": 50
}
```

---

## Game Flow Summary

1. Call `GET /api/question` → display the question + 4 answer buttons.
2. When the user picks an answer → call `POST /api/answer` with that question's `id` and the `selected_index`.
3. Repeat steps 1-2 as many times as the game requires.
4. At the end of the game → call `GET /api/score` to display the final tally.